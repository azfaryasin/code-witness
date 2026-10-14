# CodeWitness

> Don't just watch what your coding agent did. Prove which change broke your application.

CodeWitness is an open-source regression investigation platform in development. This
checkpoint implements **Phase 1 and the foundation of Phase 2**: actual Git history,
revision-specific Python AST analysis, diff mapping, and FalkorDB persistence behind a typed
FastAPI API. It does **not yet identify or verify regression causes**.

## Start the foundation

Prerequisites: Docker Engine with Compose, and a readable local Python Git repository.

```bash
cp .env.example .env
# Set CODEWITNESS_HOST_REPOSITORIES in .env to a directory containing repositories.
docker compose up --build -d
curl --fail http://localhost:8000/api/v1/health
```

Open http://localhost:8000/docs for the interactive API. Container paths are used in requests:
if `/home/me/projects` is mounted at `/repositories`, register `/repositories/my-project`.
The mounted repositories are read-only. No Python code in them is executed.

The Compose graph image currently uses the official `latest` tag. Pin its digest for a stable
deployment; the local integration harness is separately locked to FalkorDBLite 0.10.0.
Compose itself has not been executed in the development environment (Docker is unavailable).

## Local development and tests

Python 3.12+ and Git are required. Install `uv`, then:

```bash
uv sync --frozen
uv run pytest -q
uv run ruff check backend scripts
uv run ruff format --check backend scripts
```

The default suite skips the explicitly marked real graph test. To run **all tests against an
actual disposable FalkorDB engine**, with no Docker and no graph mocks:

```bash
uv sync --frozen --group integration
uv run --group integration python scripts/test_integration.py
```

This optional harness launches the packaged FalkorDBLite Redis/FalkorDB binaries on a local
loopback port, runs the tests, and terminates the server in `finally`. Local sockets and
process execution must be permitted. It does not execute analyzed repository code.

Alternatively, against an existing FalkorDB server:

```bash
CODEWITNESS_INTEGRATION=1 FALKORDB_HOST=localhost FALKORDB_PORT=6379 uv run pytest -q
```

To run the API locally with that graph:

```bash
CODEWITNESS_REPOSITORY_ROOTS=/absolute/path/to/projects \
  uv run uvicorn app.api.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

Use a single API worker in this foundation; its index lock serializes imports. Python
packages are pinned in `uv.lock`. Tests create real temporary Git histories using Git CLI.

## API walkthrough

```bash
curl --fail -X POST http://localhost:8000/api/v1/repositories \
  -H 'Content-Type: application/json' -d '{"path":"/repositories/my-project"}'
```

Use the returned `id`, plus actual hexadecimal commit SHAs from your repository:

```text
POST /api/v1/repositories/{id}/index
{"good": "<last-good-SHA>", "bad": "<bad-SHA>"}

GET /api/v1/repositories/{id}/commits
GET /api/v1/health
GET /api/v1/health/live
```

Indexing is synchronous. Its result reports source-version counts, change count, exact
resolved revisions, and analysis warnings. A symbol appearing in two revisions counts twice.
Commit listing returns indexed commits ordered by SHA, not a chronological timeline.
Good/bad are range labels here: **test pass/fail has not been established**.

Errors: 400 for invalid roots/revisions, unsupported histories or analysis limits; 404 for
unregistered repositories; 422 for invalid request shapes; 503 for unavailable graph storage.
Liveness does not require a database; readiness executes real Cypher.

## Architecture and evidence

- `backend/app/services/repository.py`: allowlisted canonical paths, SHA resolution, parent
  relationships, literal-path Git diffs, exact blob reads. Never checks out or edits source.
- `backend/app/analyzers/python.py`: functions, async functions, methods, classes, imports,
  conservative same-module direct calls, unresolved-call records, syntax diagnostics.
- `backend/app/services/indexer.py`: bounded ancestor range, both sides of each change,
  old/new hunk-to-symbol mapping, revision-specific graph imports.
- `backend/app/graph/store.py`: parameterized Cypher, key indexes, idempotent node/edge merges.
- `backend/app/api/main.py`: Pydantic contracts, health, registration and index endpoints.

See [foundation contracts](docs/architecture.md) for interfaces and limits.

Node keys hash repository ID, exact revision, path and symbol identity. Class definitions
use `ClassVersion`; functions and methods use `FunctionVersion`. Changes retain the patch,
old/new revisions and old/new line ranges. `MODIFIES.side` identifies the relevant side.
`PARENT_OF` points **parent → child**. `STATIC_CALLS` represents static inference only.
No runtime coverage is inferred from these edges.

Example Cypher against the `codewitness` graph:

```cypher
MATCH (r:Repository)-[:HAS_COMMIT]->(c:Commit)-[:CONTAINS]->(d:Change)
MATCH (d)-[m:MODIFIES]->(f:FunctionVersion)
RETURN c.sha, d.path, m.side, f.revision, f.qualified_name, d.patch
LIMIT 50
```

```cypher
MATCH p=(f:FunctionVersion)-[:STATIC_CALLS*1..3]->(g:FunctionVersion)
WHERE f.revision = $revision
RETURN p LIMIT 50
```

These are source-evidence queries, not suspect rankings. No stable-symbol links across
revisions are asserted yet. Test/coverage/experiment labels have reserved indexes but no
synthetic evidence nodes. Graph API references:
[FalkorDB Python driver](https://github.com/FalkorDB/falkordb-py),
[FalkorDBLite](https://github.com/FalkorDB/falkordblite).

## Security boundary and limitations

This is a local service for **trusted, operator-configured repositories**. Keep API and graph
ports on loopback; there is no authentication. Path allowlisting is not a hostile-input
sandbox. The API only runs fixed Git argv commands, with hooks, fsmonitor, external diffs,
text conversion, replacement objects, lazy fetching and network protocols disabled.
It never imports repository modules or runs tests. Compose limits the API's resources, drops
capabilities, runs it as non-root, and mounts repositories read-only. No Docker socket is
mounted. A restricted test-execution worker is still required before analyzing untrusted code.

Current analysis limits: 50 commits per request, 2,000 Python files per revision, 2 MB per
source blob, 30-second Git commands, 20 MB checked Git output. Output size is checked after
capture, not a streaming memory cap. Indexing has no overall cancellation/timeout yet.

Renames are deletion/addition; merge changes are compared to the first parent and flagged.
Dynamic, imported and most nested calls are unresolved. Static edges are not a full Python
binding analysis. Parse errors preserve file-level changes and produce warnings. Deleted
lines attach to old symbols. A module-level change may have no symbol edge. Graph imports
are not a multi-query transaction: interrupted imports can leave partial evidence; only
successful ranges receive a completion marker. Retries are idempotent. Multi-process writers
and malicious concurrent filesystem mutation are outside this checkpoint's guarantees.

## Remaining phases

1. Finish Phase 2: stronger call resolution, rename identity, bounded index jobs and richer
   source inspection endpoints.
2. Phase 3: isolated pytest worker, actual coverage, graph-based candidate retrieval/ranking.
3. Phase 4: baseline confirmation, repeated counterfactual experiments, explicit attribution.
4. Phase 5: Next.js/React Flow workspace and streamed investigation progress.
5. Phase 6: six benchmark scenarios, baselines, evaluation metrics and reproducible demo.

Investigation/verification/report endpoints and the frontend are intentionally not exposed
until implemented. No AI key is needed. No benchmark accuracy or verified causes are claimed.
