"""Blind process: reads public inputs only, never imports generators or scoring labels."""

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.core.config import Settings  # noqa: E402
from app.coverage.service import CoverageService  # noqa: E402
from app.graph.store import GraphStore  # noqa: E402
from app.models.evidence import InvestigationRequest  # noqa: E402
from app.models.verification import VerificationRequest  # noqa: E402
from app.ranking.service import RankingService  # noqa: E402
from app.services.repository import RepositoryManager  # noqa: E402
from app.verification.service import VerificationService  # noqa: E402
from strategies import orders  # noqa: E402


def dump(path, value):
    path.write_text(json.dumps(value, indent=2) + "\n")


def bisect(case, directory, good_run, bad_run):
    if (good_run.outcome, bad_run.outcome) != ("PASSED", "FAILED"):
        return {"skipped": "Actual baselines do not establish PASS/FAIL"}
    start = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="codewitness-bisect-") as temp:
        clone = Path(temp) / "repo"
        env = {
            **os.environ,
            "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_NOSYSTEM": "1",
        }
        log = []

        def run(argv):
            p = subprocess.run(argv, cwd=temp, env=env, capture_output=True, text=True, timeout=60)
            log.append(
                {"argv": argv, "exit_code": p.returncode, "stdout": p.stdout, "stderr": p.stderr}
            )
            return p

        run(["git", "clone", "--quiet", "--no-hardlinks", case["path"], str(clone)])
        prefix = ["git", "-c", "core.hooksPath=/dev/null", "-C", str(clone)]
        run([*prefix, "bisect", "start", case["bad"], case["good"]])
        ini = Path(temp) / "pytest.ini"
        ini.write_text("[pytest]\n")
        result = run(
            [
                *prefix,
                "bisect",
                "run",
                sys.executable,
                "-m",
                "pytest",
                "-q",
                "-c",
                str(ini),
                case["test_id"],
            ]
        )
        found = run([*prefix, "rev-parse", "refs/bisect/bad"]).stdout.strip()
        bisect_log = run([*prefix, "bisect", "log"]).stdout
        run([*prefix, "bisect", "reset"])
        output = {
            "exit_code": result.returncode,
            "first_bad_commit": found,
            "duration_seconds": time.monotonic() - start,
            "actions": log,
            "bisect_log": bisect_log,
            "granularity": "commit; fresh trusted clone, pytest without coverage",
        }
        dump(directory / "bisect.json", output)
        return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    cases = json.loads(args.manifest.read_text())
    results = []
    for case in cases:
        assert set(case) == {"id", "path", "good", "bad", "test_id"}
        path = Path(case["path"])
        settings = Settings(
            repository_roots=[path.parent],
            trusted_repositories=[path],
            graph_name="blind_" + uuid4().hex,
        )
        graph = GraphStore(settings)
        manager = RepositoryManager(settings.repository_roots)
        directory = args.output / case["id"]
        directory.mkdir(parents=True)
        try:
            repo = manager.register(str(path))
            graph.register(repo)
            coverage = CoverageService(settings, manager, graph)
            start = time.monotonic()
            inv = RankingService(manager, graph, coverage).investigate(
                repo,
                InvestigationRequest(
                    repository_id=repo.id,
                    good=case["good"],
                    bad=case["bad"],
                    test_id=case["test_id"],
                    timeout_seconds=3,
                ),
            )
            acquisition = time.monotonic() - start
            dump(directory / "investigation.json", inv.model_dump(mode="json"))
            dump(
                directory / "baselines.json",
                [
                    graph.run(inv.good_run_id).model_dump(mode="json"),
                    graph.run(inv.bad_run_id).model_dump(mode="json"),
                ],
            )
            for s in inv.suspects:
                dump(
                    directory / f"evidence-{s.id}.json",
                    graph.evidence(inv.id, s.id).model_dump(mode="json"),
                )
            commits = [c.sha for c in manager.commits(repo, inv.good, inv.bad)]
            ordered = orders(inv, commits)
            strategies = {}
            service = VerificationService(settings, manager, graph, coverage)
            for name, suspects in ordered.items():
                start = time.monotonic()
                experiments = []
                # Fixed stopping rule, independent of labels: top three, stop only on VERIFIED.
                for suspect in suspects[:3]:
                    request = VerificationRequest(
                        repository_id=repo.id,
                        good=inv.good,
                        bad=inv.bad,
                        test_id=inv.test_id,
                        investigation_id=inv.id,
                        candidate_change_id=suspect.change_id,
                        suspect_id=suspect.id,
                        repeats=2,
                        timeout_seconds=3,
                        reapply=True,
                    )
                    experiment = service.execute(service.create(request).id)
                    filename = f"{name}-{len(experiments) + 1}.json"
                    dump(
                        directory / filename, service.report(experiment.id).model_dump(mode="json")
                    )
                    experiments.append(
                        {
                            "suspect_id": suspect.id,
                            "status": experiment.status,
                            "report": str(Path(case["id"]) / filename),
                        }
                    )
                    if experiment.status == "VERIFIED":
                        break
                strategies[name] = {
                    "order": [s.id for s in suspects],
                    "experiments": experiments,
                    "verification_seconds": time.monotonic() - start,
                    "shared_acquisition_seconds": acquisition,
                }
            b = bisect(case, directory, graph.run(inv.good_run_id), graph.run(inv.bad_run_id))
            results.append(
                {
                    "case": case["id"],
                    "investigation": str(Path(case["id"]) / "investigation.json"),
                    "strategies": strategies,
                    "bisect": {k: v for k, v in b.items() if k not in {"actions", "bisect_log"}},
                }
            )
            dump(args.output / "blind-results.json", results)
            print(
                case["id"],
                inv.status,
                {k: [e["status"] for e in v["experiments"]] for k, v in strategies.items()},
                flush=True,
            )
        finally:
            graph.graph.delete()


if __name__ == "__main__":
    main()
