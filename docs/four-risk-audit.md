# Four-risk audit — Phase 6

This is an evidence audit of a trusted-fixture prototype, not a security certification or external accuracy study. The [benchmark methodology](benchmark-methodology.md) defines denominators, blindness, and limitations; [raw results](benchmark-results/summary.md) preserve failures as well as successes.

## 1. Runtime traceability — demonstrated within the supported boundary

**Evidence:** `test_independent_evidence_tiers` checks actual coverage lines, a covered function without changed-line hits, the real inferred edge in b11, and a candidate without positive evidence. It verifies every explanatory path against actual FalkorDB edges and asserts no COVERS edge crosses run revisions. The existing Phase 3 suite tests source mutation, missing contexts/reports, missing dependencies, timeouts, historical correspondence, and coverage import. Benchmark baseline and experiment JSON retain commands, pytest output, coverage contexts, environment versions, exact revisions, and graph IDs.

**Inference boundary:** STATIC_CALLS and SAME_SOURCE are explicitly inferred. UI filters and dashed styling use real relationship types; graph paths and report explanations retain their kinds. b11's target body was not observed; its optional call is a real static source relationship. Successful intervention evidence is separate from the ranking tier.

**Limits:** Test-context line coverage is not an ordered dynamic call trace. Same-line code objects and import-time effects have attribution limits. Tests run as the host user with no robust filesystem/network sandbox. Finite repetitions cannot eliminate flakiness. Verdict: runtime evidence is genuine, but not complete tracing or safe arbitrary-code execution.

## 2. Hardcoded demo — runtime label separation demonstrated; external validity open

**Evidence:** The 11-case engine subprocess receives only paths, revisions, test IDs and neutral case IDs. Labels remain in the parent’s memory until it exits. Production `backend/app` and `worker` were searched for benchmark imports, case IDs and fixture-specific selectors; none were found. The production ranking file was not changed to improve results. All 45 strategy experiment reports are newly executed; no replay substitutes for an API failure. Git bundles preserve the generated histories.

The Chromium workflow starts a fresh disposable stack, creates a real investigation, asserts displayed order matches the backend order, starts verification, reloads while RUNNING, and checks actual repeated outcomes and exported report data. The demo fixture is deliberately recognizable; the separately authored benchmark extends beyond it.

**Limits:** Benchmark designers know the algorithm. Runtime input blindness does not make this externally selected, preregistered, or statistically representative. Eleven small synthetic cases cannot establish broad unseen-project success. Verdict: no culprit shortcut found and real execution demonstrated; an independent real-repository evaluation remains open.

## 3. Competition and differentiation — narrow contribution supported

**Evidence:** Real Git bisect found a causal commit for all ten eligible cases, including the three-commit history b09. CodeWitness adds within-commit suspect ordering and interventions: b05 separates the covered `price` change from unrelated `archive`; b03 demonstrates where coverage ties do not localize immediately. Graph versus coverage-only gains exactly one Top-1 case, b11, and avoids one attempted experiment under the fixed policy.

Git blame supplies provenance; Git bisect supplies commit-level search; conventional coverage already supplies runtime execution data. CodeWitness combines these kinds of evidence in revision-aware graph records and tests conservative candidate removals/reapplications. It does not implement agent authorship/session attribution and does not claim invention of coverage or bisection. See the [comparison and official references](benchmark-methodology.md#git-bisect-comparison).

**Limits:** No universal speed advantage, unique-cause guarantee, graph-database performance advantage, or broad competitive superiority is established. Most observed cases gain no accuracy from static paths; b11 is deliberately constructed for the static-only boundary. Verdict: useful combination demonstrated on these fixtures; broad differentiation claims remain unproven.

## 4. Opaque ranking — deterministic and inspectable

**Evidence:** Four independently parametrized real-graph tests validate tiers 1–4. Suspects retain tier, exact line ranges, evidence IDs, graph paths, distance, warnings and a deterministic explanation. The ablation's ordering code is short and label-free. The browser test compares displayed suspects in order with the fetched investigation response, then switches candidates and verifies path highlighting. JSON/Markdown export retains the underlying evidence rather than a confidence percentage.

**Limits:** Lexicographic ties are deterministic, not calibrated probabilities. b03 places the causal function second despite both functions being covered. Incomplete graph projections now display a warning, and empty graphs display an explicit empty state; neither is filled with invented edges. Persisted ranking paths can outlive damaged graph relationships, so their agreement must be inspected rather than assumed. Verdict: ranking is auditable; it is still a heuristic ordering, not proof.
