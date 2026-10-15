# Blind benchmark — recorded results

Synthetic trusted fixtures; runtime-label-blind, not an external held-out study. Localization uses any member of the declared causal set; joint-set recall is recorded separately. Invalid regression boundaries are excluded from localization, included in outcome counts.

All methods share one genuine investigation/candidate acquisition per case. Coverage ablation removes only static-path relevance. Timings include shared acquisition plus independently executed verification; they are not independent implementation speed comparisons. Fixed policy: try top three candidates, stop on VERIFIED. No label-guided stopping.

| Strategy | Eligible | Top-1 | Top-3 | MRR | Experiments | Total seconds |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| recency | 10 | 50.0% | 100.0% | 0.733 | 18 | 58.85 |
| coverage | 10 | 80.0% | 100.0% | 0.900 | 14 | 49.44 |
| graph | 10 | 90.0% | 100.0% | 0.950 | 13 | 46.82 |

| Strategy | VERIFIED | SUPPORTED | REJECTED | INCONCLUSIVE | ERROR |
| --- | ---: | ---: | ---: | ---: | ---: |
| recency | 9 (50.0%) | 0 (0.0%) | 5 (27.8%) | 4 (22.2%) | 0 (0.0%) |
| coverage | 9 (64.3%) | 0 (0.0%) | 2 (14.3%) | 3 (21.4%) | 0 (0.0%) |
| graph | 9 (69.2%) | 0 (0.0%) | 1 (7.7%) | 3 (23.1%) | 0 (0.0%) |

| Case | Scenario | Recency rank | Coverage rank | Graph rank |
| --- | --- | ---: | ---: | ---: |
| b01 | Direct changed line | 1 | 1 | 1 |
| b02 | Indirect dependency | 1 | 1 | 1 |
| b03 | Multiple executed changes | 2 | 2 | 2 |
| b04 | Executed function, unexecuted edit | 2 | 1 | 1 |
| b05 | Unrelated same-commit edit | 2 | 1 | 1 |
| b06 | Interacting changes | 1 | 1 | 1 |
| b07 | Cross-boundary patch isolation | 1 | 1 | 1 |
| b08 | Invalid regression boundary | excluded | excluded | excluded |
| b09 | Several commits | 3 | 1 | 1 |
| b10 | Dynamic call resolution | 1 | 1 | 1 |
| b11 | Default metadata and inferred dependency | 2 | 2 | 1 |

## Git bisect (commit-level only)

| Case | First bad commit | Matches a causal commit | Seconds |
| --- | --- | --- | ---: |
| b01 | 3fa502f405b2eb94a96a69dbcce4913d0f09a987 | True | 0.378 |
| b02 | 5ff6825cf6e401679e05fd16a32479d031ecc9e4 | True | 0.335 |
| b03 | 81d1026674ff3ec208790ae35f6cef9f632fd0f0 | True | 0.251 |
| b04 | ca2d5103145a2be37d2423e9198f3e89c455ecf5 | True | 0.253 |
| b05 | 931bad2a712a1af0b5dd86dabfd68e97a0ea1db2 | True | 0.265 |
| b06 | caeea0d5cc22e123d422680814afaa9944e38784 | True | 0.249 |
| b07 | 4393bd9280e807c1e4b45dda975daf8144b2914f | True | 0.248 |
| b08 | skipped: invalid boundary | not scored | 0.000 |
| b09 | 2649bff27161bb7d838ab9211482419a0693c2bd | True | 0.486 |
| b10 | 139d54d680c94f274cfaae1443cdfdd21402b160 | True | 0.252 |
| b11 | eeade881fa0e08fd6ec925e33d56435f3b8f351b | True | 0.253 |

Bisect uses uninstrumented pytest in a separate trusted clone. Most histories have one candidate commit; b09 has three. Commit correctness is not function-level accuracy, and these timings do not establish a speed advantage for CodeWitness.

Observed graph-minus-coverage Top-1 difference: **10.0 percentage points** on this small constructed suite. This is not a population accuracy estimate. Inspect b11’s optional call/default-metadata case for static-only evidence, b03 for an observed-coverage tie, b06 for non-unique interacting causes, and b07/b08 for inconclusive outcomes.

Each case directory preserves the investigation, baseline logs, real evidence subgraphs, independently executed strategy reports, Git bisect actions, and a Git bundle. Reproduce with `.venv/bin/python scripts/benchmark.py --output /tmp/codewitness-benchmark-new`. Timing and run IDs vary. See `docs/benchmark-methodology.md` for limitations.
