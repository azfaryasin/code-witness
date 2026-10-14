# Phase 5 — interactive local dashboard

The Next.js dashboard reads the running FastAPI service and FalkorDB. It has no fixture-data fallback. Repository setup, investigation history, suspect selection, the React Flow graph, source diff, live verification, cancellation, and report exports use actual API responses. The browser URL preserves repository, investigation, suspect, experiment, and screen selections.

## One-command genuine demo

Requirements: Linux supported by FalkorDBLite, Python 3.12+, Git, uv, and Node 22.12+ (Node 26 was used for validation). Package installation needs network access. Run from the repository root:

```bash
./scripts/demo.sh
```

This installs locked dependencies, builds the frontend, creates the existing `unrelated` trusted fixture in a temporary directory, and starts packaged FalkorDB, a single FastAPI worker, and the production dashboard. It opens the browser on port 3000 with the real repository selected. Use `./scripts/demo.sh --no-open --port 3100` to select another port or suppress browser launch.

1. Keep the two default revisions and `test_auth.py::test_session`.
2. Click **Start investigation**. The backend executes the actual baselines and ranks the two changes.
3. Select either suspect; inspect the graph, filters, evidence IDs, and patch. `valid` ranks ahead of `unused`.
4. Click **Verify candidate** on `valid`. The worker performs repeated baseline, removal, and reapplication runs.
5. Expand any recorded run for its actual command, SHA, exit code, duration, stdout, and stderr.
6. Open **Report** and download Markdown or JSON. A second experiment can be cancelled from Verification.

The interface never prepopulates a successful result. The four-stage result is displayed only as runs are recorded. Ctrl+C shuts down the services and removes this disposable demo’s repositories and graph. Refresh recovery works while those services remain available; demo data does not survive shutdown. Use your existing persistent backend to retain investigations across sessions.

After dependencies and the production build exist, launch without reinstalling:

```bash
.venv/bin/python scripts/demo.py
# Development mode instead:
.venv/bin/python scripts/demo.py --dev --no-open
```

## Existing backend / separate frontend

Start FalkorDB using the existing Compose setup or your configured instance. Set exact trusted fixture paths on the API operator’s environment:

