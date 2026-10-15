"""Post-hoc scorer. Labels never enter the blind ranking/verification process."""

import json
from collections import Counter
from pathlib import Path


def score(output: Path, labels):
    blind = json.loads((output / "blind-results.json").read_text())
    rows = []
    for item in blind:
        inv = json.loads((output / item["investigation"]).read_text())
        label = labels[item["case"]]

        def is_culprit(s):
            return any(
                all(s[k] == c[k] for k in ("commit", "path", "function")) for c in label["culprits"]
            )

        targets = {s["id"] for s in inv["suspects"] if is_culprit(s)}
        if label["culprits"] and len(targets) != len(label["culprits"]):
            raise AssertionError(f"Missing ground-truth candidate in {item['case']}")
        tier_checks = {
            name: [s["tier"] for s in inv["suspects"] if s["function"] == name]
            for name in label["expected_tiers"]
        }
        for name, expected in label["expected_tiers"].items():
            assert tier_checks[name] == [expected], (item["case"], name, tier_checks)
        for name, strategy in item["strategies"].items():
            ranks = [i + 1 for i, s in enumerate(strategy["order"]) if s in targets]
            rows.append(
                {
                    "case": item["case"],
                    "title": label["title"],
                    "strategy": name,
                    "eligible": bool(targets),
                    "first_relevant_rank": min(ranks) if ranks else None,
                    "all_culprits_top3": bool(targets) and targets.issubset(strategy["order"][:3]),
                    "candidate_count": len(inv["suspects"]),
                    "experiments": len(strategy["experiments"]),
                    "outcomes": dict(Counter(e["status"] for e in strategy["experiments"])),
                    "total_seconds": strategy["shared_acquisition_seconds"]
                    + strategy["verification_seconds"],
                    "tier_checks": tier_checks,
                }
            )
    summaries = {}
    for name in ("recency", "coverage", "graph"):
        selected = [r for r in rows if r["strategy"] == name]
        eligible = [r for r in selected if r["eligible"]]
        counts = Counter()
        for r in selected:
            counts.update(r["outcomes"])
        n = sum(counts.values())
        summaries[name] = {
            "eligible_cases": len(eligible),
            "top1": sum(r["first_relevant_rank"] == 1 for r in eligible) / len(eligible),
            "top3": sum(r["first_relevant_rank"] <= 3 for r in eligible) / len(eligible),
            "mrr": sum(1 / r["first_relevant_rank"] for r in eligible) / len(eligible),
            "all_culprits_top3": sum(r["all_culprits_top3"] for r in eligible) / len(eligible),
            "experiments": n,
            "total_seconds": sum(r["total_seconds"] for r in selected),
            "outcomes": dict(counts),
            "outcome_rates": {
                status: counts[status] / n
                for status in ("VERIFIED", "SUPPORTED", "REJECTED", "INCONCLUSIVE", "ERROR")
            },
        }
    bisects = []
    for item in blind:
        b = item["bisect"]
        eligible = bool(labels[item["case"]]["culprits"]) and "skipped" not in b
        bisects.append(
            {
                "case": item["case"],
                "eligible": eligible,
                "correct_commit": eligible
                and b.get("exit_code") == 0
                and b.get("first_bad_commit")
                in {c["commit"] for c in labels[item["case"]]["culprits"]},
                **b,
            }
        )
    result = {"summaries": summaries, "cases": rows, "bisect": bisects}
    (output / "metrics.json").write_text(json.dumps(result, indent=2) + "\n")
    lines = [
        "# Blind benchmark — recorded results",
        "",
        "Synthetic trusted fixtures; runtime-label-blind, not an external held-out study. Localization uses any member of the declared causal set; joint-set recall is recorded separately. Invalid regression boundaries are excluded from localization, included in outcome counts.",
        "",
        "All methods share one genuine investigation/candidate acquisition per case. Coverage ablation removes only static-path relevance. Timings include shared acquisition plus independently executed verification; they are not independent implementation speed comparisons. Fixed policy: try top three candidates, stop on VERIFIED. No label-guided stopping.",
        "",
        "| Strategy | Eligible | Top-1 | Top-3 | MRR | Experiments | Total seconds |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for name, s in summaries.items():
        lines.append(
            f"| {name} | {s['eligible_cases']} | {s['top1']:.1%} | {s['top3']:.1%} | {s['mrr']:.3f} | {s['experiments']} | {s['total_seconds']:.2f} |"
        )
    lines += [
        "",
        "| Strategy | VERIFIED | SUPPORTED | REJECTED | INCONCLUSIVE | ERROR |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for name, s in summaries.items():
        lines.append(
            "| "
            + name
            + " | "
            + " | ".join(
                f"{s['outcomes'].get(k, 0)} ({s['outcome_rates'][k]:.1%})"
                for k in ("VERIFIED", "SUPPORTED", "REJECTED", "INCONCLUSIVE", "ERROR")
            )
            + " |"
        )
    lines += [
        "",
        "| Case | Scenario | Recency rank | Coverage rank | Graph rank |",
        "| --- | --- | ---: | ---: | ---: |",
    ]
    for item in blind:
        selected = [r for r in rows if r["case"] == item["case"]]
        lines.append(
            "| "
            + item["case"]
            + " | "
            + labels[item["case"]]["title"]
            + " | "
            + " | ".join(str(r["first_relevant_rank"] or "excluded") for r in selected)
            + " |"
        )
    lines += [
        "",
        "## Git bisect (commit-level only)",
        "",
        "| Case | First bad commit | Matches a causal commit | Seconds |",
        "| --- | --- | --- | ---: |",
    ]
    for b in bisects:
        lines.append(
            f"| {b['case']} | {b.get('first_bad_commit', 'skipped: invalid boundary')} | {b['correct_commit'] if b['eligible'] else 'not scored'} | {b.get('duration_seconds', 0):.3f} |"
        )
    lines += [
        "",
        "Bisect uses uninstrumented pytest in a separate trusted clone. Most histories have one candidate commit; b09 has three. Commit correctness is not function-level accuracy, and these timings do not establish a speed advantage for CodeWitness.",
    ]
    delta = summaries["graph"]["top1"] - summaries["coverage"]["top1"]
    lines += [
        "",
        f"Observed graph-minus-coverage Top-1 difference: **{delta * 100:.1f} percentage points** on this small constructed suite. This is not a population accuracy estimate. Inspect b11’s optional call/default-metadata case for static-only evidence, b03 for an observed-coverage tie, b06 for non-unique interacting causes, and b07/b08 for inconclusive outcomes.",
        "",
        "Each case directory preserves the investigation, baseline logs, real evidence subgraphs, independently executed strategy reports, Git bisect actions, and a Git bundle. Reproduce with `.venv/bin/python scripts/benchmark.py --output /tmp/codewitness-benchmark-new`. Timing and run IDs vary. See `docs/benchmark-methodology.md` for limitations.",
    ]
    (output / "summary.md").write_text("\n".join(lines) + "\n")
    return result
