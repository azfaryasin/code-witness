# Phase 4 — Experimental regression verification

CodeWitness can now test whether removing an isolated candidate restores a selected test,
and whether reintroducing it restores the same failure. Every status derives from real Git
operations and pytest runs. Ranking tiers are preserved and remain distinct from experiments.

## Execution and attribution boundary

Only repositories explicitly listed in `CODEWITNESS_TRUSTED_REPOSITORIES` can execute.
This remains a trusted-fixture demonstration, **not an untrusted-code sandbox**. The separate
pytest worker runs as the API user's OS account, with sanitized environment and resource
limits; host filesystem/network isolation is not implemented. No Docker socket or secrets
are mounted into experimental workspaces. Do not authorize arbitrary repositories.

Verification creates a temporary local Git clone with independent object files (`--no-hardlinks`)
and detached checkout. It never checks out, patches or commits in the developer's tree.
Tests execute from the existing worker's fresh committed-blob snapshots, never in FastAPI.
Each repetition gets a new snapshot. Temporary clones and snapshots are cleaned on success,
cancellation, conflicts and caught errors. A host/process crash can leave temporary filesystem
artifacts; restart recovery records ERROR rather than pretending the experiment completed.

Synthetic removal/reapplication commits and their coverage are stored in a separate repository
namespace associated with the temporary clone. They never replace original revision evidence.
The clone is deleted; the report retains patch bytes/hash, source tree hashes, historical
commit IDs, exact commands, logs, original ranking evidence and run links.

## Supported isolation

The request's `scope` defaults to `suspect`:

- Select an existing, unambiguous modified Python function from the ranked suspect.
- Resolve actual parent/new Git blobs and the actual diff, not a user-supplied patch.
- Select only complete zero-context hunks entirely contained in that function on both sides.
- Require the candidate file's bad-revision bytes to equal its bytes at the candidate commit.
  Later edits to that file make context-free relocation unsafe and return INCONCLUSIVE.
- Apply the inverse with `git apply --check --reverse --unidiff-zero --index`, then apply it.
- Compare resulting bytes to independently reconstructed expected bytes and parse the result.
- Commit the isolated removal. Unrelated functions/files remain at the bad revision.
- Reapply the forward patch, commit, and verify that the tree hash exactly equals the bad tree.

This deliberately rejects ambiguous, added/deleted, module-level, non-UTF-8, unusual-path,
no-final-newline and crossing-boundary hunks. Selected-test and `conftest.py` candidates are
excluded, and the selected test file must be identical across baseline revisions. Broader
semantic independence is not guaranteed: interacting changes are a stated limitation.

An explicit `scope: "commit"` instead tests a whole non-merge commit with
`git revert --no-commit`. It checks for test-oracle modifications and records every changed
file in the patch. Reapplication reverts the generated removal commit. A successful whole-commit
experiment **does not verify an individual function**, even when initiated from that suspect.
The report states the scope and this limitation. Merge/root commits are not supported.

