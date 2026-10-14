import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import recorded from "../../docs/phase4-example.json";
import type { Report } from "../lib/types";
import { Verification } from "../components/verification";
import { api } from "../lib/api";
it("renders outcomes from a previously recorded real report", () => {
  render(
    <Verification
      report={recorded as unknown as Report}
      onUpdate={() => {}}
      reportView
    />,
  );
  expect(screen.getByText("VERIFIED")).toBeVisible();
  expect(screen.getByRole("button", { name: "Export JSON" })).toBeVisible();
  expect(
    screen.queryByRole("button", { name: "Cancel experiment" }),
  ).not.toBeInTheDocument();
  expect(screen.getAllByText("PASSED").length).toBeGreaterThan(0);
});
it("requests cancellation and waits for server-owned state", async () => {
  const report = {
    ...recorded,
    experiment: { ...recorded.experiment, state: "RUNNING", status: null },
  } as unknown as Report;
  const cancel = vi
    .spyOn(api, "cancel")
    .mockResolvedValue({ ...report.experiment, cancel_requested: true });
  const update = vi.fn();
  render(<Verification report={report} onUpdate={update} />);
  fireEvent.click(screen.getByRole("button", { name: "Cancel experiment" }));
  await waitFor(() => expect(update).toHaveBeenCalledOnce());
  expect(cancel).toHaveBeenCalledWith(report.experiment.id);
  expect(screen.getByText("RUNNING")).toBeVisible();
  expect(screen.queryByText("VERIFIED")).not.toBeInTheDocument();
});
