"""Opt-in integration tests: no graph mocks and no silent connection-failure skips."""

import os
from uuid import uuid4

import pytest
from app.api.main import create_app
from app.core.config import Settings
from app.graph.store import GraphStore
from fastapi.testclient import TestClient

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.getenv("CODEWITNESS_INTEGRATION") != "1",
        reason="Set CODEWITNESS_INTEGRATION=1 with real FalkorDB",
    ),
]


def test_real_graph_indexing_is_revision_aware_and_idempotent(history, tmp_path):
    path, good, bad, _ = history
    settings = Settings(repository_roots=[tmp_path], graph_name="test_" + uuid4().hex)
    graph = GraphStore(settings)
    try:
        graph.ready()
        client = TestClient(create_app(settings))
        assert client.get("/api/v1/health").status_code == 200
        registered = client.post("/api/v1/repositories", json={"path": str(path)})
        assert registered.status_code == 201, registered.text
        rid = registered.json()["id"]
        url = f"/api/v1/repositories/{rid}/index"
        first = client.post(url, json={"good": good, "bad": bad})
        assert first.status_code == 200, first.text
        assert first.json()["functions"] == 4
        before = graph.query("MATCH (n) RETURN count(n)")[0][0]
        second = client.post(url, json={"good": good, "bad": bad})
        assert second.status_code == 200, second.text
        assert graph.query("MATCH (n) RETURN count(n)")[0][0] == before
        rows = graph.query(
            "MATCH (c:Commit)-[:CONTAINS]->(:Change)-[m:MODIFIES]->"
            "(f:FunctionVersion) RETURN c.sha,m.side,f.revision,f.qualified_name"
        )
        assert sorted(rows) == sorted([[bad, "old", good, "valid"], [bad, "new", bad, "valid"]])
        assert (
            graph.query(
                "MATCH (:FunctionVersion)-[c:STATIC_CALLS]->(:FunctionVersion) RETURN count(c)"
            )[0][0]
            == 2
        )
        commits = client.get(f"/api/v1/repositories/{rid}/commits")
        assert {c["sha"] for c in commits.json()} == {good, bad}
    finally:
        graph.graph.delete()
