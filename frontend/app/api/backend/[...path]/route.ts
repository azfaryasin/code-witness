import { NextRequest } from "next/server";
export const runtime = "nodejs";
export const dynamic = "force-dynamic";
async function proxy(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> },
) {
  if (
    request.method === "POST" &&
    request.headers.get("origin") &&
    request.headers.get("origin") !==
      `${request.nextUrl.protocol}//${request.headers.get("host")}`
  )
    return Response.json(
      { detail: "Cross-origin mutations are not allowed" },
      { status: 403 },
    );
  const { path } = await context.params;
  if (path.some((p) => !/^[a-zA-Z0-9_-]+$/.test(p)))
    return Response.json({ detail: "Invalid API path" }, { status: 400 });
  const origin = process.env.CODEWITNESS_API_URL || "http://127.0.0.1:8000";
  const url = new URL("/api/v1/" + path.join("/"), origin);
  url.search = request.nextUrl.search;
  try {
    const result = await fetch(url, {
      method: request.method,
      headers: { "Content-Type": "application/json" },
      body: request.method === "GET" ? undefined : await request.text(),
      cache: "no-store",
      signal: AbortSignal.timeout(240_000),
    });
    return new Response(result.body, {
      status: result.status,
      headers: {
        "Content-Type":
          result.headers.get("content-type") || "application/json",
        "Cache-Control": "no-store",
      },
    });
  } catch {
    return Response.json(
      {
        detail:
          "CodeWitness backend is unreachable. Check the API service and FalkorDB.",
      },
      { status: 502 },
    );
  }
}
export const GET = proxy;
export const POST = proxy;
