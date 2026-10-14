import { expect, it, vi } from "vitest";
import { request } from "../lib/api";
it("preserves backend error and status", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ detail: "Evidence graph unavailable" }), {
        status: 503,
      }),
    ),
  );
  await expect(request("health")).rejects.toMatchObject({
    message: "Evidence graph unavailable",
    status: 503,
  });
});
it("reports unavailable transport without substituting data", async () => {
  vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("offline")));
  await expect(request("repositories")).rejects.toMatchObject({ status: 0 });
});
it("sends the actual investigation payload", async () => {
  const fetch = vi.fn().mockResolvedValue(new Response('{"id":"recorded"}'));
  vi.stubGlobal("fetch", fetch);
  expect(
    await request("investigations", { test_id: "test_auth.py::test_session" }),
  ).toEqual({ id: "recorded" });
  expect(fetch).toHaveBeenCalledWith(
    "/api/backend/investigations",
    expect.objectContaining({
      method: "POST",
      body: '{"test_id":"test_auth.py::test_session"}',
    }),
  );
});
