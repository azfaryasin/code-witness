# Phase 6 validation — 2026-10-15

Executed against real local services in this workspace. Earlier phase records below remain historical; their “remaining work” statements do not describe current Phase 6 scope.

| Command | Actual result |
| --- | --- |
| `.venv/bin/python scripts/benchmark.py --output docs/benchmark-results` | 11 new blind-input investigations; 45 independently executed experiments across three strategies; completed |
| `.venv/bin/python scripts/validate_benchmark.py docs/benchmark-results` | 11 investigations, 45 distinct experiments, 304 recorded experimental pytest runs checked against reports and graph paths |
| `.venv/bin/python scripts/test_integration.py` | **56 passed, 0 failed, 0 skipped**, 75.47 seconds; real FalkorDB |
| `npm --prefix frontend test` | **12 passed, 0 failed**, four files |
| `npm --prefix frontend run typecheck` | Passed, strict TypeScript |
| `npm --prefix frontend run build` | Passed, production Next.js 16.4.1 webpack build |
| `npm --prefix frontend run format:check` | Passed, all matched frontend source/config files |
| `.venv/bin/ruff check backend worker scripts benchmarks` | Passed |
| `.venv/bin/ruff format --check backend worker scripts benchmarks` | Passed, 40 files |
| `.venv/bin/python -m compileall -q backend/app worker benchmarks scripts` | Passed |
| `uv sync --frozen --offline --group integration` | Passed, 32 packages checked |
| `PLAYWRIGHT_BROWSERS_PATH=/tmp/codewitness-browsers npm --prefix frontend run test:e2e` | **1 Chromium test passed**, 17.0 seconds; real fresh-start FalkorDB/API/production frontend stack |
| `bash -n scripts/demo.sh` and `git diff --check` | Passed |

The browser test creates a genuine investigation, compares UI order to the backend response,
switches suspects, filters observed edges, refreshes while verification is RUNNING, verifies
actual two-repeat PASS → FAIL → PASS → FAIL results, inspects logs and the experimental graph,
exports JSON, cancels another real experiment, and checks 390px layout overflow. Updated
screenshots are in [screenshots/](screenshots/). The test harness shuts down its services.

The 56 backend cases include independent real-graph checks for each tier, actual graph shutdown,
a hard-killed/restarted Uvicorn investigation, empty/incomplete graph projections, and an
explicitly injected cleanup failure during a real verification. The cleanup injection is not
claimed as a real OS permission failure. Existing timeout, cancellation, immutable-report,
unsafe-isolation, flaky-baseline and restart recovery tests remain included.

The original 22 benchmark baseline runs are stored separately from the 304 experimental runs.
Recency / coverage / graph achieved Top-1 **50% / 80% / 90%**, Top-3 **100% / 100% / 100%**,
and MRR **0.733 / 0.900 / 0.950** over ten eligible cases. Their experiment counts were
**18 / 14 / 13**. One invalid regression boundary remains in outcome metrics. All eligible
cases have at most three candidates; Top-3 is therefore weak evidence. The graph gain is one
constructed static-only case. [Full denominators, timings and limitations](benchmark-methodology.md)
and [generated results](benchmark-results/summary.md) are part of the evidence.

Production ranking and generator/ablation fingerprints still match the recorded metadata;
no rules or labels were changed after observing benchmark results. Git bisect found a causal
commit in all ten valid histories; this is commit-level, not function-level accuracy.

Unsuppressed warnings: upstream FastAPI/httpx deprecation, Vite's future native-config-loader
warning, Playwright's unsupported-distribution fallback, Python's relative-venv-prefix warning,
and Node's conflicting color-environment warning. They did not fail the recorded checks.
No frontend ESLint setup exists; the executed frontend checks are TypeScript, Prettier, tests,
and production compilation. Ruff covers Python. Docker was unavailable, so Compose was **not**
tested. The verified path is FalkorDBLite/Uvicorn/Next.js on local loopback.

Important remaining limits: trusted-fixture-only execution without a robust host sandbox,
nontransactional graph imports, synchronous investigations without restart resumption,
hard-crash worker/snapshot leftovers, single-process verification ownership, conservative
patch isolation and static call resolution, disposable demo storage, and no independent
real-project accuracy study. This project is **not production-ready**. See the
[four-risk audit](four-risk-audit.md) and [reliability audit](reliability.md).

