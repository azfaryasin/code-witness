import os
from uuid import uuid4

import pytest
from app.api.main import create_app
from app.core.config import Settings
from app.core.errors import InputError
from app.coverage.service import CoverageService
from app.graph.store import GraphStore
from app.services.repository import RepositoryManager
from fastapi.testclient import TestClient
from phase3_fixtures import fixture_repository

integration = pytest.mark.skipif(
    os.getenv("CODEWITNESS_INTEGRATION") != "1", reason="Requires real FalkorDB"
)


def test_execution_is_deny_by_default(tmp_path):
    path, _, bad, _ = fixture_repository(tmp_path, "direct")
    settings = Settings(repository_roots=[tmp_path])
    manager = RepositoryManager(settings.repository_roots)
    service = CoverageService(settings, manager, GraphStore(settings))
    with pytest.raises(InputError, match="trusted"):
        service.run(manager.register(str(path)), bad, "test_auth.py::test_session")


@pytest.mark.integration
@integration
@pytest.mark.parametrize(
    "scenario,expected",
    [("direct", 1), ("indirect", 1), ("unrelated", 1), ("body", 2), ("static", 3)],
)
def test_real_coverage_and_ranking(tmp_path, scenario, expected):
    path, good, bad, git = fixture_repository(tmp_path, scenario)
    settings = Settings(
        repository_roots=[tmp_path], trusted_repositories=[path], graph_name="phase3_" + uuid4().hex
    )
    graph = GraphStore(settings)
    try:
        client = TestClient(create_app(settings))
        rid = client.post("/api/v1/repositories", json={"path": str(path)}).json()["id"]
        (path / "auth.py").write_text("# dirty worktree, never execute this\n")
        before = git("status", "--porcelain")
        response = client.post(
            "/api/v1/investigations",
            json={
                "repository_id": rid,
                "good": good,
                "bad": bad,
                "test_id": "test_auth.py::test_session",
            },
        )
        assert response.status_code == 201, response.text
        investigation = response.json()
        run_id = investigation["bad_run_id"]
        run = client.get(f"/api/v1/test-runs/{run_id}").json()
        assert run["exit_code"] == 1 and run["outcome"] == "FAILED", run["stdout"] + run["stderr"]
        assert run["coverage_status"] == "AVAILABLE"
        assert "FAILED" in run["stdout"] and run["command"]
        assert run["environment"]["pytest-cov"]
        assert run["revision"] == bad
        assert any(run["files"]["auth.py"]["contexts"].values())
        suspects = client.get(f"/api/v1/investigations/{investigation['id']}/suspects").json()
        target = "optional" if scenario == "static" else "valid"
        suspect = next(s for s in suspects if s["function"] == target)
        assert suspect["tier"] == expected, suspect
        assert suspect["paths"] and suspect["evidence_ids"]
        assert suspect["commit"] == bad
        evidence_response = client.get(
            f"/api/v1/investigations/{investigation['id']}/suspects/{suspect['id']}/evidence"
        )
        assert evidence_response.status_code == 200, evidence_response.text
        evidence = evidence_response.json()
        assert {n["id"] for n in evidence["nodes"]} == set(suspect["evidence_ids"])
        actual_edges = {(e["source"], e["target"], e["relationship"]) for e in evidence["edges"]}
        for chain in suspect["paths"]:
            for a, b, rel in zip(chain["nodes"], chain["nodes"][1:], chain["relationships"]):
                assert (a, b, rel) in actual_edges
        recorded = graph.run(run_id)
        graph.save_run(recorded)
        assert graph.run(run_id) == recorded
        if scenario in {"direct", "indirect", "unrelated"}:
            assert investigation["status"] == "RANKED"
            assert graph.run(investigation["good_run_id"]).outcome == "PASSED"
        if scenario == "static":
            assert investigation["status"] == "INCONCLUSIVE"
        if scenario == "unrelated":
            assert next(s for s in suspects if s["function"] == "unused")["tier"] == 4
        rows = graph.query(
            "MATCH (r:TestRun {key:$run})-[:COVERS]->(f:FunctionVersion) "
            "RETURN f.revision,f.qualified_name",
            {"run": run_id},
        )
        assert rows and all(row[0] == bad for row in rows)
        assert "unused" not in [row[1] for row in rows]
        if scenario == "unrelated" and os.getenv("CODEWITNESS_EXAMPLE_OUTPUT"):
            import json
            from pathlib import Path

            Path(os.environ["CODEWITNESS_EXAMPLE_OUTPUT"]).write_text(
                json.dumps(
                    {
                        "investigation": investigation,
                        "good_run": graph.run(investigation["good_run_id"]).model_dump(),
                        "bad_run": run,
                        "top_suspect_graph": evidence,
                    },
                    indent=2,
                )
                + "\n"
            )
        assert git("status", "--porcelain") == before
        assert client.get(f"/api/v1/investigations/{investigation['id']}").json() == investigation
    finally:
        graph.graph.delete()


