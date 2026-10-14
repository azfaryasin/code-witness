import os
from uuid import uuid4

import pytest
from app.api.main import create_app
from app.core.config import Settings
from app.graph.store import GraphStore
from fastapi.testclient import TestClient
from phase3_fixtures import fixture_repository


@pytest.mark.integration
@pytest.mark.skipif(os.getenv("CODEWITNESS_INTEGRATION") != "1", reason="Requires real FalkorDB")
def test_workspace_discovery_and_history(tmp_path):
    path, good, bad, _ = fixture_repository(tmp_path, "unrelated")
    settings = Settings(
        repository_roots=[tmp_path],
        trusted_repositories=[path],
        graph_name="workspace_" + uuid4().hex,
    )
    graph = GraphStore(settings)
    try:
        with TestClient(create_app(settings)) as client:
            rid = client.post("/api/v1/repositories", json={"path": str(path)}).json()["id"]
            repos = client.get("/api/v1/repositories").json()
            assert repos == [
                {"id": rid, "path": str(path), "trusted": True, "files": 0, "functions": 0}
            ]
            commits = client.get(f"/api/v1/repositories/{rid}/history").json()
            assert [c["sha"] for c in commits] == [bad, good]
            catalog = client.get(
                f"/api/v1/repositories/{rid}/tests", params={"revision": bad}
            ).json()
            assert catalog["tests"] == ["test_auth.py::test_session"]
            assert catalog["revision"] == bad and catalog["warnings"]
            assert client.get(f"/api/v1/repositories/{rid}/investigations").json() == []
            response = client.post(
                "/api/v1/investigations",
                json={
                    "repository_id": rid,
                    "good": good,
                    "bad": bad,
                    "test_id": catalog["tests"][0],
                },
            )
            assert response.status_code == 201, response.text
            investigation = response.json()
            history = client.get(f"/api/v1/repositories/{rid}/investigations").json()
            assert history[0]["id"] == investigation["id"]
            assert history[0]["suspects"] == len(investigation["suspects"])
            assert client.get("/api/v1/repositories").json()[0]["functions"] > 0
            suspect = investigation["suspects"][0]
            evidence = client.get(
                f"/api/v1/investigations/{investigation['id']}/suspects/{suspect['id']}/evidence"
            ).json()
            functions = [n for n in evidence["nodes"] if "FunctionVersion" in n["labels"]]
            assert functions and all(n["start"] <= n["end"] for n in functions)
            commits = [n for n in evidence["nodes"] if "Commit" in n["labels"]]
            assert all(n["revision"] for n in commits)
    finally:
        graph.graph.delete()
