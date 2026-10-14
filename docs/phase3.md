# Phase 3: coverage and graph-guided suspect ranking

## Execution boundary

Execution is disabled by default. `CODEWITNESS_TRUSTED_REPOSITORIES` is an OS-path-separated
list of **exact canonical fixture repository paths**, separate from the indexing root
allowlist. Only an operator can configure it. Do not add repositories you have not reviewed.

The API reads Git blobs into a disposable directory, then launches
`worker/pytest_worker.py` in a separate Python process. Repository modules and pytest hooks
are never imported into the FastAPI process. The primary working tree is neither copied
nor changed: dirty files are ignored. Symlinks and submodules are rejected. Snapshots have
no `.git` directory and do not apply Git export filters. Limits: 5,000 files, 20 MB total,
2 MB per blob. Tracked file executable bits are preserved.

This is **not robust isolation**. Worker code runs as the service's OS user and can access
that user's filesystem and network. The environment is stripped of inherited credentials,
but that does not prevent reading host files. Only trusted fixtures are supported. A future
restricted container worker is required before accepting untrusted repositories. Compose
still runs the API as non-root and mounts registered repositories read-only, but the API
container is not a per-run execution sandbox. No Docker socket is used.

The worker sets CPU/address-space/output-file limits and the parent enforces a 1–120 second
wall deadline, killing the process group on timeout and after completion. Descendants that
intentionally escape the process group are outside the trusted-fixture guarantee. Temporary
files are cleaned on normal/error/timeout return. The API has no cancellation or recovery
for service crashes yet.

## Running the API

```bash
uv sync --frozen --group integration
CODEWITNESS_REPOSITORY_ROOTS=/absolute/fixtures \
CODEWITNESS_TRUSTED_REPOSITORIES=/absolute/fixtures/session \
  uv run uvicorn app.api.main:app --app-dir backend --host 127.0.0.1
```

Run FalkorDB separately as described in the README. The integration harness automatically
starts its own real local engine and sets the fixture allowlists in each test application.

| Endpoint | Behavior |
| --- | --- |
| `POST /api/v1/repositories/{id}/coverage` | Execute `{revision, test_id, timeout_seconds?}` and persist a run |
| `GET /api/v1/test-runs/{id}` | Retrieve logs, command, environment, coverage/context data and mappings |
| `POST /api/v1/investigations` | Accept `{repository_id, good, bad, test_id, timeout_seconds?}`; index, run both revisions, rank |
| `GET /api/v1/investigations/{id}` | Retrieve the persisted investigation |
| `GET /api/v1/investigations/{id}/suspects` | Retrieve deterministic suspects and supporting paths |
| `GET /api/v1/investigations/{id}/suspects/{suspect_id}/evidence` | Query actual graph nodes and edges for the suspect |

Requests are synchronous and serialized with the existing single-process index lock.
An investigation returns `RANKED` only when the baseline passes, the requested bad revision
has an assertion failure, and attributable coverage exists. Other combinations return
`INCONCLUSIVE`, preserving candidate changes and diagnostics. Runs have `PASSED`, `FAILED`,
`ERROR`, or `TIMEOUT` outcomes, separately from `AVAILABLE`, `UNAVAILABLE`, or `ERROR`
coverage status. A pytest collection error is not a confirmed assertion failure.

Invalid/untrusted execution requests return 400, malformed typed requests 422, missing
records 404, and unavailable graph storage 503. Retrying a POST intentionally creates a new
run; importing the same completed run ID is idempotent and rejects changed evidence.

## Coverage semantics and reproducibility

The worker uses installed, locked pytest/pytest-cov/coverage.py versions, explicit empty
pytest configuration, and `--cov-context=test` with JSON context output. Automatic third-party
plugin discovery is disabled; fixture `conftest.py` files still run. Repository pytest and
coverage configuration is intentionally not applied. No repository dependencies are installed;
missing dependencies are recorded as collection errors. Simple root and `src/` imports work.
Node IDs must identify a Python test, not a directory or arbitrary pytest options. Selecting
a parameterized test base name executes its variants; this is visible in coverage contexts.

Each TestRun records the exact worker argv, equivalent pytest argv, working directory,
revision, start time, duration, exit code, stdout/stderr, timeout, tool versions, platform,
worker SHA-256, configurations and sanitized environment. Temporary paths in recorded argv
are historical: reproduce by calling the same API request, which creates fresh directories.
Python hash randomization, OS scheduling and external state are not stabilized. Runs are not
claimed to be hermetic or deterministic tests.

`executed_lines` preserves the real full-run report, including collection/import execution.
`test_lines` includes only contexts matching the selected node ID (or its parameterized
variants) and setup/run/teardown phases. Empty collection context is **not** evidence that a
function body ran. Function mappings exclude definition/decorator lines and nested function
bodies from enclosing functions. Line-level attribution remains unable to distinguish two
code objects on the same physical source line. Raw per-line contexts remain inspectable.
Source mutation during the run invalidates revision attribution and creates no coverage edges.
Missing contexts/reports are unknown evidence, not negative evidence.

## Graph schema extensions

- Revision-specific `Test` keys include repository, revision and pytest node ID.
- A unique `TestRun` points to `Test` through `EXECUTES`, and to `Commit` through `AT_REVISION`.
- `TestRun COVERS FunctionVersion` stores actual function-body lines, always at the run revision.
- `TestRun COVERS_FILE FileVersion` stores test-context source lines, including module-level code.
- `TestRun OBSERVED Failure` exists only for recorded assertion failures. Its run holds the logs.
- `Investigation BASELINE TestRun` and `FAILING_RUN TestRun` identify requested baseline/bad runs;
  the latter relationship names the requested role, not an assertion that the run actually failed.
