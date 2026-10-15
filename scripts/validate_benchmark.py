"""Check recorded benchmark provenance and metrics without rerunning tests or inventing evidence."""

import argparse
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    output = parser.parse_args().output

    def read(path):
        return json.loads(path.read_text())

    results = read(output / "blind-results.json")
    count = 0
    executions = 0
    ids = set()
    for item in results:
        inv = read(output / item["investigation"])
        suspects = {s["id"]: s for s in inv["suspects"]}
        for sid, s in suspects.items():
            graph = read(output / item["case"] / f"evidence-{sid}.json")
            edges = {(e["source"], e["relationship"], e["target"]) for e in graph["edges"]}
            assert {n["id"] for n in graph["nodes"]} == set(s["evidence_ids"])
            for path in s["paths"]:
                assert all(
                    (a, r, b) in edges
                    for a, r, b in zip(path["nodes"], path["relationships"], path["nodes"][1:])
                )
        for strategy in item["strategies"].values():
            assert set(strategy["order"]) == set(suspects)
            for index, attempt in enumerate(strategy["experiments"]):
                assert attempt["suspect_id"] == strategy["order"][index]
                report = read(output / attempt["report"])
                e = report["experiment"]
                assert e["id"] not in ids
                ids.add(e["id"])
                assert e["state"] == "FINISHED" and e["status"] == attempt["status"]
                assert e["candidate"]["id"] == attempt["suspect_id"]
                runs = {r["id"]: r for r in report["runs"]}
                assert set(runs) == set(
                    e["good_runs"] + e["bad_runs"] + e["revert_runs"] + e["reapply_runs"]
                )
                assert all(
                    r["command"] and r["revision"] and r["started_at"] for r in runs.values()
                )
                if e["status"] == "VERIFIED":
                    for field, outcome, revision in [
                        ("good_runs", "PASSED", inv["good"]),
                        ("bad_runs", "FAILED", inv["bad"]),
                        ("revert_runs", "PASSED", e["reverted_revision"]),
                        ("reapply_runs", "FAILED", e["reapplied_revision"]),
                    ]:
                        assert len(e[field]) == 2
                        assert all(
                            runs[r]["outcome"] == outcome and runs[r]["revision"] == revision
                            for r in e[field]
                        )
                    assert e["bad_tree"] == e["reapplied_tree"] != e["reverted_tree"]
                    assert e["patch"] and e["patch_sha256"]
                count += 1
                executions += len(runs)
    print(
        f"{len(results)} investigations, {count} distinct experiments, {executions} recorded pytest runs: artifact consistency passed"
    )


if __name__ == "__main__":
    main()
