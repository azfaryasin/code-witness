import os
from uuid import uuid4

import pytest
from app.core.config import Settings
from app.coverage.service import CoverageService
from app.graph.store import GraphStore
from app.models.evidence import InvestigationRequest
from app.models.verification import VerificationRequest
from app.ranking.service import RankingService
from app.services.repository import RepositoryManager
from app.verification.service import VerificationService
from phase3_fixtures import fixture_repository

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.getenv("CODEWITNESS_INTEGRATION") != "1", reason="Requires real FalkorDB"
    ),
]


@pytest.fixture
def verification_fixture(tmp_path):
    path, good, bad, git = fixture_repository(tmp_path, "unrelated")
    settings = Settings(
        repository_roots=[tmp_path],
        trusted_repositories=[path],
        graph_name="verification_" + uuid4().hex,
    )
    graph, manager = GraphStore(settings), RepositoryManager([tmp_path])
    repo = manager.register(str(path))
    graph.register(repo)
    coverage = CoverageService(settings, manager, graph)
    investigation = RankingService(manager, graph, coverage).investigate(
        repo,
        InvestigationRequest(
            repository_id=repo.id, good=good, bad=bad, test_id="test_auth.py::test_session"
        ),
    )
    service = VerificationService(settings, manager, graph, coverage)
    yield path, git, graph, investigation, service
    graph.graph.delete()


def request_for(investigation, function="valid", **kwargs):
    suspect = next(s for s in investigation.suspects if s.function == function)
    return VerificationRequest(
        repository_id=investigation.repository_id,
        good=investigation.good,
        bad=investigation.bad,
        test_id=investigation.test_id,
        candidate_change_id=suspect.change_id,
        investigation_id=investigation.id,
        suspect_id=suspect.id,
        **kwargs,
    )


@pytest.mark.parametrize("function,status", [("valid", "VERIFIED"), ("unused", "REJECTED")])
def test_counterfactual_isolates_function(verification_fixture, function, status):
    from pathlib import Path

    from app.core.errors import InputError

    path, git, graph, investigation, service = verification_fixture
    (path / "auth.py").write_text("dirty primary tree")
    before = git("status", "--porcelain")
    experiment = service.create(request_for(investigation, function))
    result = service.execute(experiment.id)
    assert result.status == status, result.reason
    assert result.state == "FINISHED"
    assert len(result.good_runs) == len(result.bad_runs) == len(result.revert_runs) == 2
    assert all(graph.run(r).outcome == "PASSED" for r in result.good_runs)
    assert all(graph.run(r).outcome == "FAILED" for r in result.bad_runs)
    assert not Path(result.workspace).exists()
    assert git("status", "--porcelain") == before
    if status == "VERIFIED":
        assert "return 20" not in result.patch
        assert all(graph.run(r).outcome == "PASSED" for r in result.revert_runs)
        assert len(result.reapply_runs) == 2
        assert all(graph.run(r).outcome == "FAILED" for r in result.reapply_runs)
        assert result.reapplied_tree == result.bad_tree
        assert result.reverted_tree != result.bad_tree
    report = service.report(result.id)
    assert report.runs and report.graph.edges and report.reproduction
    graph.save_experiment(result)
    modified = result.model_copy(update={"reason": "overwrite attempt"})
    with pytest.raises(InputError, match="immutable"):
        graph.save_experiment(modified)
    assert graph.experiment(result.id) == result
    if status == "VERIFIED" and os.getenv("CODEWITNESS_PHASE4_OUTPUT"):
        Path(os.environ["CODEWITNESS_PHASE4_OUTPUT"]).write_text(
            report.model_dump_json(indent=2) + "\n"
        )


def test_supported_without_reapplication(verification_fixture):
    _, _, graph, investigation, service = verification_fixture
    e = service.create(request_for(investigation, reapply=False))
    result = service.execute(e.id)
    assert result.status == "SUPPORTED", result.reason
    assert len(result.revert_runs) == 2 and not result.reapply_runs
    assert result.reapplied_revision is None


def test_reject_inconsistent_inputs(verification_fixture):
    from app.core.errors import InputError

    _, _, _, investigation, service = verification_fixture
    with pytest.raises(InputError, match="inconsistent"):
        service.create(request_for(investigation).model_copy(update={"good": investigation.bad}))
    with pytest.raises(InputError, match="Candidate"):
        service.create(
            request_for(investigation).model_copy(update={"candidate_change_id": "a" * 64})
        )
    with pytest.raises(InputError, match="several suspects"):
        service.create(request_for(investigation).model_copy(update={"suspect_id": None}))


