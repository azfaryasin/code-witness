# Phase 6 benchmark methodology

## What was evaluated

Eleven new deterministic Python/Git histories exercise the existing pipeline. These cases were not in the Phase 3–5 demo suite. They were designed in this project with knowledge of its documented scope, so **runtime blindness is not an independent external held-out evaluation**. No claim of general real-world accuracy or production readiness follows from this study.

The source generator and labels are in `benchmarks/cases.py`, outside production. `scripts/benchmark.py` creates neutral repository IDs b01–b11 with generic revision subjects and fixed author/committer dates. Source bytes, tests, and original Git SHAs are deterministic; timestamps, artifact paths, synthetic experiment commits, IDs, and durations are not. No labels are committed inside the repositories.

The orchestrator retains scoring labels only in parent memory until `benchmarks/engine.py` exits. The separate engine receives a manifest containing only case ID, repository path, good/bad revisions, and test ID. It imports production services and label-free strategy ordering, never the generator or scorer. This is a data-flow separation, not an OS security boundary against a malicious engine. Scoring happens afterward; labels are then exported for judges. Case definitions and production ranking SHA-256 fingerprints accompany the results. Neither labels nor ranking rules were tuned after observing results.

## Cases and limits

| ID | Scenario | What it probes |
| --- | --- | --- |
| b01 | Direct changed line | Tier 1 from real test-attributed coverage |
| b02 | Indirect function chain | Coverage already observes the changed leaf; static graph need not add accuracy |
| b03 | Multiple executed changes | Equivalent refactor and real regression both Tier 1; deterministic tie puts culprit second |
| b04 | Executed function, unexecuted changed branch | Tier 2 decoy versus Tier 1 causal function |
| b05 | Unrelated change in same commit | Tier 4 decoy versus covered causal function |
| b06 | Two interacting changes | Two zero values both become one; product fails. Reverting either restores passing. A VERIFIED candidate need not be unique |
| b07 | Patch isolation failure | Adjacent one-line functions form a crossing-boundary diff hunk; safe isolation is refused |
| b08 | Invalid baseline | Both revisions fail; no valid regression boundary or culprit label. Included in outcome rates, excluded from localization |
| b09 | Three candidate commits | Earlier culprit in unchanged file, two later unrelated edits. Coverage correspondence requires identical file bytes |
| b10 | Dynamic registry dispatch | Static resolution misses a dynamic call; actual coverage still localizes it |
| b11 | Default metadata with optional call | `entry` reads `target.__defaults__` when no argument is given and calls `target(value)` on its alternative path. The latter real AST edge is not executed by this test. Changing the default affects the test without executing the target body: Tier 3 |

Every eligible case has at most three candidates. Thus 100% Top-3 mainly confirms candidate inclusion, not performance over a large search space. In b06, the strategy runs verify the first member only; either-removal symmetry follows from the fixture construction, not a separately recorded second-member experiment.

b11 deliberately probes the static-only boundary; it is not a representative random sample. Its static edge is extracted from actual Python source, never inserted by a test. The explanation calls it inference, not observed execution. This single case accounts for the measured graph advantage. Names and within-tier tie breakers can affect small-suite results. No performance claim should be extrapolated from it.

## Frozen comparison protocol

All strategies use the identical candidate universe and one shared real investigation, including baseline pytest runs and graph import. This is a **ranking ablation**, not three separately optimized implementations:

- **Recency:** newest commit first; ties by path, function, ID. No coverage or dependency data affects ordering.
- **Coverage:** retain only observed tiers 1/2 and changed-line overlap; collapse all other candidates to tier 4. Historical same-source identity safeguards and deterministic ties remain identical. No static path can promote a candidate.
- **Graph:** existing production order, unchanged: tier, bounded static distance, descending covered changed-line count, commit/path/function/ID.

Each strategy independently verifies its first three candidates, stopping only on VERIFIED. It never reads correctness labels or stops on a scorer’s answer. Each experiment requests two repetitions per stage, a three-second worker timeout, function scope, and reapplication. Reports are newly executed for each strategy, not replayed or cached. SUPPORTED is therefore zero by protocol; the backend still tests that status when reapplication is explicitly omitted. A timeout or unsafe patch is not counted as a successful localization experiment.