---

# Phase 4 validation — 2026-10-15

Final executed results, Python 3.14.7 with real FalkorDBLite 0.10.0:

| Check | Result |
| --- | --- |
| `.venv/bin/python scripts/test_integration.py --phase4-output docs/phase4-example.json` | **48 passed, 0 failed, 0 skipped**, 52.54 seconds |
| `.venv/bin/ruff check backend worker scripts` | Passed |
| `.venv/bin/ruff format --check backend worker scripts` | 26 files formatted |
| `.venv/bin/python -m compileall -q backend/app worker` | Passed |
| `uv sync --frozen --offline --group integration` | 32 packages checked |

No type checker is configured. One unsuppressed upstream Starlette/httpx deprecation warning
remains. All 36 previous tests pass; the 12 additional cases exercise isolated verification,
unrelated-change rejection, shared commits, omitted reapplication, invalid inputs, real Git
conflicts, unsupported isolation, inconsistent/flaky baselines, background APIs, queue bounds,
cancellation, cleanup, immutable history, explicit commit scope and restart ERROR recovery.

Actual experiment: `1153a0d609a243e89a710391ce76bd04`, final status **VERIFIED**.

| Stage | Actual revision | Repeated outcomes / exit codes |
| --- | --- | --- |
| Good baseline | `66908eb0ad7482d86a89586d83c4bb2707309bde` | PASS 0, PASS 0 |
| Bad baseline | `789579b8e6d7fad9fb9080e3605e24404f1376b2` | FAIL 1, FAIL 1 |
| Isolated removal | `d9812723583046cabf1910adcda73d949c4b1732` | PASS 0, PASS 0 |
| Reapplication | `b4e4f2e00d4583ace21965b3350601afc01689bc` | FAIL 1, FAIL 1 |

The isolated patch changes only `auth.py::valid`; the unrelated function remains changed.
The reapplied tree exactly matches the bad tree. Commands, logs, environment, signatures,
patch/hash and graph evidence are preserved in [phase4-example.json](phase4-example.json).
[Phase 4 documentation](phase4.md) shows actual Cypher and reproduction instructions.

Changed implementation areas: verification models/service/patch isolation/job scheduler;
FastAPI verification endpoints; coverage cancellation and failure signatures; FalkorDB
experiment persistence and graph role evidence; integration harness and verification tests.
README, architecture, validation and Phase 4 documentation/export complete the handoff.

Unresolved: trusted-fixture-only execution (no robust host filesystem/network sandbox),
conservative patch support, single-process jobs, possible crash leftovers, no frontend,
no benchmark accuracy study, no Docker Compose or Python 3.12 validation. Finite repetitions
and matching recorded environments do not establish universal or unique causation.

---

## Earlier Phase 3 validation — 2026-10-15

Executed in this workspace on Python 3.14.7, using the locked dependencies:

| Command | Actual result |
| --- | --- |
| `.venv/bin/python scripts/test_integration.py --example-output docs/phase3-example.json` | **36 passed, 0 failed, 0 skipped**, 17.00 seconds, real FalkorDBLite 0.10.0 |
| `.venv/bin/ruff check backend worker scripts` | All checks passed |
| `.venv/bin/ruff format --check backend worker scripts` | 21 files formatted |
| `.venv/bin/python -m compileall -q backend/app worker` | Passed |
| `uv sync --frozen --offline --group integration` | 32 packages checked; lockfile accepted |

No type checker is configured in this repository; no type-check pass is claimed. One upstream
Starlette TestClient/httpx deprecation warning remains; it was not suppressed. The test harness
starts a real FalkorDB server, uses real Git repositories and executes actual pytest tests.
No graph responses or coverage results are mocked. Tests ran with approved process/socket
permissions because local sockets are blocked inside the default sandbox.

Coverage includes all 16 original tests plus trusted-only execution, direct/indirect/unrelated
regression fixtures, all four tiers, actual evidence-path retrieval, repeat run import,
invalid selectors, timeouts, missing dependencies, deleted reports, source mutation,
historical source identity/mismatch, standalone API behavior, and module-level changes
alongside function changes. The static-only fixture intentionally has a failing baseline;
it returns INCONCLUSIVE instead of claiming a regression boundary.

