import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { Diff, Evidence } from "../components/evidence";
import {
  filterEdges,
  parseDiff,
  pathEdges,
  markdownReport,
} from "../lib/presentation";
import type { Suspect, Graph, Report } from "../lib/types";
const suspect = {
  id: "s",
  function_id: "f",
  change_id: "c",
  path: "auth.py",
  patch: "@@ -3,2 +3,2 @@\n-    return True\n+    return False\n ",
  covered_changed_lines: [3],
  changed_ranges: [[3, 3]],
  old_ranges: [[3, 3]],
  paths: [{ nodes: ["r", "f"], relationships: ["COVERS"], kind: "observed" }],
} as Suspect;
it("keeps independent old/new diff line numbers", () => {
  expect(parseDiff(suspect.patch)).toEqual([
    { text: "@@ -3,2 +3,2 @@", kind: "hunk" },
    { text: "-    return True", old: 3, kind: "removed" },
    { text: "+    return False", next: 3, kind: "added" },
    { text: " ", old: 4, next: 4, kind: "context" },
  ]);
});
it("highlights only recorded executed changed lines and links selection", () => {
  const select = vi.fn();
  const { container } = render(<Diff suspect={suspect} onSelect={select} />);
  expect(container.querySelectorAll("tr.covered")).toHaveLength(1);
  fireEvent.click(
    screen.getAllByRole("button", { name: "Inspect source line 3" })[1],
  );
  expect(select).toHaveBeenCalledOnce();
  expect(
    screen.queryByRole("button", { name: "Inspect source line 4" }),
  ).not.toBeInTheDocument();
});
it("filters inferred relationships without inventing links", () => {
  const graph = {
    nodes: [],
    edges: [
      { source: "r", target: "f", relationship: "COVERS" },
      { source: "f", target: "g", relationship: "STATIC_CALLS" },
    ],
  } as Graph;
  expect(filterEdges(graph, ["observed"])).toEqual([graph.edges[0]]);
  expect([...pathEdges(suspect)]).toEqual(["r|COVERS|f"]);
});
it("exports actual report outcome, commands and limitations", () => {
  const report = {
    experiment: {
      id: "exp",
      state: "FINISHED",
      status: "INCONCLUSIVE",
      reason: "unstable baseline",
      request: {
        repository_id: "repo",
        test_id: "test_x.py",
        good: "good",
        bad: "bad",
      },
      candidate: { tier: 1, explanation: "covered", paths: [] },
      scope: "function",
      patch: "patch",
      limitations: ["No causal conclusion"],
    },
    runs: [],
    reproduction: ["pytest test_x.py"],
  } as unknown as Report;
  const md = markdownReport(report);
  expect(md).toContain("INCONCLUSIVE");
  expect(md).toContain("pytest test_x.py");
  expect(md).toContain("No causal conclusion");
  expect(md).not.toContain("VERIFIED");
});

it("reports an empty backend graph without inventing nodes", () => {
  render(<Evidence graph={{ nodes: [], edges: [] }} suspect={suspect} />);
  expect(screen.getByText("No evidence nodes available")).toBeVisible();
});
