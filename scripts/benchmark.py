"""Generate reviewed histories, execute a blind child process, then reveal scoring labels."""

import argparse
import hashlib
import json
import os
import platform
import subprocess
import sys
import tempfile
from pathlib import Path

from local_graph import local_graph

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "benchmarks"))
from cases import build  # noqa: E402
from score import score  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "docs" / "benchmark-results")
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory(prefix="codewitness-blind-inputs-") as temp:
        cases, labels = build(Path(temp))
        manifest = Path(temp) / "inputs.json"
        manifest.write_text(json.dumps(cases))
        # Labels exist only in this parent's memory until the blind subprocess exits.
        with local_graph() as graph_env:
            subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "benchmarks" / "engine.py"),
                    str(manifest),
                    str(output),
                ],
                env={**os.environ, **graph_env},
                cwd=ROOT,
                check=True,
                timeout=1200,
            )
        for case in cases:
            subprocess.run(
                [
                    "git",
                    "-C",
                    case["path"],
                    "bundle",
                    "create",
                    str(output / case["id"] / "history.bundle"),
                    "--all",
                ],
                check=True,
                capture_output=True,
            )
        (output / "inputs.json").write_text(json.dumps(cases, indent=2) + "\n")
        (output / "labels.json").write_text(json.dumps(labels, indent=2) + "\n")
        metadata = {
            "python": sys.version,
            "platform": platform.platform(),
            "git": subprocess.check_output(["git", "--version"], text=True).strip(),
            "protocol": "11 synthetic cases; 2 repeats; top-3 stop on VERIFIED; reapply; 3 second test timeout",
            "sha256": {
                str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in [
                    ROOT / "benchmarks" / "cases.py",
                    ROOT / "benchmarks" / "strategies.py",
                    ROOT / "backend" / "app" / "ranking" / "service.py",
                ]
            },
        }
        (output / "metadata.json").write_text(json.dumps(metadata, indent=2) + "\n")
        result = score(output, labels)
        print(json.dumps(result["summaries"], indent=2))


if __name__ == "__main__":
    main()
