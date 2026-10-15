"use client";
import { useMemo, useState } from "react";
import {
  ReactFlow,
  Background,
  Controls,
  MarkerType,
  Position,
} from "@xyflow/react";
import type { Graph, Suspect } from "@/lib/types";
import {
  edgeKind,
  filterEdges,
  pathEdges,
  parseDiff,
  short,
} from "@/lib/presentation";
import { Badge, Empty, Notice } from "./primitives";
export function Evidence({
  graph,
  suspect,
}: {
  graph: Graph;
  suspect: Suspect;
}) {
  const [enabled, setEnabled] = useState(["observed", "inferred", "git"]);
  const [selected, setSelected] = useState("");
  const highlighted = pathEdges(suspect);
  const edges = filterEdges(graph, enabled);
  const nodes = useMemo(() => {
    const columns: Record<string, number> = {
      Commit: 0,
      Change: 1,
      FileVersion: 2,
      FunctionVersion: 2,
      Test: 0,
      TestRun: 1,
      Failure: 2,
      Experiment: 0,
    };
    const counts: Record<number, number> = {};
    return graph.nodes.map((n) => {
      const label = n.labels[0] ?? "Evidence";
      const col = columns[label] ?? 2;
      const row = counts[col] ?? 0;
      counts[col] = row + 1;
      return {
        id: n.id,
        position: { x: col * 250, y: row * 190 },
        sourcePosition: Position.Right,
        targetPosition: Position.Left,
        data: {
          label: (
            <>
              <small>{label}</small>
              <strong>
                {n.function || n.path?.split("/").pop() || short(n.id)}
              </strong>
              <code>{short(n.revision)}</code>
            </>
          ),
        },
        className: `evidence-node node-${label.toLowerCase()} ${suspect.paths.some((p) => p.nodes.includes(n.id)) ? "on-path" : ""}`,
        style: { width: 205 },
      };
    });
  }, [graph, suspect]);
  const missing = suspect.paths.some((p) =>
    p.relationships.some(
      (relationship, i) =>
        !graph.edges.some(
          (e) =>
            e.source === p.nodes[i] &&
            e.target === p.nodes[i + 1] &&
            e.relationship === relationship,
        ),
    ),
  );
  if (!graph.nodes.length)
    return (
      <>
        <Empty title="No evidence nodes available">
          The backend returned an empty graph. No relationships have been
          inferred to fill the gap.
        </Empty>
        <Diff suspect={suspect} />
      </>
    );
  const node = graph.nodes.find((n) => n.id === selected);
  const edge = edges.find((e) => `edge-${graph.edges.indexOf(e)}` === selected);
  return (
    <>
      <div className="panel-heading">
        <div>
          <span className="eyebrow">EVIDENCE EXPLORER</span>
          <h2>Follow the regression</h2>
        </div>
        <Badge value={`${graph.nodes.length} nodes`} />
      </div>
      {missing && (
        <Notice>
          The returned graph is incomplete for this suspect’s recorded paths.
          Missing relationships are not drawn.
        </Notice>
      )}
      <div className="graph-filters">
        {["observed", "inferred", "git"].map((k) => (
          <label key={k}>
            <input
              type="checkbox"
              checked={enabled.includes(k)}
              onChange={() =>
                setEnabled((v) =>
                  v.includes(k) ? v.filter((x) => x !== k) : [...v, k],
                )
              }
            />
            <span className={`dot ${k}`} />
            {k === "observed"
              ? "Observed execution"
              : k === "inferred"
                ? "Inferred dependencies"
                : "Git & structure"}
          </label>
        ))}
      </div>
      <div className="graph-layout">
        <div className="graph-canvas" aria-label="Evidence graph">
          <ReactFlow
            nodes={nodes}
            edges={edges.map((e, i) => ({
              id: `edge-${graph.edges.indexOf(e)}`,
              source: e.source,
              target: e.target,
              label: e.relationship,
              markerEnd: { type: MarkerType.ArrowClosed },
              style: {
                stroke:
                  edgeKind(e.relationship) === "observed"
                    ? "#49d7b6"
                    : edgeKind(e.relationship) === "inferred"
                      ? "#b399f5"
                      : "#779cc8",
                strokeWidth: highlighted.has(
                  `${e.source}|${e.relationship}|${e.target}`,
                )
                  ? 3
                  : 1,
                strokeDasharray:
                  edgeKind(e.relationship) === "inferred" ? "5 4" : undefined,
              },
              labelStyle: { fill: "#bfc9d8", fontSize: 10 },
              labelBgStyle: { fill: "#141c28" },
            }))}
            onNodeClick={(_, n) => setSelected(n.id)}
            onEdgeClick={(_, e) => setSelected(e.id)}
            fitView
            minZoom={0.15}
            nodesDraggable={false}
            nodesConnectable={false}
            edgesReconnectable={false}
            colorMode="dark"
            style={{ background: "#0b111b" }}
          >
            <Background gap={24} color="#263143" />
            <Controls />
          </ReactFlow>
        </div>
        <aside className="inspector">
          <span className="eyebrow">INSPECTOR</span>
          {node ? (
            <>
              <h3>{node.labels.join(" / ")}</h3>
              <dl>
                <dt>Evidence ID</dt>
                <dd>{node.id}</dd>
                <dt>Revision</dt>
                <dd>{node.revision || "Not recorded on this node"}</dd>
                <dt>Source</dt>
                <dd>{node.path || "Not applicable"}</dd>
                <dt>Source lines</dt>
                <dd>
                  {node.start == null
                    ? "Not recorded"
                    : `${node.start}–${node.end ?? node.start}`}
                </dd>
                <dt>Function</dt>
                <dd>{node.function || "Not applicable"}</dd>
              </dl>
            </>
          ) : edge ? (
            <>
              <h3>{edge.relationship}</h3>
              <Badge value={edgeKind(edge.relationship)} />
              <dl>
                <dt>Source ID</dt>
                <dd>{edge.source}</dd>
                <dt>Target ID</dt>
                <dd>{edge.target}</dd>
                <dt>Role</dt>
                <dd>{edge.role || "Not recorded"}</dd>
              </dl>
            </>
          ) : (
            <p>
              Select a node or relationship to inspect its recorded identity.
              Bright borders mark the selected suspect’s evidence path.
            </p>
          )}
          <hr />
          <strong>Tier {suspect.tier}</strong>
          <p>{suspect.explanation}</p>
          <p className="mono">
            {suspect.path}:
            {suspect.changed_ranges.map((r) => r.join("–")).join(", ") ||
              "deleted / unavailable"}
          </p>
          <small>
            Test relationships and static calls are shown only when recorded by
            the backend.
          </small>
        </aside>
      </div>
      <details className="details">
        <summary>
          Accessible evidence list · {edges.length} visible relationships
        </summary>
        <div className="node-list">
          {graph.nodes.map((n) => (
            <button key={n.id} onClick={() => setSelected(n.id)}>
              {n.labels.join(" / ")} · {n.function || n.path || short(n.id)}
            </button>
          ))}
          {edges.map((e, i) => (
            <button
              key={i}
              onClick={() => setSelected(`edge-${graph.edges.indexOf(e)}`)}
            >
              {short(e.source)} → {e.relationship} → {short(e.target)}
            </button>
          ))}
        </div>
      </details>
      <Diff
        suspect={suspect}
        onSelect={() => setSelected(suspect.function_id || suspect.change_id)}
      />
    </>
  );
}
export function Diff({
  suspect,
  onSelect,
}: {
  suspect: Suspect;
  onSelect?: () => void;
}) {
  return (
    <section className="diff panel">
      <div className="panel-heading">
        <div>
          <span className="eyebrow">CANDIDATE PATCH</span>
          <h3>{suspect.path}</h3>
        </div>
        <span className="muted">Teal rail = executed changed line</span>
      </div>
      {suspect.patch ? (
        <div className="diff-scroll">
          <table>
            <tbody>
              {parseDiff(suspect.patch).map((l, i) => (
                <tr
                  key={i}
                  className={`${l.kind} ${l.next && suspect.covered_changed_lines.includes(l.next) ? "covered" : ""}`}
                >
                  <td>{l.old}</td>
                  <td>{l.next}</td>
                  <td>
                    {onSelect &&
                    ((l.next !== undefined &&
                      suspect.changed_ranges.some(
                        ([start, end]) => l.next! >= start && l.next! <= end,
                      )) ||
                      (l.old !== undefined &&
                        suspect.old_ranges.some(
                          ([start, end]) => l.old! >= start && l.old! <= end,
                        ))) ? (
                      <button
                        onClick={onSelect}
                        aria-label={`Inspect source line ${l.next ?? l.old ?? "header"}`}
                      >
                        <code>{l.text || " "}</code>
                      </button>
                    ) : (
                      <code className="diff-plain">{l.text || " "}</code>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <Empty title="Patch unavailable">
          The backend did not record a patch for this candidate.
        </Empty>
      )}
    </section>
  );
}