@pytest.mark.parametrize("mode", ["conflict", "unisolatable", "baseline", "flaky"])
def test_inconclusive_evidence_is_real(tmp_path, mode):
    path, initial_good, candidate_revision, git = fixture_repository(tmp_path, "direct")
    counter = tmp_path / "counter"
    if mode == "conflict":
        (path / "auth.py").write_text(
            (path / "auth.py")
            .read_text()
            .replace("return False\n\ndef login", "return 0\n\ndef login")
        )
        git("commit", "-qam", "overlapping later edit")
        good = initial_good
    else:
        git("checkout", "--detach", initial_good)
        if mode == "unisolatable":
            (path / "auth.py").write_text("FLAG = True\ndef valid(token):\n    return FLAG\n")
        if mode == "baseline":
            (path / "test_auth.py").write_text("def test_session():\n    assert False\n")
        if mode == "flaky":
            (path / "test_auth.py").write_text(
                f"from pathlib import Path\nfrom auth import valid\ndef test_session():\n"
                f"    p = Path({str(counter)!r})\n    count = int(p.read_text()) if p.exists() else 0\n"
                "    p.write_text(str(count + 1))\n    assert count % 2 == 0 and valid('ok')\n"
            )
        git("add", ".")
        git("commit", "--allow-empty", "-qm", "scenario baseline")
        good = git("rev-parse", "HEAD")
        source = (path / "auth.py").read_text()
        source = (
            source.replace("FLAG = True", "FLAG = False")
            if mode == "unisolatable"
            else source.replace("return token == 'ok'", "return False")
        )
        (path / "auth.py").write_text(source)
        git("commit", "-qam", "candidate")
        candidate_revision = git("rev-parse", "HEAD")
    bad = git("rev-parse", "HEAD")
    settings = Settings(
        repository_roots=[tmp_path], trusted_repositories=[path], graph_name="cases_" + uuid4().hex
    )
    graph, manager = GraphStore(settings), RepositoryManager([tmp_path])
    try:
        repo = manager.register(str(path))
        graph.register(repo)
        coverage = CoverageService(settings, manager, graph)
        investigation = RankingService(manager, graph, coverage).investigate(
            repo,
            InvestigationRequest(
                repository_id=repo.id, good=good, bad=bad, test_id="test_auth.py::test_session"
            ),
        )
        candidates = [s for s in investigation.suspects if s.commit == candidate_revision]
        candidate = next(
            s for s in candidates if s.function == (None if mode == "unisolatable" else "valid")
        )
        request = VerificationRequest(
            repository_id=repo.id,
            good=good,
            bad=bad,
            test_id=investigation.test_id,
            investigation_id=investigation.id,
            candidate_change_id=candidate.change_id,
            suspect_id=candidate.id,
            scope="commit" if mode == "conflict" else "suspect",
        )
        if mode == "flaky":
            counter.write_text("0")
        service = VerificationService(settings, manager, graph, coverage)
        result = service.execute(service.create(request).id)
        assert result.status == "INCONCLUSIVE", result.reason
        assert not result.reapply_runs
        if mode == "conflict":
            assert any(a.exit_code != 0 and "revert" in a.argv for a in result.git_actions)
            assert not __import__("pathlib").Path(result.workspace).exists()
        elif mode == "unisolatable":
            assert "isolated" in result.reason
        elif mode == "flaky":
            assert {graph.run(r).outcome for r in result.good_runs} == {"PASSED", "FAILED"}
        else:
            assert all(graph.run(r).outcome == "FAILED" for r in result.good_runs)
    finally:
        graph.graph.delete()


def test_whole_commit_scope_is_explicit(verification_fixture):
    _, _, _, investigation, service = verification_fixture
    result = service.execute(service.create(request_for(investigation, scope="commit")).id)
    assert result.status == "VERIFIED", result.reason
    assert result.scope.startswith("Entire commit")
    assert "+    return 20" in result.patch
    assert any("not the ranked function" in limitation for limitation in result.limitations)