@pytest.mark.parametrize(
    "test_id",
    ["../test.py::test", "/tmp/test.py::test", "-x.py::test", "test.py", "test.py::test\n"],
)
def test_invalid_test_selectors(test_id):
    from app.coverage.service import validate_test_id

    with pytest.raises(InputError):
        validate_test_id(test_id)


@pytest.mark.integration
@integration
@pytest.mark.parametrize(
    "mode", ["timeout", "missing_dependency", "missing_coverage", "source_mutation"]
)
def test_unavailable_evidence_is_explicit(tmp_path, mode):
    from app.models.evidence import InvestigationRequest
    from app.ranking.service import RankingService

    path, good, _, git = fixture_repository(tmp_path, "direct")
    if mode == "timeout":
        test = "import time\ndef test_session():\n    time.sleep(10)\n"
    elif mode == "missing_dependency":
        test = "import codewitness_nonexistent_dependency\ndef test_session(): pass\n"
    elif mode == "source_mutation":
        test = "from pathlib import Path\ndef test_session():\n    Path('auth.py').write_text('changed')\n    assert False\n"
    else:
        test = (
            "import atexit, os\nfrom pathlib import Path\n"
            "atexit.register(lambda: Path(os.environ['COVERAGE_FILE']).with_name('coverage.json').unlink(missing_ok=True))\n"
            "def test_session():\n    assert False\n"
        )
    (path / "test_auth.py").write_text(test)
    git("add", ".")
    git("commit", "-qm", mode)
    bad = git("rev-parse", "HEAD")
    settings = Settings(
        repository_roots=[tmp_path], trusted_repositories=[path], graph_name="errors_" + uuid4().hex
    )
    manager, graph = RepositoryManager([tmp_path]), GraphStore(settings)
    try:
        repo = manager.register(str(path))
        graph.register(repo)
        service = CoverageService(settings, manager, graph)
        result = RankingService(manager, graph, service).investigate(
            repo,
            InvestigationRequest(
                repository_id=repo.id,
                good=good,
                bad=bad,
                test_id="test_auth.py::test_session",
                timeout_seconds=1 if mode == "timeout" else 30,
            ),
        )
        run = graph.run(result.bad_run_id)
        assert result.status == "INCONCLUSIVE"
        assert run.coverage_status in {"ERROR", "UNAVAILABLE"}
        assert all(s.tier == 4 and s.warnings for s in result.suspects)
        assert graph.covered_functions(run.id) == []
        assert run.warnings
        if mode == "timeout":
            assert run.outcome == "TIMEOUT"
        elif mode == "missing_dependency":
            assert run.outcome == "ERROR"
            assert "ModuleNotFoundError" in run.stdout
        else:
            assert run.outcome == "FAILED"
        assert not __import__("pathlib").Path(run.cwd).exists()
    finally:
        graph.graph.delete()


@pytest.mark.integration
@integration
@pytest.mark.parametrize("identical_file", [True, False])
def test_historical_changes_do_not_mix_revisions(tmp_path, identical_file):
    from app.models.evidence import InvestigationRequest
    from app.ranking.service import RankingService

    path, good, changed_revision, git = fixture_repository(tmp_path, "direct")
    if identical_file:
        (path / "README.md").write_text("A later documentation commit\n")
    else:
        with (path / "auth.py").open("a") as stream:
            stream.write("\n# changed source file identity\n")
    git("add", ".")
    git("commit", "-qm", "later revision")
    bad = git("rev-parse", "HEAD")
    settings = Settings(
        repository_roots=[tmp_path],
        trusted_repositories=[path],
        graph_name="revisions_" + uuid4().hex,
    )
    manager, graph = RepositoryManager([tmp_path]), GraphStore(settings)
    try:
        repo = manager.register(str(path))
        graph.register(repo)
        result = RankingService(
            manager, graph, CoverageService(settings, manager, graph)
        ).investigate(
            repo,
            InvestigationRequest(
                repository_id=repo.id, good=good, bad=bad, test_id="test_auth.py::test_session"
            ),
        )
        suspect = next(
            s for s in result.suspects if s.commit == changed_revision and s.function == "valid"
        )
        assert suspect.tier == (1 if identical_file else 4)
        assert any("SAME_SOURCE" in p.relationships for p in suspect.paths) == identical_file
        rows = graph.query(
            "MATCH (r:TestRun {key:$run})-[:COVERS]->(f) RETURN f.revision",
            {"run": result.bad_run_id},
        )
        assert rows and all(row[0] == bad for row in rows)
        if not identical_file:
            assert any("correspondence" in warning for warning in suspect.warnings)
    finally:
        graph.graph.delete()