Actual exported investigation: `66c74d7db15243e1b7ade1579483e3b8`.
Baseline `9eec86f8ceefcc2a4eefd1ffd9a776202cde670e`: **PASSED**.
Bad revision `abd644c4a38afed1445d810c3fec2459064d1163`: **FAILED**.

| Function | Tier | Actual evidence |
| --- | --- | --- |
| `auth.py::valid` | 1 | Changed line 4 executed in `test_auth.py::test_session` contexts |
| `auth.py::unused` | 4 | No positive coverage or bounded static dependency evidence |

Full recorded commands, stdout/stderr, versions, coverage contexts, suspect IDs and actual
graph edges: [phase3-example.json](phase3-example.json). The fixture repositories and temporary
checkout paths are removed after the run; the export preserves their evidence. Reproduce with
the command above. Actual production Cypher is shown in [phase3.md](phase3.md#actual-production-cypher).

Incomplete: robust untrusted-code container isolation, counterfactual verification, repeated
runs/flakiness detection, frontend, async jobs/SSE/cancellation, dependency provisioning,
benchmark accuracy study, and Docker Compose validation. The worker is restricted to explicit
trusted fixture paths and is not a host filesystem/network sandbox. Docker remains unavailable.
Python 3.12 has not been exercised here. No verified regression cause is claimed.

---

## Earlier foundation validation — 2026-10-15

Executed in this workspace on Python 3.14.7:

| Command | Result |
| --- | --- |
| `.venv/bin/python scripts/test_integration.py` | 16 passed in 1.08s; real disposable FalkorDBLite 0.10.0 engine |
| `.venv/bin/ruff check backend scripts` | All checks passed |
| `.venv/bin/ruff format --check backend scripts` | 14 files formatted |

One upstream Starlette warning reports deprecation of its httpx TestClient backend.
It does not fail these tests. No warnings were suppressed.

The suite verifies actual temporary Git histories, immutable SHA lookup, old/new diff
ranges, deletion/addition and literal-path handling, working-tree preservation, invalid
revision rejection, symlink escape rejection, ancestor ordering, AST syntax diagnostics,
qualified symbols, decorators, conservative call resolution, typed API validation, real
repository registration and graph indexing, source-revision separation, actual static
Cypher relationships, and repeated imports without duplicate nodes.

Initial failures were repaired before this result: eager database connection during app
construction and repeat creation of existing graph indexes. The sandbox blocks local
sockets, so FastAPI/graph tests ran with approved external execution permissions.

Not validated: Docker image build, Compose startup, Python 3.12 runtime. Docker is not
installed here. No coverage collector, repository test runner, investigation pipeline,
verification experiments, frontend, or benchmark evaluation is implemented or claimed.

No checkpoint commit was created: this workspace's `.git` is an empty, read-only directory,
not a functioning Git repository.

## Phase 5 dashboard validation

- All **49 backend tests passed** against a disposable real FalkorDB engine, including the new repository/history/test-catalog discovery test and evidence source-bound checks. Existing Phase 1–4 behavior remains covered. One pre-existing FastAPI/httpx deprecation warning was emitted.
- Strict frontend TypeScript check passed; the Next.js production build passed.
- **11 frontend unit/component checks passed**: API errors and payloads, diff coordinates and execution highlighting, graph filters and actual-path matching, report rendering/export content, resource polling and stale-response isolation, and cancellation without fabricating completion.
- The real Chromium smoke workflow passed against the production frontend, real FastAPI/FalkorDB, and a newly created trusted fixture. It checked investigation creation, two-suspect selection, observed filtering/path highlighting, eight recorded verification runs (**PASS/PASS → FAIL/FAIL → PASS/PASS → FAIL/FAIL**), actual log/command inspection, refresh recovery, JSON export, cancellation of a second live experiment, the experimental graph, and a 390px viewport without horizontal page overflow.
- The frontend dependency install/audit reported **zero vulnerabilities** after upgrading Vitest to the patched release.
- The build required execution outside the development sandbox because Node child-process output was empty under that sandbox. The regression/browser suites likewise require local sockets and subprocess execution. These are environment requirements, not stubbed test results.

See [Phase 5 setup and complete response mapping](phase5.md), and screenshots of the real
[workspace](screenshots/workspace.png), [evidence](screenshots/evidence.png),
[verification](screenshots/verification.png), and [report](screenshots/report.png).