- `FunctionVersion SAME_SOURCE FunctionVersion` is an explicit correspondence backed by
  byte-for-byte whole-file identity plus identical qualified name and line bounds. It is
  **not** a runtime edge. If any bytes differ, historical evidence is not projected.

Node key indexes extend the existing schema. Imports preserve all old revision nodes.
Evidence payloads are persisted in FalkorDB; no second database or in-memory-only history.
Imports remain multi-query, with final payload publication after coverage edges are written.
Partial imports after storage failure can be retried, but crash recovery is not implemented.

## Ranking rules

Candidates come from repository-scoped `Commit CONTAINS Change MODIFIES` traversals over
actual commits in the requested range. New symbol versions are preferred; old-only symbols
remain candidates for deletions. Candidates retain exact file patches and both old/new ranges;
new ranges are intersected with the candidate symbol when applicable.

1. Changed lines occur in test-attributed covered function-body lines (or module lines).
2. The function body is covered, but its changed lines are not observed executing.
3. A covered function reaches the changed function through 1–3 same-revision `STATIC_CALLS`
   edges. These paths are inferred; coverage does not turn them into dynamic call traces.
4. Other changes, with warnings when coverage/correspondence is unavailable.

Within tiers: shorter graph distance, greater changed-line overlap, then commit/path/symbol/ID
for stable ties. These are evidence orderings, not arbitrary scores or probabilities. The
static query returns at most 20 paths per candidate and selects the shortest with deterministic
ties. Candidate discovery rejects ranges exceeding 5,000 rows. Graph queries have a 5-second
server timeout. The existing index range and file limits still apply.

Unchanged files can support historical changes through explicit SAME_SOURCE links. Changed
files are conservatively left at tier 4 rather than mixing revisions or assuming same-name
functions are equivalent. Deleted symbols, renames, dynamic calls and imported cross-file
calls can therefore rank poorly. Test-source changes are valid candidates and are not hidden.

A tier 1 suspect is **not proof of causation**. Passing/failing baselines run once; no flakiness
assessment or counterfactual experiments occur in this phase.

## Actual production Cypher

All source/user values are parameters. See
[`evidence_queries.py`](../backend/app/graph/evidence_queries.py) for the executed definitions.

Covered functions:

```cypher
MATCH (r:TestRun {key:$run})-[e:COVERS]->(f:FunctionVersion)
WHERE f.revision = r.revision
RETURN f.key, f.path, f.qualified_name, e.lines
ORDER BY f.path, f.qualified_name
```

Changes modifying covered functions:

```cypher
MATCH (:Repository {key:$repository})-[:HAS_COMMIT]->(commit:Commit)-[:CONTAINS]->(change:Change)
MATCH (change)-[:MODIFIES {side:'new'}]->(f:FunctionVersion)<-[:COVERS]-(r:TestRun {key:$run})
WHERE f.revision=r.revision AND commit.sha IN $commits
RETURN change.key,f.key,r.key
```

Bounded static paths:

```cypher
MATCH (r:TestRun {key:$run})-[:COVERS]->(start:FunctionVersion)
MATCH p=(start)-[:STATIC_CALLS*1..3]->(target:FunctionVersion {key:$function})
WHERE ALL(n IN nodes(p) WHERE n.revision = r.revision)
RETURN [n IN nodes(p) | n.key] AS keys, length(p) AS distance
ORDER BY distance, keys
LIMIT 20
```

Complete supporting subgraph for the candidate's bounded evidence IDs:

```cypher
MATCH (n) WHERE n.key IN $ids
RETURN n.key,labels(n),n.revision,n.path,n.qualified_name ORDER BY n.key
```

```cypher
MATCH (a)-[r]->(b) WHERE a.key IN $ids AND b.key IN $ids
RETURN a.key,b.key,type(r) ORDER BY a.key,b.key,type(r)
```

The API returns the actual directed edges, including EXECUTES, OBSERVED, CONTAINS,
MODIFIES, COVERS and any STATIC_CALLS/SAME_SOURCE links present. Integration tests compare
every returned explanatory path to those real graph relationships.

## Reproduce the validation and exported example

```bash
uv sync --frozen --group integration
uv run --group integration python scripts/test_integration.py --example-output docs/phase3-example.json
uv run ruff check backend worker scripts
uv run ruff format --check backend worker scripts
```

The optional export is written by the evaluation test harness, never by production ranking.
[`phase3-example.json`](phase3-example.json) contains real commands, logs, graph IDs, coverage,
baseline results, and suspects from the unrelated-change fixture. IDs and temporary paths
naturally differ when rerun. Fixture source generation and test expectations are confined to
`backend/tests/phase3_fixtures.py`; production never reads those expectations.

The test fixture's `valid` function changes its executed return to `False`, while `unused`
changes an uncalled return. The real run ranks `valid` tier 1 and `unused` tier 4. The separate
static fixture deliberately fails at both revisions: its tier 3 evidence is returned with an
INCONCLUSIVE investigation rather than pretending to establish a regression boundary.

## Remaining work

No frontend, counterfactual verification, flakes/repeats, binary search, SSE/background jobs,
job cancellation, robust container isolation, dependency provisioning, production authentication,
or benchmark accuracy study is implemented. Docker Compose has not been run in this environment.
These limits do not prevent the trusted fixture pipeline from collecting actual coverage and
producing inspectable graph-guided suspect rankings.