def test_body_mapping_excludes_nested_and_distinguishes_redefinitions():
    from app.coverage.service import body_lines

    lines = body_lines(
        b"def run():\n    def inner():\n        return 1\n    return inner()\n\ndef run():\n    return 2\n"
    )
    assert 3 not in lines[("run", 1)]
    assert lines[("run.inner", 2)] == {3}
    assert lines[("run", 6)] == {7}


@pytest.mark.integration
@integration
def test_coverage_api_and_fail_closed_execution(tmp_path):
    path, good, _, _ = fixture_repository(tmp_path, "direct")
    settings = Settings(repository_roots=[tmp_path], graph_name="api_" + uuid4().hex)
    graph = GraphStore(settings)
    try:
        denied = TestClient(create_app(settings))
        rid = denied.post("/api/v1/repositories", json={"path": str(path)}).json()["id"]
        url = f"/api/v1/repositories/{rid}/coverage"
        request = {"revision": good, "test_id": "test_auth.py::test_session"}
        assert denied.post(url, json=request).status_code == 400
        assert graph.query("MATCH (r:TestRun) RETURN count(r)")[0][0] == 0
        assert denied.get("/api/v1/test-runs/absent").status_code == 404
        assert denied.get("/api/v1/investigations/absent").status_code == 404
        settings.trusted_repositories = [path]
        client = TestClient(create_app(settings))
        result = client.post(url, json=request)
        assert result.status_code == 201, result.text
        assert result.json()["outcome"] == "PASSED"
        assert client.get(f"/api/v1/test-runs/{result.json()['id']}").json() == result.json()
        invalid = client.post(url, json={**request, "test_id": "../test_auth.py::test_session"})
        assert invalid.status_code == 400
        assert client.post(url, json={**request, "revision": "HEAD"}).status_code == 422
    finally:
        graph.graph.delete()


@pytest.mark.integration
@integration
def test_module_change_is_not_hidden_by_function_change(tmp_path):
    from app.models.evidence import InvestigationRequest
    from app.ranking.service import RankingService

    path, _, _, git = fixture_repository(tmp_path, "direct")
    (path / "auth.py").write_text(
        "FLAG = True\ndef valid():\n    return FLAG\ndef unused():\n    return 1\n"
    )
    (path / "test_auth.py").write_text(
        "def test_session():\n    from auth import valid\n    assert valid()\n"
    )
    git("add", ".")
    git("commit", "-qm", "baseline")
    good = git("rev-parse", "HEAD")
    (path / "auth.py").write_text(
        "FLAG = False\ndef valid():\n    return FLAG\ndef unused():\n    return 2\n"
    )
    git("commit", "-qam", "module and function changes")
    bad = git("rev-parse", "HEAD")
    settings = Settings(
        repository_roots=[tmp_path], trusted_repositories=[path], graph_name="module_" + uuid4().hex
    )
    manager, graph = RepositoryManager([tmp_path]), GraphStore(settings)
    try:
        repo = manager.register(str(path))
        graph.register(repo)
        result = RankingService(
            manager, graph, CoverageService(settings, manager, graph)
        ).investigate(
            repo,
            InvestigationRequest(
                repository_id=repo.id, good=good, bad=bad, test_id="test_auth.py::test_session"
            ),
        )
        module = next(s for s in result.suspects if s.function is None)
        assert module.tier == 1 and module.covered_changed_lines == [1]
        unused = next(s for s in result.suspects if s.function == "unused")
        assert unused.tier == 4
        assert unused.old_ranges == [(5, 5)]
    finally:
        graph.graph.delete()
