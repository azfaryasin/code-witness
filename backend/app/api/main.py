from threading import Lock
from typing import Annotated

from app.core.config import Settings
from app.core.errors import InputError, MissingError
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
from app.services.indexer import Indexer
from app.services.repository import RepositoryManager
from fastapi import FastAPI, Path
from fastapi.responses import JSONResponse
from redis.exceptions import RedisError

RepositoryId = Annotated[str, Path(pattern=r"^[0-9a-f]{64}$")]


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    app = FastAPI(
        title="CodeWitness",
        version="0.1.0",
        description="Phase 1/2 foundation",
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

    return app


app = create_app()
