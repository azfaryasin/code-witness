from app.api.main import create_app
from app.core.config import Settings
from fastapi.testclient import TestClient


def test_liveness_and_validation(tmp_path):
    client = TestClient(create_app(Settings(repository_roots=[tmp_path])))
    assert client.get("/api/v1/health/live").json() == {"status": "ok"}
    assert client.post("/api/v1/repositories", json={}).status_code == 422
    assert client.post("/api/v1/repositories", json={"path": "/missing"}).status_code == 400
    assert client.get("/api/v1/repositories/not-an-id/commits").status_code == 422
