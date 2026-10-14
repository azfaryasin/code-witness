# CodeWitness

> Don't just watch what your coding agent did. Prove which change broke your application.

CodeWitness is an open-source regression investigation platform in development. This
checkpoint includes **Phase 5**, an interactive Next.js investigation dashboard, plus: actual Git history, revision-specific AST/diff analysis,
real pytest coverage in explicitly trusted fixture snapshots, and graph-based suspect
ranking plus repeated counterfactual verification behind typed FastAPI APIs. Ranking alone
is not proof; experimental VERIFIED findings apply only within the tested conditions.

See [Phase 4 verification APIs, security boundary and actual Cypher](docs/phase4.md),
[real counterfactual example](docs/phase4-example.json),
[Phase 3 coverage and ranking](docs/phase3.md),
[recorded fixture results](docs/phase3-example.json), and [validation](docs/validation.md).

## Run the interactive dashboard demo

```bash
./scripts/demo.sh
```

This starts real FalkorDB, FastAPI, a trusted regression fixture, and the dashboard.
Select **Start investigation**, inspect the ranked suspects, then **Verify candidate**.
See [Phase 5 setup, API mapping, and limitations](docs/phase5.md) for prerequisites,
separate frontend/backend startup, browser tests, and screenshots.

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
The mounted repositories are read-only. Execution is disabled unless exact reviewed fixture
paths are listed in `CODEWITNESS_TRUSTED_REPOSITORIES`. See the Phase 3 security boundary.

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

The default suite skips explicitly marked real graph integration tests. To run **all tests against an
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
Good/bad on the index endpoint are range labels: **indexing does not establish pass/fail**.
The investigation endpoint runs actual tests and records the separate outcomes.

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
- `backend/app/coverage/service.py` and `worker/pytest_worker.py`: trusted snapshots,
  actual context-aware pytest coverage, logs and same-revision function mapping.
- `backend/app/ranking/service.py`: graph candidate retrieval and four deterministic evidence tiers.
- `backend/app/api/main.py`: typed health, registration, indexing, coverage, investigation,
  suspect retrieval and actual evidence graph endpoints.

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

These examples inspect source evidence. The [Phase 3 query catalog](docs/phase3.md#actual-production-cypher)
shows the actual coverage and ranking queries. Cross-revision SAME_SOURCE links require
byte-identical files. Test, TestRun and Failure nodes contain real observations; Experiment
remains unused until verification is implemented. Graph API references:
[FalkorDB Python driver](https://github.com/FalkorDB/falkordb-py),
[FalkorDBLite](https://github.com/FalkorDB/falkordblite).

## Security boundary and limitations

This is a local service for **trusted, operator-configured repositories**. Keep API and graph
ports on loopback; there is no authentication. Path allowlisting is not a hostile-input
sandbox. The API only runs fixed Git argv commands, with hooks, fsmonitor, external diffs,
text conversion, replacement objects, lazy fetching and network protocols disabled.
The API process never imports repository modules or runs pytest in-process. An explicitly
allowlisted trusted fixture may execute in a separate worker process with a sanitized
environment and time/resource limits. That worker can still access the service user's host
filesystem and network: it is **not an untrusted-code sandbox**. Compose limits the API's
resources, drops capabilities, runs as non-root and mounts repositories read-only. No Docker
socket is mounted. A restricted per-run container worker remains necessary for untrusted code.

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

## Experimental verification

After a Phase 3 investigation, start background verification of its top-ranked suspect:

```text
POST /api/v1/investigations/{id}/verify
{"repeats": 2, "reapply": true}

GET /api/v1/experiments/{returned-id}
GET /api/v1/experiments/{returned-id}/report
```

The report separates original ranking evidence from repeated baselines, candidate removal
and reapplication. Verification uses disposable clones, explicit function/commit scope,
immutable finalized FalkorDB history and the existing separate pytest worker. One job runs
and one can queue; cancellation and restart error recovery are supported. Execution remains
restricted to trusted fixtures. See [Phase 4](docs/phase4.md) for all endpoints and limitations.

## Remaining phases

Phase 4's trusted-fixture verification is implemented and tested against real FalkorDB.
Robust untrusted-code containers, richer source isolation and cross-file analysis remain
future work. No frontend was added in this phase.

1. Phase 5: Next.js/React Flow workspace and streamed progress.
2. Phase 6: full benchmark suite, baseline comparisons, metrics and demo polish.

No AI key is needed. VERIFIED denotes experimental evidence within the tested conditions,
not universal causation. See [Phase 4 limitations](docs/phase4.md#remaining-limitations).
