# CodeWitness architecture

CodeWitness helps a developer turn a known passing/failing Python test boundary into an inspectable list of changed functions, then test candidate interventions. It combines actual Git objects, revision-specific AST analysis, test-context coverage, bounded inferred dependencies, and conservative removal/reapplication experiments. It does not generate patches or use an LLM to rank candidates.

```mermaid
flowchart LR
  UI[Next.js dashboard] --> Proxy[Same-origin API proxy]
  Proxy --> API[FastAPI: single process]
  API --> Git[RepositoryManager: Git objects]
  Git --> AST[Python AST and diff indexing]
  AST --> Graph[(FalkorDB)]
  API --> Coverage[CoverageService]
  Coverage --> Worker[Separate trusted pytest worker]
  Worker --> Coverage
  Coverage --> Graph
  API --> Ranking[Deterministic ranking]
  Ranking --> Graph
  API --> Jobs[One running + one queued experiment]
  Jobs --> Verify[Temporary clone: remove / reapply]
  Verify --> Coverage
  Verify --> Graph
  Graph --> API
```

The frontend never imports benchmark outputs or creates evidence relationships. URL parameters identify repository, investigation, selected suspect, experiment and screen. Generated OpenAPI types back the centralized client. Polling reads server state and stops on finalized reports; errors do not replace data with a demonstration result. Empty/incomplete graph projections are explicitly labeled.

## Graph schema and identity

| Nodes / relationships | Meaning |
| --- | --- |
| Repository HAS_COMMIT Commit; Commit PARENT_OF Commit | Actual Git history, with parent-to-child direction |
| Commit HAS_FILE FileVersion; FileVersion DEFINES FunctionVersion / ClassVersion | Exact revision source definitions |
| Commit CONTAINS Change; Change MODIFIES symbol | Actual diff; old/new side provenance remains on modification edges |
| FunctionVersion STATIC_CALLS FunctionVersion | Conservatively resolved same-revision AST calls; inference, not observed tracing |
| FunctionVersion SAME_SOURCE FunctionVersion | Exact whole-file bytes and matching symbol bounds/name; identity correspondence, not execution |
| TestRun EXECUTES Test; TestRun AT_REVISION Commit | Exact selected pytest test and source revision |
| TestRun COVERS FunctionVersion / COVERS_FILE FileVersion | Actual test-context lines; coverage edges target the run's revision |
| TestRun OBSERVED Failure | Recorded pytest assertion failure |
| Investigation BASELINE / FAILING_RUN TestRun | Requested baseline/bad roles, not assumed test outcomes |
| Investigation HAS_EXPERIMENT Experiment; Experiment EVALUATES Change | Persisted experimental provenance |
| Experiment PRODUCED TestRun | Role: GOOD_BASELINE, BAD_BASELINE, REVERT, REAPPLY |
| Repository INDEXED IndexRange | Completed indexing range |

Source keys hash repository, revision, path, qualified name and definition line. Repository keys derive from canonical paths. Run/investigation/experiment IDs are unique; synthetic intervention commits live in a separate cloned repository namespace. Stable key indexes support bounded joins. Immutable finalized payloads retain commands, logs and reports. Graph imports use multiple queries, not a single transaction; partial imports after failure are possible.

## Algorithms and bounded data structures

RepositoryManager reads committed blobs using fixed Git argv with hooks, external diffs, text conversion and lazy fetch disabled. Inputs use hexadecimal commit IDs; canonical indexing roots and exact execution-trust paths are separate. A good ancestor/bad range is limited to 50 commits, 2,000 Python files per revision and 2 MB per source file. AST visitors identify qualified functions/classes and conservative static calls. Unknown/dynamic/cross-file calls remain warnings, never guessed edges.

Diff intervals are retained as ranges, intersected with symbol bounds; interval subtraction preserves module-level changes without expanding ranges into huge sets. Candidate rows are grouped by change and symbol, preferring new versions and retaining deletions. Candidate discovery is limited to 5,000 rows. Tests execute from fresh committed-blob snapshots with bounded files/bytes and worker CPU/memory/output/wall limits.

Ranking uses actual changed-line coverage (tier 1), function-body coverage without changed-line execution (tier 2), a 1–3 edge static dependency path from a covered function (tier 3), or no positive evidence (tier 4). Sort ties by distance, descending overlap count, commit, path, qualified symbol and ID. The static query limits returned paths to 20; query timeout is five seconds. Historical coverage joins require byte-identical whole files. No confidence percentages, learned weights or culprit labels participate.

Verification runs repeated good/bad baselines, selects only unambiguous complete function hunks, checks exact source identity and patch applicability, applies the inverse in an independent clone, repeats tests, reapplies, and checks restoration of the bad tree and original failure signature. Unsupported isolation and new/different failures remain inconclusive. VERIFIED requires repeated PASS → FAIL → PASS → FAIL with matching recorded environments; it does not imply a unique or universal cause. Scope and limitations remain explicit in reports.

## Actual Cypher examples

```cypher
MATCH (:Repository {key:$repository})-[:HAS_COMMIT]->(c:Commit)-[:CONTAINS]->(d:Change)
WHERE c.sha IN $commits
OPTIONAL MATCH (d)-[m:MODIFIES]->(f)
RETURN d.key,c.sha,d.path,f.key,f.qualified_name,m.side
LIMIT 5001
```

```cypher
MATCH (r:TestRun {key:$run})-[e:COVERS]->(f:FunctionVersion)
WHERE f.revision = r.revision
RETURN f.key, f.path, f.qualified_name, e.lines
ORDER BY f.path, f.qualified_name
```

```cypher
MATCH (r:TestRun {key:$run})-[:COVERS]->(start:FunctionVersion)
MATCH p=(start)-[:STATIC_CALLS*1..3]->(target:FunctionVersion {key:$function})
WHERE ALL(n IN nodes(p) WHERE n.revision = r.revision)
RETURN [n IN nodes(p) | n.key] AS keys, length(p) AS distance
ORDER BY distance, keys
LIMIT 20
```

```cypher
MATCH (:Experiment {key:$id})-[p:PRODUCED]->(r:TestRun)
RETURN p.role,r.key,r.revision
```

All source values are parameters. Full production queries are in `backend/app/graph/evidence_queries.py` and `store.py`; [Phase 3](phase3.md) and [Phase 4](phase4.md) document full coverage and intervention contracts.

## Evaluation, reliability and operating boundary

The evaluation generator, blind engine, ablation ordering and scorer live outside production in `benchmarks/` and `scripts/benchmark.py`. Labels are revealed only after the blind subprocess completes. Shared candidate acquisition isolates ranking differences; independent verification attempts preserve actual costs and outcomes. See [methodology and comparison](benchmark-methodology.md), [raw benchmark summary](benchmark-results/summary.md), [four-risk audit](four-risk-audit.md), and [failure/restart audit](reliability.md).

Git reading, AST indexing, graph storage, ranking and report viewing are general mechanisms within the documented Python/history limits. **Execution and intervention remain trusted-fixture-only**. The worker is not a host filesystem/network sandbox; there is no production authentication, distributed queue, automatic crash resumption, or safe arbitrary-repository dependency provisioning. Exact run environment capture is not hermetic execution.

[Local setup](phase5.md) describes the verified non-Docker stack. The demo's graph is disposable; persistent history requires separately configured persistent FalkorDB. Docker Compose remains untested here because Docker is unavailable. The frontend and evaluation are implemented; robust untrusted-code isolation, independent real-project validation and stronger crash recovery remain future work.