def test_background_api_evidence_and_cancellation(verification_fixture):
    import time

    from app.api.main import create_app
    from fastapi.testclient import TestClient

    _, _, graph, investigation, service = verification_fixture
    with TestClient(create_app(service.settings)) as client:
        response = client.post(f"/api/v1/investigations/{investigation.id}/verify", json={})
        assert response.status_code == 202, response.text
        eid = response.json()["id"]
        queued = client.post("/api/v1/experiments", json=request_for(investigation).model_dump())
        assert queued.status_code == 202, queued.text
        qid = queued.json()["id"]
        assert (
            client.post(
                "/api/v1/experiments", json=request_for(investigation).model_dump()
            ).status_code
            == 429
        )
        assert client.post(f"/api/v1/experiments/{qid}/cancel").status_code == 202
        deadline = time.monotonic() + 40
        while time.monotonic() < deadline:
            result = client.get(f"/api/v1/experiments/{eid}").json()
            other = client.get(f"/api/v1/experiments/{qid}").json()
            if result["state"] == other["state"] == "FINISHED":
                break
            time.sleep(0.05)
        assert result["status"] == "VERIFIED", result
        assert other["status"] == "INCONCLUSIVE" and other["cancel_requested"]
        assert not other["good_runs"]
        report = client.get(f"/api/v1/experiments/{eid}/report")
        assert report.status_code == 200 and len(report.json()["runs"]) == 8
        logs = client.get(f"/api/v1/experiments/{eid}/logs").json()
        assert all(r["stdout"] and r["command"] for r in logs)
        edges = client.get(f"/api/v1/experiments/{eid}/graph").json()["edges"]
        assert any(e["relationship"] == "EVALUATES" for e in edges)
        rows = graph.query(
            "MATCH (:Experiment {key:$id})-[p:PRODUCED]->(r) RETURN p.role,count(r)", {"id": eid}
        )
        assert dict(rows) == {"GOOD_BASELINE": 2, "BAD_BASELINE": 2, "REVERT": 2, "REAPPLY": 2}
        assert len(client.get(f"/api/v1/investigations/{investigation.id}/experiments").json()) == 2
        assert client.get(f"/api/v1/investigations/{investigation.id}/suspects").json() == [
            s.model_dump(mode="json") for s in investigation.suspects
        ]
        assert client.get("/api/v1/experiments/missing").status_code == 404


def test_interrupted_job_becomes_error_on_recovery(verification_fixture):
    from app.verification.jobs import VerificationJobs

    _, _, graph, investigation, service = verification_fixture
    pending = service.create(request_for(investigation))
    jobs = VerificationJobs(service)
    try:
        jobs.recover()
        result = graph.experiment(pending.id)
        assert result.state == "FINISHED" and result.status == "ERROR"
        assert not result.good_runs
    finally:
        jobs.close()


def test_cancel_active_worker_cleans_snapshot(verification_fixture):
    import threading
    import time
    from pathlib import Path

    path, git, graph, investigation, service = verification_fixture
    (path / "test_auth.py").write_text("import time\ndef test_session():\n    time.sleep(20)\n")
    git("add", ".")
    git("commit", "-qm", "slow test for cancellation")
    revision = git("rev-parse", "HEAD")
    cancel = threading.Event()
    timer = threading.Timer(0.7, cancel.set)
    started = time.monotonic()
    timer.start()
    try:
        run = service.coverage.run(
            graph.repository(investigation.repository_id),
            revision,
            investigation.test_id,
            20,
            cancel=cancel,
        )
    finally:
        timer.cancel()
    assert time.monotonic() - started < 5
    assert run.outcome == "TIMEOUT" and any("cancelled" in w for w in run.warnings)
    assert not Path(run.cwd).exists()


def test_cleanup_failure_is_not_a_verified_success(verification_fixture, monkeypatch):
    import tempfile
    from pathlib import Path

    _, _, _, investigation, service = verification_fixture
    original = tempfile.TemporaryDirectory

    class CleanupFailure(original):
        def __exit__(self, *args):
            super().__exit__(*args)
            if self.name.startswith(str(Path(self.name).parent / "codewitness-experiment-")):
                raise PermissionError("injected experimental cleanup failure")

    # Explicit fault injection, not a fabricated test outcome or coverage result.
    monkeypatch.setattr(tempfile, "TemporaryDirectory", CleanupFailure)
    result = service.execute(service.create(request_for(investigation)).id)
    assert result.status == "ERROR" and "cleanup failure" in result.reason
    assert result.reapply_runs and service.report(result.id).runs
