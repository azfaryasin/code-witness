"""Run tests against a disposable real FalkorDBLite server (no mocks)."""

import argparse
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import redislite
from redis import Redis
from redis.exceptions import RedisError


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--example-output", type=Path, help="Export a real unrelated-change fixture investigation"
    )
    parser.add_argument("--phase4-output", type=Path, help="Export real counterfactual evidence")
    args = parser.parse_args()
    binaries = Path(redislite.__file__).parent / "bin"
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        port = reservation.getsockname()[1]
    with tempfile.TemporaryDirectory(prefix="codewitness-graph-") as directory:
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
                    raise RuntimeError("FalkorDB did not start within 10 seconds")
                env = {
                    **os.environ,
                    "CODEWITNESS_INTEGRATION": "1",
                    "FALKORDB_HOST": "127.0.0.1",
                    "FALKORDB_PORT": str(port),
                }
                if args.example_output:
                    env["CODEWITNESS_EXAMPLE_OUTPUT"] = str(args.example_output.resolve())
                if args.phase4_output:
                    env["CODEWITNESS_PHASE4_OUTPUT"] = str(args.phase4_output.resolve())
                return subprocess.run(
                    [sys.executable, "-m", "pytest", "-q"], env=env, timeout=300
                ).returncode
            finally:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()


if __name__ == "__main__":
    raise SystemExit(main())
