# Foundation contracts

RepositoryManager reads Git objects through fixed argv commands, with hooks, external diffs,
text conversion and lazy network fetches disabled. API inputs accept hexadecimal commit IDs
only. Roots are operator-configured and canonicalized; repository execution is not supported.

`Repository -> Commit -> Change` stores actual history. `Commit PARENT_OF Commit` points
from parent to child. Source keys include repository, exact revision, relative path, qualified
name and definition line. Files define function versions (including methods); classes use
ClassVersion nodes. Changes attach to symbols on both sides, with `side` provenance.
Unresolved calls and parse errors are stored as warnings, never synthesized edges.

Index requests provide good and bad SHAs. Only ancestor ranges are accepted, at most 50
commits, 2,000 files per revision, 2 MB per source file. Merge diffs use the first parent and
are explicitly flagged. A range is marked complete only after all imports succeed. Failed
imports may leave partial evidence, and can be retried idempotently. No cross-revision
symbol equivalence is inferred yet. Cypher parameters hold all user/source data.

API contracts: repository registration, index summary, commit list, liveness and readiness.
Repository metadata lives in FalkorDB. Readiness performs a graph query, not just Redis PING.
Graph indexes cover stable keys. Single API worker serializes indexing within the process.
This is a local developer service, bound to localhost; there is no authentication layer yet.

Later phases: restricted execution worker, observed coverage, graph-based ranking,
verification, investigation state machine/events, frontend and evaluation. No repository
code is imported, tested or executed by this foundation. No worker is claimed to exist.
