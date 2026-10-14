import { act, renderHook, waitFor } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { useResource } from "../lib/use-resource";
it("polls real responses and preserves last evidence when a refresh fails", async () => {
  const load = vi
    .fn()
    .mockResolvedValueOnce({ state: "RUNNING" })
    .mockRejectedValueOnce(new Error("offline"))
    .mockResolvedValue({ state: "FINISHED" });
  const { result, unmount } = renderHook(() =>
    useResource<{ state: string }>("exp", load, 100),
  );
  await waitFor(() => expect(result.current.data?.state).toBe("RUNNING"));
  await waitFor(() => expect(result.current.error).toBe("offline"));
  expect(result.current.data?.state).toBe("RUNNING");
  await waitFor(() => expect(result.current.data?.state).toBe("FINISHED"));
  unmount();
});
it("ignores responses from a previously selected suspect", async () => {
  let resolve!: (v: string) => void;
  const first = new Promise<string>((r) => (resolve = r));
  const { result, rerender } = renderHook(
    ({ id }) =>
      useResource(id, () => (id === "a" ? first : Promise.resolve("b"))),
    { initialProps: { id: "a" } },
  );
  rerender({ id: "b" });
  await waitFor(() => expect(result.current.data).toBe("b"));
  await act(async () => resolve("a"));
  expect(result.current.data).toBe("b");
});