```bash
CODEWITNESS_REPOSITORY_ROOTS=/absolute/fixtures \
CODEWITNESS_TRUSTED_REPOSITORIES=/absolute/fixtures/repo \
uv run uvicorn app.api.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

In a second terminal:

```bash
npm --prefix frontend ci
CODEWITNESS_API_URL=http://127.0.0.1:8000 npm --prefix frontend run dev
```

Open http://127.0.0.1:3000 and register an allowlisted path if necessary. Registration does not grant execution trust. The Next.js server proxies requests to the configured API through `/api/backend`; there is no public browser environment variable or CORS dependency. It binds to loopback. This local tool has no authentication and is not an Internet deployment configuration.

## Display-to-response mapping

All paths below are under `/api/v1`.

| Display | Actual response / fields |
| --- | --- |
| Connection indicator | `GET /health`, which checks FalkorDB readiness |
| Repository selector, trust, index counts | `GET /repositories`: accessible registered repository paths, operator trust configuration, distinct graph FileVersion / FunctionVersion counts |
| Commit selector/history | `GET /repositories/{id}/history`: bounded `git rev-list --topo-order --max-count=50 --all`, with real commit subjects |
| Test suggestions | `GET /repositories/{id}/tests?revision=...`: static AST candidates from that Git revision; manual pytest node ID remains editable |
| Prior investigations | `GET /repositories/{id}/investigations`: persisted Investigation payload summaries |
| Investigation lifecycle | `POST /investigations` response; in-flight UI describes a pending synchronous request, without fabricated stages or percentage |
| Baselines | `GET /test-runs/{good_run_id,bad_run_id}`: actual outcome, command, revision, coverage, logs |
| Suspect order and tier | `GET /investigations/{id}`: `suspects` in backend order, `tier`, `graph_distance`, `explanation`, warnings |
| Source diff / execution highlight | Suspect `patch`, `changed_ranges`, `old_ranges`, `covered_changed_lines`; only recorded covered new-line numbers receive a teal rail |
| Evidence graph | `GET /investigations/{id}/suspects/{suspect}/evidence`: actual bounded nodes and relationships, never reconstructed dependencies |
| Experimental graph | VerificationReport `graph`, opened from **Inspect experimental graph**, including actual Experiment and produced-run relationships |
| Highlighted path | Suspect `paths[].nodes` and `relationships`, matched to returned graph edges |
| Inspector | Graph node `id`, labels, path, qualified name, start/end; revision is `coalesce(n.revision,n.sha)` |
| Observed / inferred / structure filters | Actual relationship type: COVERS, COVERS_FILE, EXECUTES, OBSERVED, PRODUCED are observed; STATIC_CALLS and SAME_SOURCE are inferred; remaining types are structural/Git |
| Start verification | `POST /investigations/{id}/verify` with selected suspect, chosen 2–5 repeats, reapply=true, timeout=10 seconds |
| Experiment picker | `GET /investigations/{id}/experiments` |
| Live state and stage runs | `GET /experiments/{id}/report`: experiment `state/status`, four run-ID arrays joined to actual `runs` |
| Cancellation | `POST /experiments/{id}/cancel`; UI waits for subsequent server state, does not label the request as completed cancellation |
| Artifacts and caveats | Report experiment patch, SHA-256, Git actions, created revisions, reason, limitations |
| Reports and downloads | Exact VerificationReport JSON; Markdown derives from the same candidate, evidence paths, runs, commands, artifacts, and limitations. The report screen also lists the investigation’s candidate rankings. |

New backend endpoints are read-only discovery. Existing indexing, ranking, test execution, and verification algorithms are unchanged. Optional source bounds and actual commit SHAs were added to the evidence projection.

## Contracts and validation

```bash
.venv/bin/python scripts/export_openapi.py
npm --prefix frontend run generate:api
npm --prefix frontend run typecheck
npm --prefix frontend test
npm --prefix frontend run build
.venv/bin/python scripts/test_integration.py
```

`frontend/openapi.json` is exported directly from `create_app().openapi()` without connecting to a graph. `lib/schema.d.ts` is generated with openapi-typescript. The API client centralizes transport/errors and uses those schema types. Defaults are required in response aliases because FastAPI serializes default-valued fields.

Browser test (starts its own disposable genuine stack on port 3100):

```bash
cd frontend
npx playwright install chromium
npm run test:e2e
```

The smoke test creates an investigation, switches suspects, checks path highlighting and observed filtering, executes real repeated verification, asserts all eight PASS/FAIL outcomes, expands logs, reloads, exports the report, and cancels a second experiment. Screenshots are saved under `docs/screenshots/`. Local process/socket/browser execution must be allowed. Unit tests use isolated test inputs and one explicitly recorded real report solely inside test files; production components never import those examples.

## Limits made visible

- Investigation creation is synchronous; the current API has no intermediate indexing/ranking progress or investigation cancellation. Navigating away can hide its in-flight request; completed results are recoverable from history.
- Reports poll every 1.5 seconds until FINISHED; experiment lists refresh every 3 seconds and graph health every 15 seconds. Failed refreshes retain the last real response and display an error. No overlapping polling requests are scheduled by the resource hook.
- Test suggestions are static AST discovery, not pytest collection. Parametrization and custom collection may need a manual node ID.
- Git history is bounded to 50 revisions. Repository/history discovery is bounded to 1,000 persisted records; evidence graph bounds remain those of the backend.
- Deterministic graph columns group actual node types; they do not imply additional causal relationships. Dashed edges explicitly denote inference. Nodes without source/revision data say so.
- Diffs are unified. Deleted/unavailable code has no invented new-line coverage. Logs render a bounded initial chunk with explicit expansion and full download.
- Existing trusted-code execution and single-worker limits still apply. VERIFIED is a result under the recorded test conditions, not a universal proof.
