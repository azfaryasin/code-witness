# Foundation validation — 2026-10-15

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
