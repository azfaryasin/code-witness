# Phase 3 validation — 2026-10-15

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
