"""Disposable real graph for evaluation; never a replacement for unavailable production data."""

import socket
import subprocess
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

import redislite
from redis import Redis
from redis.exceptions import RedisError


@contextmanager
def local_graph():
    binaries = Path(redislite.__file__).parent / "bin"
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    with tempfile.TemporaryDirectory(prefix="codewitness-evaluation-graph-") as directory:
        with open(Path(directory) / "server.log", "w+") as log:
            process = subprocess.Popen(
                [
                    str(binaries / "redis-server"),
                    "--bind",
                    "127.0.0.1",
                    "--port",
                    str(port),
                    "--loadmodule",
                    str(binaries / "falkordb.so"),
                    "--dir",
                    directory,
                    "--save",
                    "",
                    "--appendonly",
                    "no",
                ],
                stdout=log,
                stderr=subprocess.STDOUT,
            )
            try:
                client = Redis(host="127.0.0.1", port=port, socket_connect_timeout=1)
                for _ in range(100):
                    try:
                        if client.ping():
                            break
                    except RedisError:
                        if process.poll() is not None:
                            log.seek(0)
                            raise RuntimeError(log.read())
                        time.sleep(0.1)
                else:
                    raise RuntimeError("Disposable graph failed readiness")
                yield {"FALKORDB_HOST": "127.0.0.1", "FALKORDB_PORT": str(port)}
            finally:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
