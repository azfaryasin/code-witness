"use client";
import { useState } from "react";
import type { Report, Run } from "@/lib/types";
import { api } from "@/lib/api";
import { download, markdownReport, short } from "@/lib/presentation";
import { Evidence } from "./evidence";
import { Badge, Log, Notice } from "./primitives";
export function RunDetails({
  run,
  expanded = false,
}: {
  run: Run;
  expanded?: boolean;
}) {
  return (
    <details className="run-detail" open={expanded}>
      <summary>
        <Badge value={run.outcome} />
        <code>{short(run.revision)}</code>
        <span>
          exit {run.exit_code ?? "—"} · {run.duration_seconds.toFixed(2)}s
        </span>
      </summary>
      <dl>
        <dt>Run ID</dt>
        <dd>{run.id}</dd>
        <dt>Revision</dt>
        <dd>{run.revision}</dd>
        <dt>Command (argv)</dt>
        <dd>{JSON.stringify(run.command)}</dd>
        <dt>Working directory</dt>
        <dd>{run.cwd}</dd>
        <dt>Started</dt>
        <dd>{run.started_at}</dd>
        <dt>Coverage</dt>
        <dd>{run.coverage_status}</dd>
      </dl>
      {run.warnings.map((w, i) => (
        <Notice key={i}>{w}</Notice>
      ))}
      <Log text={run.stdout} name={`stdout-${short(run.id)}`} />
      <Log text={run.stderr} name={`stderr-${short(run.id)}`} />
    </details>
  );
}
export function Verification({
  report,
  onUpdate,
  reportView = false,
}: {
  report: Report;
  onUpdate: () => void;
  reportView?: boolean;
}) {
  const e = report.experiment;
  const [showGraph, setShowGraph] = useState(false);
  const [selectedRun, setSelectedRun] = useState<string>();
  const runDetails = report.runs.find((r) => r.id === selectedRun);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const stages = [
    ["Known-good baseline", e.good_runs],
    ["Known-bad baseline", e.bad_runs],
    ["Candidate removed", e.revert_runs],
    ["Candidate reapplied", e.reapply_runs],
  ] as const;
  async function cancel() {
    setBusy(true);
    try {
      await api.cancel(e.id);
      setMessage(
        "Cancellation requested. Waiting for the worker to record its final state.",
      );
      onUpdate();
    } catch (err) {
      setMessage((err as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <div className="panel-heading">
        <div>
          <span className="eyebrow">
            {reportView
              ? "EVIDENCE-BACKED REPORT"
              : "COUNTERFACTUAL EXPERIMENT"}
          </span>
          <h2>
            {reportView
              ? "A reproducible finding"
              : "Test the change. Observe the result."}
          </h2>
        </div>
        <Badge value={e.status || e.state} />
      </div>
      <div className="experiment-summary">
        <code>{e.id}</code>
        <p>{e.reason || "Waiting for recorded experimental evidence."}</p>
        <div className="actions">
          {e.state !== "FINISHED" && (
            <button disabled={busy || e.cancel_requested} onClick={cancel}>
              {e.cancel_requested
                ? "Cancellation requested"
                : busy
                  ? "Requesting…"
                  : "Cancel experiment"}
            </button>
          )}
          <button
            onClick={() =>
              download(
                `codewitness-${e.id}.json`,
                JSON.stringify(report, null, 2),
                "application/json",
              )
            }
          >
            Export JSON
          </button>
          <button
            onClick={() =>
              download(`codewitness-${e.id}.md`, markdownReport(report))
            }
          >
            Export Markdown
          </button>
        </div>
      </div>
      {message && <Notice>{message}</Notice>}
      <div className="timeline">
        {stages.map(([name, ids], i) => (
          <section className="stage" key={name}>
            <span className="stage-index">0{i + 1}</span>
            <h3>{name}</h3>
            {ids.length ? (
              ids.map((id) => {
                const run = report.runs.find((r) => r.id === id);
                return run ? (
                  <button
                    key={id}
                    className="stage-run"
                    aria-label={`Inspect ${name} run ${ids.indexOf(id) + 1}`}
                    aria-pressed={selectedRun === id}
                    onClick={() => setSelectedRun(id)}
                  >
                    <Badge value={run.outcome} />
                    <code>{short(run.revision)}</code>
                    <small>
                      exit {run.exit_code ?? "—"} ·{" "}
                      {run.duration_seconds.toFixed(2)}s
                    </small>
                  </button>
                ) : (
                  <p key={id}>
                    Run {short(id)} recorded; details not available yet.
                  </p>
                );
              })
            ) : (
              <p className="muted">No run recorded</p>
            )}
          </section>
        ))}
      </div>
      {runDetails && (
        <section className="panel selected-run">
          <div className="panel-heading">
            <h3>Recorded run details</h3>
            <button onClick={() => setSelectedRun(undefined)}>
              Close run details
            </button>
          </div>
          <RunDetails key={runDetails.id} run={runDetails} expanded />
        </section>
      )}
      <div className="report-grid">
        <section className="panel">
          <h3>Candidate & scope</h3>
          <p className="mono">
            {e.candidate.path} · {e.candidate.function || "file change"}
          </p>
          <Badge value={`Tier ${e.candidate.tier}`} />
          <p>{e.candidate.explanation}</p>
          <dl>
            <dt>Good revision</dt>
            <dd>{e.request.good}</dd>
            <dt>Bad revision</dt>
            <dd>{e.request.bad}</dd>
            <dt>Removed revision</dt>
            <dd>{e.reverted_revision || "Not recorded"}</dd>
            <dt>Reapplied revision</dt>
            <dd>{e.reapplied_revision || "Not recorded"}</dd>
            <dt>Test</dt>
            <dd>{e.request.test_id}</dd>
            <dt>Scope</dt>
            <dd>{e.scope}</dd>
            <dt>Patch SHA-256</dt>
            <dd>{e.patch_sha256 || "Not recorded"}</dd>
            <dt>Elapsed (recorded)</dt>
            <dd>{e.duration_seconds.toFixed(2)}s</dd>
          </dl>
        </section>
        <section className="panel">
          <h3>Interpretation & limitations</h3>
          <p>
            VERIFIED records repeatable removal and reapplication evidence.
            SUPPORTED is weaker evidence. REJECTED means the candidate did not
            repair the failure. INCONCLUSIVE and ERROR do not establish
            causality.
          </p>
          {e.limitations.map((l, i) => (
            <p key={i} className="caveat">
              {l}
            </p>
          ))}
        </section>
      </div>
      <details className="details">
        <summary>Recorded reproduction commands</summary>
        <Log text={report.reproduction.join("\n\n")} name="reproduction" />
      </details>
      <details className="details">
        <summary>Patch and Git artifacts</summary>
        <Log text={e.patch} name="candidate.patch" />
        <Log text={JSON.stringify(e.git_actions, null, 2)} name="git-actions" />
      </details>
      <button aria-expanded={showGraph} onClick={() => setShowGraph((v) => !v)}>
        {showGraph ? "Hide experimental graph" : "Inspect experimental graph"}
      </button>
      {showGraph && (
        <section className="panel evidence-panel">
          <Evidence graph={report.graph} suspect={e.candidate} />
        </section>
      )}
      <details className="details">
        <summary>Actual evidence paths</summary>
        <Log
          text={JSON.stringify(e.candidate.paths, null, 2)}
          name="evidence-paths"
        />
      </details>
    </>
  );
}
