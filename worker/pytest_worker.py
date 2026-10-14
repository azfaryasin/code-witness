"""Trusted-fixture execution only. This process is NOT a security sandbox."""

import importlib.metadata
import json
import os
import platform
import resource
import sys
from pathlib import Path


def main():
    checkout, artifacts, test_id, timeout = sys.argv[1:]
    artifacts = Path(artifacts)
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    resource.setrlimit(resource.RLIMIT_CPU, (int(timeout) + 1, int(timeout) + 2))
    resource.setrlimit(resource.RLIMIT_FSIZE, (8 * 1024 * 1024, 8 * 1024 * 1024))
    resource.setrlimit(resource.RLIMIT_AS, (1024 * 1024 * 1024, 1024 * 1024 * 1024))
    environment = {
        "python": sys.version,
        "platform": platform.platform(),
        "isolation": "trusted-fixture-process-only",
        "network": "not isolated",
    }
    for package in ("pytest", "pytest-cov", "coverage"):
        try:
            environment[package] = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:
            environment[package] = "MISSING"
    (artifacts / "environment.json").write_text(json.dumps(environment))
    if "MISSING" in environment.values():
        print("Required worker dependencies missing", file=sys.stderr)
        return 4
    # The API never imports the repository. Imports happen only in this worker.
    sys.dont_write_bytecode = True
    os.chdir(checkout)
    sys.path[:0] = [checkout, str(Path(checkout) / "src")]
    import pytest

    args = [
        "-p",
        "pytest_cov",
        "-c",
        str(artifacts / "pytest.ini"),
        "--rootdir=" + checkout,
        "--confcutdir=" + checkout,
        "--override-ini=addopts=",
        "--cov=.",
        "--cov-config=" + str(artifacts / "coverage.ini"),
        "--cov-context=test",
        "--cov-report=json:" + str(artifacts / "coverage.json"),
        "--junitxml=" + str(artifacts / "junit.xml"),
        "-q",
        "--",
        test_id,
    ]
    (artifacts / "pytest-command.json").write_text(
        json.dumps([sys.executable, "-m", "pytest", *args])
    )
    return int(pytest.main(args))


if __name__ == "__main__":
    raise SystemExit(main())
