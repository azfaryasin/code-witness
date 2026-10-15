import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from app.api.main import create_app
from app.core.config import Settings
from app.graph.store import GraphStore
from app.services.repository import RepositoryManager
from fastapi.testclient import TestClient
from phase3_fixtures import fixture_repository

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.getenv("CODEWITNESS_INTEGRATION") != "1", reason="Requires real FalkorDB"
    ),
]


def test_graph_outage_returns_explicit_503(tmp_path):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
    from local_graph import local_graph
    from redis import Redis

    with local_graph() as env:
        settings = Settings(
            graph_host=env["FALKORDB_HOST"],
            graph_port=int(env["FALKORDB_PORT"]),
            repository_roots=[tmp_path],
        )
        with TestClient(create_app(settings)) as client:
            assert client.get("/api/v1/health").status_code == 200
            Redis(host=settings.graph_host, port=settings.graph_port).shutdown(nosave=True)
            response = client.get("/api/v1/health")
            assert response.status_code == 503
            assert response.json() == {"detail": "Evidence graph unavailable"}
            assert client.get("/api/v1/health/live").status_code == 200


def test_real_process_restart_does_not_resume_investigation(tmp_path):
    import signal
    import socket
    import subprocess

    path, _, _, git = fixture_repository(tmp_path, "direct")
    marker = tmp_path / "bad-worker-started"
    test = (
        "import time\nfrom pathlib import Path\nfrom auth import valid\ndef test_session():\n"
        f"    if not valid('ok'):\n        Path({str(marker)!r}).write_text('started')\n        time.sleep(2)\n"
        "    assert valid('ok') is True\n"
    )
    (path / "test_auth.py").write_text(test)
    (path / "auth.py").write_text("def valid(token):\n    return True\n")
    git("add", ".")
    git("commit", "-qm", "baseline for restart")
    good = git("rev-parse", "HEAD")
    (path / "auth.py").write_text("def valid(token):\n    return False\n")
    git("commit", "-qam", "changed behavior")
    bad = git("rev-parse", "HEAD")
    settings = Settings(
        repository_roots=[tmp_path],
        trusted_repositories=[path],
        graph_name="restart_" + uuid4().hex,
    )
    graph = GraphStore(settings)
    repo = RepositoryManager([tmp_path]).register(str(path))
    graph.register(repo)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    root = Path(__file__).resolve().parents[2]
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    env = {
        **os.environ,
        "PYTHONPATH": str(root / "backend"),
        "TMPDIR": str(scratch),
        "CODEWITNESS_REPOSITORY_ROOTS": str(tmp_path),
        "CODEWITNESS_TRUSTED_REPOSITORIES": str(path),
        "FALKORDB_GRAPH": settings.graph_name,
    }
    url = f"http://127.0.0.1:{port}"
    processes = []
    with (tmp_path / "api.log").open("w") as log:

        def start():
            p = subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "uvicorn",
                    "app.api.main:app",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    str(port),
                ],
                env=env,
                cwd=root,
                stdout=log,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
            processes.append(p)
            for _ in range(100):
                try:
                    if httpx.get(url + "/api/v1/health/live").status_code == 200:
                        return p
                except httpx.HTTPError:
                    pass
                time.sleep(0.05)
            raise AssertionError("API did not start")

        try:
            p = start()
            with ThreadPoolExecutor(1) as executor:
                request = executor.submit(
                    httpx.post,
                    url + "/api/v1/investigations",
                    json={
                        "repository_id": repo.id,
                        "good": good,
                        "bad": bad,
                        "test_id": "test_auth.py::test_session",
                        "timeout_seconds": 5,
                    },
                    timeout=15,
                )
                for _ in range(200):
                    if marker.exists():
                        break
                    time.sleep(0.025)
                assert marker.exists()
                os.killpg(p.pid, signal.SIGKILL)
                p.wait()
                with pytest.raises(httpx.HTTPError):
                    request.result()
            assert graph.query("MATCH (r:TestRun) RETURN count(r)") == [[1]]
            assert graph.query("MATCH (i:Investigation) RETURN count(i)") == [[0]]
            start()
            assert httpx.get(url + f"/api/v1/repositories/{repo.id}/investigations").json() == []
            assert graph.query("MATCH (r:TestRun) RETURN count(r)") == [[1]]
            # The separately sessioned trusted worker finishes; a hard crash can leave snapshots.
            time.sleep(2.5)
            assert list(scratch.glob("codewitness-run-*"))
        finally:
            for p in processes:
                if p.poll() is None:
                    p.terminate()
                    p.wait(timeout=10)
            graph.graph.delete()
