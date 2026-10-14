# Foundation contracts

RepositoryManager reads Git objects through fixed argv commands, with hooks, external diffs,
text conversion and lazy network fetches disabled. API inputs accept hexadecimal commit IDs
only. Roots are operator-configured and canonicalized; repository execution is restricted to explicitly trusted fixtures through a separate worker process.

`Repository -> Commit -> Change` stores actual history. `Commit PARENT_OF Commit` points
from parent to child. Source keys include repository, exact revision, relative path, qualified
name and definition line. Files define function versions (including methods); classes use
ClassVersion nodes. Changes attach to symbols on both sides, with `side` provenance.
Unresolved calls and parse errors are stored as warnings, never synthesized edges.

Index requests provide good and bad SHAs. Only ancestor ranges are accepted, at most 50
commits, 2,000 files per revision, 2 MB per source file. Merge diffs use the first parent and
are explicitly flagged. A range is marked complete only after all imports succeed. Failed
imports may leave partial evidence, and can be retried idempotently. Cross-revision symbol correspondence is only asserted for byte-identical files; see Phase 3. Cypher parameters hold all user/source data.

API contracts: repository registration, index summary, commit list, liveness and readiness.
Repository metadata lives in FalkorDB. Readiness performs a graph query, not just Redis PING.
Graph indexes cover stable keys. Single API worker serializes indexing within the process.
This is a local developer service, bound to localhost; there is no authentication layer yet.

Phase 3 adds a trusted-fixture pytest worker, actual context-aware coverage, TestRun evidence,
and graph-based four-tier ranking. API code never imports or tests repository modules in its
own process. Full contracts, queries, endpoints and limitations are in [phase3.md](phase3.md).

Phase 4 adds VerificationService, bounded background jobs, immutable Experiment records and
PRODUCED edges tagged GOOD_BASELINE/BAD_BASELINE/REVERT/REAPPLY. A separate temporary Git clone
holds intervention commits; experimental coverage uses its own repository namespace.
Function-scoped patches preserve unrelated edits. Explicit whole-commit experiments are
labeled as commit-level evidence. See [phase4.md](phase4.md) for exact commands and Cypher.

Later phases: robust restricted execution containers, streamed progress, frontend and evaluation.
