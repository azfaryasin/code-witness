"use client";
import { useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import {
  Activity,
  GitBranch,
  Network,
  FlaskConical,
  FileText,
  ArrowRight,
  FolderGit2,
  ShieldCheck,
} from "lucide-react";
import { api } from "@/lib/api";
import { useResource } from "@/lib/use-resource";
import { short } from "@/lib/presentation";
import { Badge, Empty, Loading, Notice } from "./primitives";
import { Evidence } from "./evidence";
import { RunDetails, Verification } from "./verification";
import type { Repository } from "@/lib/types";
export default function Dashboard() {
  const params = useSearchParams(),
    router = useRouter();
  const repo = params.get("repo") || "",
    id = params.get("investigation") || "",
    exp = params.get("experiment") || "",
    view = params.get("view") || "workspace";
  function navigate(values: Record<string, string>) {
    const p = new URLSearchParams(params);
    Object.entries(values).forEach(([k, v]) => (v ? p.set(k, v) : p.delete(k)));
    router.push("?" + p.toString());
  }
  const repositories = useResource("repositories", api.repositories);
  const health = useResource("health", api.health, 15000);
  const investigation = useResource(id, () => api.investigation(id));
  const history = useResource(repo + id, () => api.history(repo));
  const selected =
    investigation.data?.suspects.find((s) => s.id === params.get("suspect")) ||
    investigation.data?.suspects[0];
  const graph = useResource(selected ? `${id}/${selected.id}` : "", () =>
    api.evidence(id, selected!.id),
  );
  const experiments = useResource(id, () => api.experiments(id), 3000);
  const report = useResource(
    exp,
    () => api.report(exp),
    1500,
    (value) => value.experiment.state !== "FINISHED",
  );
  const runs = useResource(investigation.data?.good_run_id || "", async () =>
    Promise.all([
      api.run(investigation.data!.good_run_id!),
      api.run(investigation.data!.bad_run_id!),
    ]),
  );
  const [error, setError] = useState(""),
    [busy, setBusy] = useState(false),
    [repeats, setRepeats] = useState(2);
  const repository = repositories.data?.find((r) => r.id === repo);
  async function verify() {
    if (!selected) return;
    setBusy(true);
    setError("");
    try {
      const e = await api.verify(id, selected.id, repeats);
      navigate({ experiment: e.id, view: "verification" });
      experiments.reload();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="app-shell">
      <header className="topbar">
        <a className="brand" href="/">
          <span className="brand-icon">
            <Activity size={22} />
          </span>
          CodeWitness<span className="version">LOCAL</span>
        </a>
        <span className="topbar-caption">
          Regression investigation workspace
        </span>
        <span
          className={`connection ${health.data && !health.error ? "connected" : ""}`}
        >
          <i />
          {health.error
            ? "Backend unavailable"
            : health.data
              ? "FalkorDB connected"
              : "Connecting…"}
        </span>
      </header>
      <div className="app-body">
        <aside className="sidebar">
          <div className="workspace-label">
            <FolderGit2 size={16} /> REPOSITORY
          </div>
          <label className="sr-only" htmlFor="repository">
            Repository
          </label>
          <select
            id="repository"
            value={repo}
            onChange={(e) =>
              navigate({
                repo: e.target.value,
                investigation: "",
                suspect: "",
                experiment: "",
                view: "workspace",
              })
            }
          >
            <option value="">Select repository</option>
            {repositories.data?.map((r) => (
              <option key={r.id} value={r.id}>
                {r.path.split("/").pop()}
              </option>
            ))}
          </select>
          {repository && (
            <div className="repo-meta">
              <span>
                <ShieldCheck size={13} />
                {repository.trusted
                  ? "Trusted for execution"
                  : "Read-only repository"}
              </span>
              <span>
                {repository.files} file versions · {repository.functions}{" "}
                functions
              </span>
            </div>
          )}
          <nav aria-label="Investigation screens">
            {[
              ["workspace", "Workspace", FolderGit2],
              ["evidence", "Evidence graph", Network],
              ["verification", "Verification", FlaskConical],
              ["report", "Report", FileText],
            ].map(([key, label, Icon]) => {
              const C = Icon as typeof Activity;
              return (
                <button
                  key={String(key)}
                  className={view === key ? "active" : ""}
                  onClick={() => navigate({ view: String(key) })}
                >
                  <C size={17} />
                  {String(label)}
                  {key === "verification" &&
                    report.data?.experiment.state === "RUNNING" && (
                      <span className="live-dot" />
                    )}
                </button>
              );
            })}
          </nav>
          <div className="section-label">
            INVESTIGATIONS <span>{history.data?.length ?? 0}</span>
          </div>
          {history.error && (
            <Notice retry={history.reload}>{history.error}</Notice>
          )}
          <div className="history">
            {history.data?.map((h) => (
              <button
                className={h.id === id ? "active" : ""}
                key={h.id}
                onClick={() =>
                  navigate({
                    investigation: h.id,
                    suspect: "",
                    experiment: "",
                    view: "evidence",
                  })
                }
              >
                <GitBranch size={14} />
                <span>
                  {short(h.good)} → {short(h.bad)}
                  <small>{h.test_id}</small>
                </span>
              </button>
            ))}
          </div>
          {investigation.data && (
            <>
              <div className="section-label">
                RANKED SUSPECTS{" "}
                <span>{investigation.data.suspects.length}</span>
              </div>
              <div className="suspects">
                {investigation.data.suspects.map((s, i) => (
                  <button
                    key={s.id}
                    className={selected?.id === s.id ? "active" : ""}
                    onClick={() =>
                      navigate({ suspect: s.id, view: "evidence" })
                    }
                  >
                    <span className="rank">{i + 1}</span>
                    <span>
                      <strong>{s.function || "File change"}</strong>
                      <small>{s.path}</small>
                      <span className="suspect-meta">
                        Tier {s.tier} · {s.covered_changed_lines.length}{" "}
                        executed lines
                      </span>
                    </span>
                  </button>
                ))}
              </div>
            </>
          )}
          <div className="sidebar-footer">
            <span className="dot observed" /> Recorded evidence.
            <br />
            Reproducible conclusions.
          </div>
        </aside>
        <main>
          <div className="breadcrumb">
            WORKSPACE <span>/</span>{" "}
            {repository?.path.split("/").pop() || "Select repository"}{" "}
            <span>/</span> {view}
          </div>
          {repositories.error && (
            <Notice retry={repositories.reload}>{repositories.error}</Notice>
          )}
          {health.error && (
            <Notice retry={health.reload}>{health.error}</Notice>
          )}
          {error && <Notice>{error}</Notice>}
          {view === "workspace" ? (
            <Workspace
              key={repo}
              repository={repository}
              onRegistered={() => repositories.reload()}
              onInvestigated={(newId) => {
                navigate({
                  investigation: newId,
                  view: "evidence",
                  suspect: "",
                  experiment: "",
                });
                repositories.reload();
              }}
            />
          ) : (
            <>
              {investigation.loading && <Loading />}
              {investigation.error && (
                <Notice retry={investigation.reload}>
                  {investigation.error}
                </Notice>
              )}
              {!id && (
                <Empty title="Start with a failing test">
                  Choose a repository and compare two revisions in the
                  workspace.
                </Empty>
              )}
              {investigation.data && (
                <>
                  <div className="investigation-header">
                    <div>
                      <span className="eyebrow">
                        INVESTIGATION / {short(id)}
                      </span>
                      <h1>
                        {view === "evidence"
                          ? "Every change leaves evidence."
                          : view === "verification"
                            ? "From correlation to causality."
                            : "The evidence, preserved."}
                      </h1>
                      <p className="mono muted">{investigation.data.test_id}</p>
                    </div>
                    <Badge value={investigation.data.status} />
                  </div>
                  <div className="revision-strip">
                    <span>
                      <i className="dot observed" /> GOOD{" "}
                      <code title={investigation.data.good}>
                        {short(investigation.data.good)}
                      </code>
                    </span>
                    <ArrowRight size={16} />
                    <span>
                      <i className="dot bad" /> BAD{" "}
                      <code title={investigation.data.bad}>
                        {short(investigation.data.bad)}
                      </code>
                    </span>
                    <span>
                      {investigation.data.suspects.length} ranked candidates
                    </span>
                  </div>
                  {investigation.data.warnings.length > 0 && (
                    <details
                      className="details caveats"
                      open={investigation.data.status === "INCONCLUSIVE"}
                    >
                      <summary>
                        {investigation.data.warnings.length} recorded caveats ·
                        ranking is evidence relevance, not causal proof
                      </summary>
                      {investigation.data.warnings.map((w, i) => (
                        <p key={i}>{w}</p>
                      ))}
                    </details>
                  )}
                  {view === "evidence" && (
                    <>
                      {runs.error && (
                        <Notice retry={runs.reload}>{runs.error}</Notice>
                      )}
                      {runs.loading && (
                        <Loading text="Reading recorded baseline runs…" />
                      )}
                      {runs.data && (
                        <details className="details">
                          <summary>Investigation baseline results</summary>
                          {runs.data.map((r) => (
                            <RunDetails key={r.id} run={r} />
                          ))}
                        </details>
                      )}
                      {selected ? (
                        <>
                          <div className="candidate-bar">
                            <div>
                              <strong>
                                {selected.function || selected.path}
                              </strong>
                              <p>
                                Tier {selected.tier} · graph distance{" "}
                                {selected.graph_distance ?? "not recorded"} ·
                                commit <code>{short(selected.commit)}</code>
                              </p>
                            </div>
                            <label>
                              Repeats{" "}
                              <select
                                aria-label="Verification repeats"
                                value={repeats}
                                onChange={(e) => setRepeats(+e.target.value)}
                              >
                                {[2, 3, 4, 5].map((n) => (
                                  <option key={n}>{n}</option>
                                ))}
                              </select>
                            </label>
                            <button
                              className="primary"
                              disabled={busy}
                              onClick={verify}
                            >
                              <FlaskConical size={16} />
                              {busy ? "Starting…" : "Verify candidate"}
                            </button>
                          </div>
                          {selected.warnings.map((w, i) => (
                            <Notice key={i}>{w}</Notice>
                          ))}
                          <section className="panel evidence-panel">
                            {graph.loading && <Loading />}
                            {graph.error && (
                              <Notice retry={graph.reload}>
                                {graph.error}
                              </Notice>
                            )}
                            {graph.data && (
                              <Evidence
                                key={selected.id}
                                graph={graph.data}
                                suspect={selected}
                              />
                            )}
                          </section>
                        </>
                      ) : (
                        <Empty title="No ranked suspects">
                          Review the investigation warnings and baseline test
                          results.
                        </Empty>
                      )}
                    </>
                  )}
                  {(view === "verification" || view === "report") && (
                    <>
                      <div className="experiment-picker">
                        <label>
                          Recorded experiments{" "}
                          <select
                            aria-label="Recorded experiments"
                            value={exp}
                            onChange={(e) =>
                              navigate({ experiment: e.target.value })
                            }
                          >
                            <option value="">Select an experiment</option>
                            {experiments.data?.map((e) => (
                              <option key={e.id} value={e.id}>
                                {short(e.id)} ·{" "}
                                {e.candidate.function || e.candidate.path} ·{" "}
                                {e.id === report.data?.experiment.id
                                  ? report.data.experiment.status ||
                                    report.data.experiment.state
                                  : e.status || e.state}
                              </option>
                            ))}
                          </select>
                        </label>
                      </div>
                      {experiments.error && (
                        <Notice retry={experiments.reload}>
                          {experiments.error}
                        </Notice>
                      )}
                      {!exp && (
                        <Empty title="No experiment selected">
                          Choose a recorded experiment, or verify a candidate
                          from the evidence graph.
                        </Empty>
                      )}
                      {report.loading && <Loading />}
                      {report.error && (
                        <Notice retry={report.reload}>
                          Live update failed: {report.error}{" "}
                          {report.data ? "Showing last recorded response." : ""}
                        </Notice>
                      )}
                      {report.data && (
                        <Verification
                          key={exp}
                          report={report.data}
                          reportView={view === "report"}
                          onUpdate={report.reload}
                        />
                      )}
                      {view === "report" && (
                        <section className="panel">
                          <h3>Investigation candidate rankings</h3>
                          {investigation.data.suspects.map((s, i) => (
                            <div key={s.id} className="ranking-row">
                              <strong>
                                {i + 1}. {s.function || s.path}
                              </strong>
                              <Badge value={`Tier ${s.tier}`} />
                              <p>{s.explanation}</p>
                              <code>
                                {s.path} · {short(s.commit)}
                              </code>
                              <p className="muted">
                                {s.covered_changed_lines.length} executed
                                changed lines · distance{" "}
                                {s.graph_distance ?? "not recorded"}
                              </p>
                            </div>
                          ))}
                        </section>
                      )}
                    </>
                  )}
                </>
              )}
            </>
          )}
        </main>
      </div>
    </div>
  );
}
function Workspace({
  repository,
  onRegistered,
  onInvestigated,
}: {
  repository?: Repository;
  onRegistered: () => void;
  onInvestigated: (id: string) => void;
}) {
  const [path, setPath] = useState(""),
    [good, setGood] = useState(""),
    [bad, setBad] = useState(""),
    [test, setTest] = useState(""),
    [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  const commits = useResource(repository?.id || "", () =>
    api.commits(repository!.id),
  );
  const effectiveBad = commits.data?.some((c) => c.sha === bad)
    ? bad
    : commits.data?.[0]?.sha || "";
  const effectiveGood = commits.data?.some((c) => c.sha === good)
    ? good
    : commits.data?.[1]?.sha || "";
  const tests = useResource(
    repository && effectiveBad ? repository.id + effectiveBad : "",
    () => api.tests(repository!.id, effectiveBad),
  );
  const testId = test || tests.data?.tests[0] || "";
  async function start() {
    setBusy(true);
    setError("");
    try {
      const i = await api.investigate({
        repository_id: repository!.id,
        good: effectiveGood,
        bad: effectiveBad,
        test_id: testId,
        timeout_seconds: 10,
      });
      onInvestigated(i.id);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  async function register() {
    setError("");
    try {
      await api.register(path);
      onRegistered();
      setPath("");
    } catch (e) {
      setError((e as Error).message);
    }
  }
  return (
    <>
      <div className="hero">
        <span className="eyebrow">CODE → EVIDENCE → VERDICT</span>
        <h1>
          Find the change.
          <br />
          <span>Prove the regression.</span>
        </h1>
        <p>
          Trace a failing test through real execution evidence.
          <br />
          Then remove and reapply the suspect to test causality.
        </p>
      </div>
      {error && <Notice>{error}</Notice>}
      {!repository ? (
        <Empty title="Choose your investigation repository">
          Select a registered repository in the sidebar, or register an
          allowlisted local path below.
        </Empty>
      ) : (
        <section className="panel setup">
          <div className="panel-heading">
            <div>
              <span className="eyebrow">NEW INVESTIGATION</span>
              <h2>Define the regression boundary</h2>
            </div>
            <GitBranch size={24} />
          </div>
          <p className="mono muted">{repository.path}</p>
          {commits.loading && <Loading text="Reading Git history…" />}
          {commits.error && (
            <Notice retry={commits.reload}>{commits.error}</Notice>
          )}
          <div className="form-grid">
            <label>
              Known-good revision
              <select
                aria-label="Known-good revision"
                value={effectiveGood}
                onChange={(e) => setGood(e.target.value)}
              >
                {commits.data?.map((c) => (
                  <option key={c.sha} value={c.sha}>
                    {short(c.sha)} · {c.subject}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Known-bad revision
              <select
                aria-label="Known-bad revision"
                value={effectiveBad}
                onChange={(e) => setBad(e.target.value)}
              >
                {commits.data?.map((c) => (
                  <option key={c.sha} value={c.sha}>
                    {short(c.sha)} · {c.subject}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <label>
            Failing pytest test
            <input
              aria-label="Failing pytest test"
              list="tests"
              value={testId}
              onChange={(e) => setTest(e.target.value)}
              placeholder="tests/test_example.py::test_case"
            />
            <datalist id="tests">
              {tests.data?.tests.map((t) => (
                <option key={t} value={t} />
              ))}
            </datalist>
          </label>
          {tests.error && <Notice retry={tests.reload}>{tests.error}</Notice>}
          {tests.data?.warnings.map((w, i) => (
            <p key={i} className="muted small">
              {w}
            </p>
          ))}
          <div className="setup-footer">
            <span className="muted">Runs real pytest on trusted code.</span>
            <button
              className="primary"
              disabled={
                busy ||
                !repository.trusted ||
                !effectiveGood ||
                !effectiveBad ||
                effectiveGood === effectiveBad ||
                !testId
              }
              onClick={start}
            >
              {busy ? "Investigation running…" : "Start investigation"}
              <ArrowRight size={17} />
            </button>
          </div>
          {!repository.trusted && (
            <Notice>
              Execution requires the operator to configure this exact repository
              as trusted.
            </Notice>
          )}
          {busy && (
            <Loading text="Backend is indexing revisions, executing baselines, and ranking evidence. Intermediate progress is not exposed by this API." />
          )}
          <details className="details">
            <summary>
              Commit history · {commits.data?.length ?? 0} revisions
            </summary>
            {commits.data?.map((c) => (
              <div className="commit-row" key={c.sha}>
                <code title={c.sha}>{short(c.sha)}</code>
                <span>{c.subject}</span>
              </div>
            ))}
          </details>
        </section>
      )}
      <details className="details register">
        <summary>Register an allowlisted local repository</summary>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void register();
          }}
        >
          <label>
            Absolute repository path
            <input
              value={path}
              onChange={(e) => setPath(e.target.value)}
              placeholder="/path/to/repository"
              required
            />
          </label>
          <button type="submit">Register repository</button>
        </form>
        <p className="muted">
          Registration does not grant permission to execute tests.
        </p>
      </details>
    </>
  );
}