Localization Top-k is whether any labeled causal candidate occurs in the first k suspects. MRR uses the first such rank. The joint causal set is also scored via `all_culprits_top3`; this separates b06’s interaction from a unique culprit claim. b08 is excluded from these accuracy denominators. Status rates use **all attempted experiments**, not only successful or localization-eligible cases.

Each reported total time is shared investigation acquisition plus that strategy’s independently measured verification time, summed over cases. Rank sorting time is negligible and not measured separately. The shared acquisition includes graph work even for recency and coverage ablations. Fixed strategy order, warm caches, a single host, and a single sample preclude a statistically defensible speed comparison.

## Recorded results and reproduction

[Machine-readable metrics](benchmark-results/metrics.json) · [Generated summary](benchmark-results/summary.md) · [Inputs](benchmark-results/inputs.json) · [Revealed labels](benchmark-results/labels.json) · [Environment/fingerprints](benchmark-results/metadata.json)

Ten valid regression boundaries gave Top-1 **50% / 80% / 90%** and Top-3 **100% / 100% / 100%** for recency / coverage / graph. The methods executed **18 / 14 / 13** experiments respectively. Graph versus coverage improved Top-1 by one case (10 percentage points), not by ten independently demonstrated improvements. b03 remains a ranking tie failure; b07 remains unverifiable; b08 remains inconclusive. Graph dependencies added no localization benefit in the ordinary observed call chain or dynamic-dispatch cases.

All **45 actual experiment reports**, baseline logs, evidence IDs/paths, and Git histories are retained in the case directories. There is no pre-recorded-data fallback in production. Runtime temporary paths in exports no longer exist. Git bundles preserve the original fixture history for inspection.

```bash
uv sync --frozen --group integration
.venv/bin/python scripts/benchmark.py --output /tmp/codewitness-benchmark-new
.venv/bin/python scripts/validate_benchmark.py /tmp/codewitness-benchmark-new
# Refuses an existing output directory to avoid overwriting evidence.
# Inspect original source/history without rerunning:
git clone docs/benchmark-results/b11/history.bundle /tmp/codewitness-b11-inspection
```

The complete run starts an actual disposable FalkorDBLite server; it needs local sockets/process execution. No Docker, LLM API, or repository dependency installation is involved. Only generated, reviewed trusted repositories are executed.

## Git bisect comparison

Git bisect already searches a good/bad revision boundary to identify the first bad **commit**, and `git bisect run` automates the test predicate. This is a strong existing solution, not a missing feature invented by CodeWitness. [Official Git bisect documentation](https://git-scm.com/docs/git-bisect).

The benchmark ran real `git bisect run` against uninstrumented pytest in separate trusted clones. It found a labeled causal commit for all ten eligible histories; b08 was skipped because observed baselines did not establish a regression. Most cases have just one candidate commit. b09 exercises three commits, with the first candidate commit causal; full argv, stdout/stderr, exit codes and bisect log are in [b09/bisect.json](benchmark-results/b09/bisect.json). Failures would be retained rather than interpreted as successful localization.

In b05, bisect identifies the single commit containing both `archive` and `price`. CodeWitness ranks `price` Tier 1 and `archive` Tier 4, then verifies the isolated `price` removal/reapplication. That is function-level narrowing **within** the same commit. Conversely, b03 puts both executed functions in Tier 1 and requires two experiments. Git bisect does not need CodeWitness to identify the commit, and these results do not show CodeWitness is universally faster.

Git blame annotates lines with their last modifying revision and authorship; this is useful provenance, not a test intervention. [Official Git blame documentation](https://git-scm.com/docs/git-blame). Code attribution likewise answers who/tool/session produced code when such metadata exists; CodeWitness does not implement agent-session attribution. Conventional coverage already provides execution evidence, including dynamic contexts. CodeWitness uses that existing capability and adds revision-aware joins, bounded inferred paths, conservative interventions, and retained reports. [Coverage.py measurement contexts](https://coverage.readthedocs.io/en/latest/contexts.html).
