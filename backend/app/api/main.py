import logging
from contextlib import asynccontextmanager
from threading import Lock
from typing import Annotated

from app.core.config import Settings
from app.core.errors import InputError, MissingError
from app.coverage.service import CoverageService
from app.graph.store import GraphStore
from app.models.domain import (
    Commit,
    ErrorResponse,
    Health,
    IndexRequest,
    IndexResult,
    RegisterRequest,
    Repository,
)
from app.models.evidence import (
    CoverageRequest,
    CoverageRun,
    EvidenceGraph,
    Investigation,
    InvestigationRequest,
    Suspect,
)
from app.models.verification import (
    Experiment,
    VerificationReport,
    VerificationRequest,
    VerifySelection,
)
from app.models.workspace import InvestigationSummary, RepositoryOverview, TestCatalog
from app.ranking.service import RankingService
from app.services.indexer import Indexer
from app.services.repository import RepositoryManager
from app.services.workspace import WorkspaceService
from app.verification.jobs import QueueFull, VerificationJobs
from app.verification.service import VerificationService
from fastapi import FastAPI, Path, Query
from fastapi.responses import JSONResponse
from redis.exceptions import RedisError

RepositoryId = Annotated[str, Path(pattern=r"^[0-9a-f]{64}$")]


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app):
        try:
            jobs.recover()
        except RedisError:
            logging.getLogger(__name__).warning(
                "Graph unavailable at startup; experiment recovery deferred"
            )
        try:
            yield
        finally:
            jobs.close()

    app = FastAPI(
        lifespan=lifespan,
        title="CodeWitness",
        version="0.1.0",
        description="Revision-aware coverage and evidence-tier suspect ranking",
        responses={
            400: {"model": ErrorResponse},
            404: {"model": ErrorResponse},
            503: {"model": ErrorResponse},
        },
    )
    manager, graph = RepositoryManager(settings.repository_roots), GraphStore(settings)
    lock = Lock()

    @app.exception_handler(InputError)
    async def invalid(_, exc):
        return JSONResponse(status_code=400, content={"detail": str(exc)})

    @app.exception_handler(MissingError)
    async def missing(_, exc):
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    @app.exception_handler(RedisError)
    async def unavailable(_, exc):
        return JSONResponse(status_code=503, content={"detail": "Evidence graph unavailable"})

    @app.get("/api/v1/health/live", response_model=Health)
    def live():
        return Health(status="ok")

    @app.get("/api/v1/health", response_model=Health)
    def ready():
        graph.ready()
        return Health(status="ok")

    @app.post("/api/v1/repositories", response_model=Repository, status_code=201)
    def register(request: RegisterRequest):
        repo = manager.register(request.path)
        graph.register(repo)
        return repo

    def repository(repository_id: str):
        repo = graph.repository(repository_id)
        manager.register(repo.path)  # Revalidate paths against current configured roots.
        return repo

    @app.get("/api/v1/repositories/{repository_id}/commits", response_model=list[Commit])
    def commits(repository_id: RepositoryId):
        return graph.commits(repository(repository_id))

    @app.post("/api/v1/repositories/{repository_id}/index", response_model=IndexResult)
    def index(repository_id: RepositoryId, request: IndexRequest):
        with lock:
            return Indexer(manager, graph).index(
                repository(repository_id), request.good, request.bad
            )

    coverage = CoverageService(settings, manager, graph)
    ranking = RankingService(manager, graph, coverage)

    @app.post(
        "/api/v1/repositories/{repository_id}/coverage", response_model=CoverageRun, status_code=201
    )
    def run_coverage(repository_id: RepositoryId, request: CoverageRequest):
        with lock:
            return coverage.run(
                repository(repository_id),
                request.revision,
                request.test_id,
                request.timeout_seconds,
            )

    @app.get("/api/v1/test-runs/{run_id}", response_model=CoverageRun)
    def get_run(run_id: str):
        return graph.run(run_id)

    @app.post("/api/v1/investigations", response_model=Investigation, status_code=201)
    def investigate(request: InvestigationRequest):
        with lock:
            return ranking.investigate(repository(request.repository_id), request)

    @app.get("/api/v1/investigations/{investigation_id}", response_model=Investigation)
    def get_investigation(investigation_id: str):
        return graph.investigation(investigation_id)

    @app.get("/api/v1/investigations/{investigation_id}/suspects", response_model=list[Suspect])
    def suspects(investigation_id: str):
        return graph.investigation(investigation_id).suspects

    @app.get(
        "/api/v1/investigations/{investigation_id}/suspects/{suspect_id}/evidence",
        response_model=EvidenceGraph,
    )
    def suspect_evidence(investigation_id: str, suspect_id: str):
        return graph.evidence(investigation_id, suspect_id)

    verification = VerificationService(settings, manager, graph, coverage)
    jobs = VerificationJobs(verification)

    @app.exception_handler(QueueFull)
    async def queue_full(_, exc):
        return JSONResponse(status_code=429, content={"detail": str(exc)})

    @app.post("/api/v1/experiments", response_model=Experiment, status_code=202)
    def start_experiment(request: VerificationRequest):
        return jobs.submit(request)

    @app.post(
        "/api/v1/investigations/{investigation_id}/verify",
        response_model=Experiment,
        status_code=202,
    )
    def verify_selected(investigation_id: str, request: VerifySelection):
        investigation = graph.investigation(investigation_id)
        selected = next(
            (
                s
                for s in investigation.suspects
                if request.suspect_id is None or s.id == request.suspect_id
            ),
            None,
        )
        if selected is None:
            raise InputError("No matching ranked suspect")
        return jobs.submit(
            VerificationRequest(
                repository_id=investigation.repository_id,
                good=investigation.good,
                bad=investigation.bad,
                test_id=investigation.test_id,
                investigation_id=investigation_id,
                candidate_change_id=selected.change_id,
                **request.model_dump(exclude={"suspect_id"}),
                suspect_id=selected.id,
            )
        )

    @app.get("/api/v1/experiments/{experiment_id}", response_model=Experiment)
    def experiment_status(experiment_id: str):
        return graph.experiment(experiment_id)

    @app.post(
        "/api/v1/experiments/{experiment_id}/cancel", response_model=Experiment, status_code=202
    )
    def cancel_experiment(experiment_id: str):
        return jobs.cancel(experiment_id)

    @app.get("/api/v1/experiments/{experiment_id}/report", response_model=VerificationReport)
    def experiment_report(experiment_id: str):
        return verification.report(experiment_id)

    @app.get("/api/v1/experiments/{experiment_id}/logs", response_model=list[CoverageRun])
    def experiment_logs(experiment_id: str):
        return verification.report(experiment_id).runs

    @app.get("/api/v1/experiments/{experiment_id}/graph", response_model=EvidenceGraph)
    def experiment_graph(experiment_id: str):
        return graph.experiment_graph(experiment_id)

    @app.get(
        "/api/v1/investigations/{investigation_id}/experiments", response_model=list[Experiment]
    )
    def investigation_experiments(investigation_id: str):
        return graph.experiments(investigation_id)

    workspace = WorkspaceService(settings, manager, graph)

    @app.get("/api/v1/repositories", response_model=list[RepositoryOverview])
    def list_repositories():
        return workspace.repositories()

    @app.get("/api/v1/repositories/{repository_id}/history", response_model=list[Commit])
    def history(repository_id: RepositoryId):
        return workspace.history(repository(repository_id))

    @app.get("/api/v1/repositories/{repository_id}/tests", response_model=TestCatalog)
    def test_catalog(
        repository_id: RepositoryId, revision: str = Query(pattern=r"^[0-9a-fA-F]{7,64}$")
    ):
        return workspace.tests(repository(repository_id), revision)

    @app.get(
        "/api/v1/repositories/{repository_id}/investigations",
        response_model=list[InvestigationSummary],
    )
    def list_investigations(repository_id: RepositoryId):
        repository(repository_id)
        return workspace.investigations(repository_id)

    return app


app = create_app()
