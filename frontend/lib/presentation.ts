import type { Graph, Suspect, Report } from "./types";
export const short = (id?: string | null) =>
  id ? id.slice(0, 8) : "Not recorded";
export const edgeKind = (relationship: string) =>
  ["STATIC_CALLS", "SAME_SOURCE"].includes(relationship)
    ? "inferred"
    : ["COVERS", "COVERS_FILE", "EXECUTES", "OBSERVED", "PRODUCED"].includes(
          relationship,
        )
      ? "observed"
      : "git";
export function pathEdges(suspect?: Suspect) {
  return new Set(
    suspect?.paths.flatMap((p) =>
      p.relationships.map((r, i) => `${p.nodes[i]}|${r}|${p.nodes[i + 1]}`),
    ) ?? [],
  );
}
export function filterEdges(graph: Graph, enabled: string[]) {
  return graph.edges.filter((e) => enabled.includes(edgeKind(e.relationship)));
}
export type DiffLine = {
  text: string;
  old?: number;
  next?: number;
  kind: string;
};
export function parseDiff(patch: string): DiffLine[] {
  let old = 0,
    next = 0,
    inside = false;
  return patch.split("\n").map((text) => {
    const hunk = /^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@/.exec(text);
    if (hunk) {
      old = +hunk[1];
      next = +hunk[2];
      inside = true;
      return { text, kind: "hunk" };
    }
    if (!inside || text.startsWith("\\") || !text)
      return { text, kind: "meta" };
    if (text.startsWith("+")) return { text, next: next++, kind: "added" };
    if (text.startsWith("-")) return { text, old: old++, kind: "removed" };
    return { text, old: old++, next: next++, kind: "context" };
  });
}
export function download(name: string, contents: string, type = "text/plain") {
  const url = URL.createObjectURL(new Blob([contents], { type }));
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
function fence(text: string) {
  const longest = Math.max(
    2,
    ...(text.match(/`+/g) ?? []).map((s) => s.length),
  );
  const delimiter = "`".repeat(longest + 1);
  return `${delimiter}\n${text}\n${delimiter}`;
}
export function markdownReport(report: Report): string {
  const e = report.experiment;
  return [
    `# CodeWitness verification ${e.id}`,
    `Status: ${e.status ?? e.state}`,
    e.reason,
    `Repository: ${e.request.repository_id}\n\nTest: ${e.request.test_id}\n\nGood: ${e.request.good}\n\nBad: ${e.request.bad}`,
    `## Ranking evidence\nTier ${e.candidate.tier}: ${e.candidate.explanation}`,
    fence(JSON.stringify(e.candidate.paths, null, 2)),
    `## Scope\n${e.scope}`,
    `## Patch\n${fence(e.patch)}`,
    ...report.runs.map(
      (r) =>
        `## Run ${r.id}\n${r.outcome}; exit ${r.exit_code}; ${r.duration_seconds.toFixed(3)}s; revision ${r.revision}\n\n${fence(JSON.stringify(r.command))}\n\n### stdout\n${fence(r.stdout)}\n\n### stderr\n${fence(r.stderr)}`,
    ),
    `## Reproduction\n${report.reproduction.join("\n\n")}`,
    `## Limitations\n${e.limitations.join("\n\n")}`,
  ].join("\n\n");
}