Git's zero-context apply option omits ordinary context safeguards; the strict byte-identity,
function-boundary and post-application checks above compensate within the supported fixture
scope. See the [official Git apply documentation](https://git-scm.com/docs/git-apply).

## Deterministic decision rules

`repeats` is 2–5 (default 2). Both baselines repeat before any intervention. Runs must have
consistent outcomes; failures must also share a signature derived from the actual JUnit
case identity, failure type and message. Temporary checkout prefixes are normalized in the
signature. Full stdout/stderr remain available. A new, different failure is never treated as
reproduction of the original regression.

Recorded Python/platform, pytest/pytest-cov/coverage versions, worker hash, configs and limits
must match across stages. Different temporary paths are expected. This checks the recorded
environment, not a hermetic guarantee about external services or filesystem state.

| Status | Evidence required |
| --- | --- |
| VERIFIED | Repeated good PASS, bad same FAIL, removal PASS, reapplication same FAIL; isolated intervention, matching recorded environments and restored bad tree |
| SUPPORTED | Repeated baselines and removal PASS; caller explicitly omitted reapplication |
| REJECTED | Clean removal leaves the same failure repeatedly present; interactions can still limit exclusion |
| INCONCLUSIVE | Unstable/wrong baselines, dependencies/collection issues, unsafe isolation, conflicts, source mutation, different failure, timeout or cancellation |
| ERROR | Unexpected infrastructure/execution failure, or unfinished job discovered after restart |

The implementation conservatively returns INCONCLUSIVE for failed reapplication attempts,
even when the removal stage passed; SUPPORTED is currently used for explicitly omitted
reapplication. VERIFIED means strong experimental evidence under the tested conditions,
not universal causation or proof of a unique culprit. Finite repetitions cannot exclude all
flakiness. No LLM participates in selection, status assignment or explanation.

## Background API

Run one API process per graph. The bounded in-process executor permits **one running job and
one queued job**. Jobs are persisted before submission; request handlers do not execute the
verification tests. Capacity exhaustion returns 429. There is no distributed queue.

`Experiment.state` is `PENDING`, `RUNNING` or `FINISHED`; `status` is null until finalized.
Startup marks unfinished persisted jobs ERROR and retains partial evidence. If graph storage
is unavailable at startup, recovery is retried before the first job submission. This is
recovery by explicit failure, not resumption. Multiple API processes sharing a graph are not
supported. Storage outage during finalization can leave a recoverable unfinished record.

| Endpoint | Behavior |
| --- | --- |
| `POST /api/v1/experiments` | Validate explicit inputs, persist and return 202 |
| `POST /api/v1/investigations/{id}/verify` | Select the first ranked suspect by default, or supplied `suspect_id`; return 202 |
| `GET /api/v1/experiments/{id}` | Status, candidate, exact patch/hash, baseline run IDs, synthetic revisions/trees and Git actions |
| `POST /api/v1/experiments/{id}/cancel` | Signal cancellation; return 202 with current state; poll until FINISHED |
| `GET /api/v1/experiments/{id}/logs` | Actual typed TestRun records including stdout/stderr |
| `GET /api/v1/experiments/{id}/graph` | Real graph nodes/edges, including experiment run-role properties |
| `GET /api/v1/experiments/{id}/report` | Complete structured reproducibility report, including original ranking evidence |
| `GET /api/v1/investigations/{id}/experiments` | Historical experiments attached to the investigation and suspect IDs |

Existing endpoints and ranking order remain unchanged. A file-level Change can represent
multiple suspect functions; use `suspect_id` to disambiguate. An ambiguous explicit request
is rejected rather than reverting the entire file. The convenience endpoint preserves the
ranked order and selects a single suspect. Retrying POST creates a new historical experiment.

Explicit request body:

```json
{
  "repository_id": "<registered repository ID>",
  "investigation_id": "<existing investigation ID>",
  "good": "<actual immutable good SHA>",
  "bad": "<actual immutable bad SHA>",
  "test_id": "test_auth.py::test_session",
  "candidate_change_id": "<actual ranked change ID>",
  "suspect_id": "<actual ranked suspect ID>",
  "repeats": 2,
  "timeout_seconds": 10,
  "reapply": true,
  "scope": "suspect"
}
```

Timeouts are 1–30 seconds per test; Git commands have 30-second limits. The experiment checks
an overall 660-second budget between stages/runs. An already-running Git command can delay
cancellation or budget enforcement until its command timeout; pytest cancellation is polled
at 100 ms intervals and kills its process group. Shutdown cancels outstanding jobs and waits
for cleanup. Deliberately detached child processes are outside the trusted-fixture guarantee.

## Actual Git commands

The report's `git_actions` contains the full executed argv, exit code, stdout/stderr and cwd.
All are fixed argv operations, never shell strings. Commands include security options disabling
hooks, fsmonitor, network protocols, global/system config and signing. Only the local clone
command enables `protocol.file.allow=always`, using an already validated trusted local path.

The core function-scoped sequence, with paths/SHAs substituted from real evidence, is:

```text
git -c protocol.file.allow=always clone --local --no-hardlinks --no-checkout -- REPOSITORY CLONE
git -C CLONE checkout --detach BAD_SHA
git -C CLONE rev-parse HEAD^{tree}
git -C CLONE apply --check --reverse --unidiff-zero --index PATCH_FILE
git -C CLONE apply --reverse --unidiff-zero --index PATCH_FILE
git -C CLONE commit -m "CodeWitness isolated removal"
git -C CLONE rev-parse HEAD
git -C CLONE rev-parse HEAD^{tree}
git -C CLONE apply --check --unidiff-zero --index PATCH_FILE
git -C CLONE apply --unidiff-zero --index PATCH_FILE
git -C CLONE commit -m "CodeWitness candidate reapplication"
git -C CLONE rev-parse HEAD
git -C CLONE rev-parse HEAD^{tree}
```

Each state is tested through the existing command:

```text
PYTHON -I WORKER_SCRIPT SNAPSHOT ARTIFACTS PYTEST_NODE_ID TIMEOUT
```

The worker's exact pytest arguments, versions and configs are in each run. The real example
contains eight run records, not synthetic PASS/FAIL labels.

## Actual parameterized Cypher

Implementation: `backend/app/graph/store.py` and `backend/app/verification/service.py`.

Candidate membership validation:

```cypher
MATCH (:Repository {key:$repo})-[:HAS_COMMIT]->(c:Commit)
      -[:CONTAINS]->(d:Change {key:$change})
RETURN c.sha
```

Single-job claim:

```cypher
MATCH (e:Experiment {key:$id}) WHERE e.state='PENDING'
SET e.state='RUNNING' RETURN e.key
```

Experiment and candidate/investigation linkage, guarded against rewriting finalized records:

```cypher
MATCH (c:Change {key:$change}),(i:Investigation {key:$investigation})
MERGE (e:Experiment {key:$id})
WITH e,c,i WHERE coalesce(e.finalized,false)=false
MERGE (e)-[:EVALUATES]->(c)
MERGE (i)-[:HAS_EXPERIMENT]->(e)
SET e.payload=$payload,e.finalized=$finalized,
    e.state=$state,e.status=$status,e.suspect_id=$suspect
RETURN e.key
```

Actual per-stage run edges:

```cypher
MATCH (e:Experiment {key:$id}),(r:TestRun {key:$run})
MERGE (e)-[:PRODUCED {role:$role}]->(r)
```

`role` is GOOD_BASELINE, BAD_BASELINE, REVERT or REAPPLY. The report also lists IDs by stage.
Completed records are published only after these links are stored:

```cypher
MATCH (e:Experiment {key:$id}) WHERE e.finalized=false
SET e.finalized=$finalized,e.payload=$payload,e.state=$state,e.status=$status
```

Reading finalized history with an identical payload is idempotent; a changed payload is
rejected. Every new attempt has a new UUID. Graph extraction starts from recorded experiment
run relationships, includes their tests/failures/source evidence, and retrieves actual edges:

```cypher
MATCH (e:Experiment {key:$id})-[:PRODUCED]->(r:TestRun)-[]->(n)
RETURN DISTINCT n.key LIMIT 1000
```

```cypher
MATCH (a)-[r]->(b) WHERE a.key IN $ids AND b.key IN $ids
RETURN a.key,b.key,type(r),r.role ORDER BY a.key,b.key,type(r)
```

## Reproduce the real demo

```bash
uv sync --frozen --group integration
uv run --group integration python scripts/test_integration.py --phase4-output docs/phase4-example.json
uv run ruff check backend worker scripts
uv run ruff format --check backend worker scripts
uv run python -m compileall -q backend/app worker
uv sync --frozen --offline --group integration
```

[phase4-example.json](phase4-example.json) is exported only by the evaluation harness after
real verification succeeds. It contains exact original and synthetic SHAs, patches, hashes,
run outcomes/exit codes, Git/pytest argv, stdout/stderr, timestamps and actual graph evidence.
Fixture labels live exclusively under tests. Production chooses candidates from recorded
rankings; it does not recognize fixture names or contain known culprits.

The example changes two functions in one file/commit. Removing `valid` alone restores the
test while the unrelated function's change remains. Reintroducing `valid` restores the exact
bad source tree and original failure. The independent `unused` experiment is REJECTED.

Reruns create new timestamps, IDs and synthetic commit hashes; corresponding tree contents
are reproducible from the recorded baseline and patch. Temporary paths in logs are historical.
To run against another reviewed fixture, register/index/investigate it using Phase 3 APIs,
then call `/investigations/{id}/verify` and poll the experiment/report endpoints.

## Remaining limitations

No frontend, arbitrary-code sandbox, distributed jobs, binary search, automatic hunk splitting,
merge/root-commit verification, dependency installation or benchmark accuracy study. No unique
cause is claimed for interacting changes. The selected test file is protected, but changes to
other test helpers/environment files may still affect the oracle; all code is trusted and
reports must be interpreted under that limitation. Docker Compose and Python 3.12 have not
been executed in this development environment. There is no configured type checker.
