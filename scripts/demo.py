"""Run the real local CodeWitness stack and a disposable trusted fixture."""

import argparse
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path

import redislite

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend" / "tests"))
from phase3_fixtures import fixture_repository  # noqa: E402


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def wait_url(url, processes):
    for _ in range(180):
        if any(p.poll() is not None for p in processes):
            raise RuntimeError("A demo service exited. Inspect the service output above.")
        try:
            with urllib.request.urlopen(url, timeout=2) as response:
                if response.status == 200:
                    return
        except (urllib.error.URLError, TimeoutError):
            time.sleep(0.5)
    raise RuntimeError(f"Service did not become ready: {url}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=3000)
    parser.add_argument("--no-open", action="store_true")
    parser.add_argument("--dev", action="store_true")
    args = parser.parse_args()
    for executable in ("git", "node", "npm"):
        if shutil.which(executable) is None:
            raise RuntimeError(f"Missing {executable}; see docs/phase5.md prerequisites")
    if not args.dev and not (ROOT / "frontend" / ".next" / "BUILD_ID").is_file():
        raise RuntimeError("Production dashboard is not built; run ./scripts/demo.sh first")
    for binary in ("redis-server", "falkordb.so"):
        if not (Path(redislite.__file__).parent / "bin" / binary).is_file():
            raise RuntimeError(
                "FalkorDBLite binaries missing; uv sync --frozen --group integration"
            )
    processes = []

    def stop(*_):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, stop)
    with tempfile.TemporaryDirectory(prefix="codewitness-demo-") as directory:
        root = Path(directory)
        repo, good, bad, _ = fixture_repository(root, "unrelated")
        graph_port, api_port = free_port(), free_port()
        binaries = Path(redislite.__file__).parent / "bin"
        graph_log = open(root / "graph.log", "w")
        try:
            processes.append(
                subprocess.Popen(
                    [
                        str(binaries / "redis-server"),
                        "--bind",
                        "127.0.0.1",
                        "--port",
                        str(graph_port),
                        "--loadmodule",
                        str(binaries / "falkordb.so"),
                        "--dir",
                        directory,
                        "--save",
                        "",
                        "--appendonly",
                        "no",
                    ],
                    stdout=graph_log,
                    stderr=subprocess.STDOUT,
                )
            )
            env = {
                **os.environ,
                "PYTHONPATH": str(ROOT / "backend"),
                "FALKORDB_HOST": "127.0.0.1",
                "FALKORDB_PORT": str(graph_port),
                "FALKORDB_GRAPH": "codewitness_demo",
                "CODEWITNESS_REPOSITORY_ROOTS": directory,
                "CODEWITNESS_TRUSTED_REPOSITORIES": str(repo),
            }
            processes.append(
                subprocess.Popen(
                    [
                        sys.executable,
                        "-m",
                        "uvicorn",
                        "app.api.main:app",
                        "--host",
                        "127.0.0.1",
                        "--port",
                        str(api_port),
                    ],
                    cwd=ROOT,
                    env=env,
                )
            )
            api_url = f"http://127.0.0.1:{api_port}"
            wait_url(api_url + "/api/v1/health", processes)
            request = urllib.request.Request(
                api_url + "/api/v1/repositories",
                data=json.dumps({"path": str(repo)}).encode(),
                headers={"Content-Type": "application/json"},
            )
            with urllib.request.urlopen(request) as response:
                rid = json.load(response)["id"]
            processes.append(
                subprocess.Popen(
                    [
                        "npm",
                        "--prefix",
                        "frontend",
                        "run",
                        "dev" if args.dev else "start",
                        "--",
                        "--port",
                        str(args.port),
                    ],
                    cwd=ROOT,
                    env={**env, "CODEWITNESS_API_URL": api_url},
                    start_new_session=True,
                )
            )
            url = f"http://127.0.0.1:{args.port}/?repo={rid}"
            wait_url(url, processes)
            print(
                f"\nREAL DEMO READY: {url}\nGood: {good}\nBad: {bad}\nTest: test_auth.py::test_session\nSelect Start investigation, then Verify candidate. Ctrl+C stops all services.\n",
                flush=True,
            )
            if not args.no_open:
                webbrowser.open(url)
            while all(p.poll() is None for p in processes):
                time.sleep(1)
            failures = [
                (name, p.returncode)
                for name, p in zip(("FalkorDB", "FastAPI", "Next.js"), processes)
                if p.poll() is not None
            ]
            graph_log.flush()
            if processes[0].poll() is not None:
                print((root / "graph.log").read_text(), file=sys.stderr)
            raise RuntimeError(f"Demo service exited unexpectedly: {failures}")
        except KeyboardInterrupt:
            pass
        except Exception:
            graph_log.flush()
            print((root / "graph.log").read_text(), file=sys.stderr)
            raise
        finally:
            signal.signal(signal.SIGTERM, signal.SIG_IGN)
            signal.signal(signal.SIGINT, signal.SIG_IGN)
            for p in reversed(processes):
                if p.poll() is None:
                    if p is processes[-1] and len(processes) == 3:
                        os.killpg(p.pid, signal.SIGTERM)
                    else:
                        p.terminate()
                    try:
                        p.wait(timeout=15)
                    except subprocess.TimeoutExpired:
                        if p is processes[-1] and len(processes) == 3:
                            os.killpg(p.pid, signal.SIGKILL)
                        else:
                            p.kill()
                        p.wait()
            graph_log.close()


if __name__ == "__main__":
    main()
