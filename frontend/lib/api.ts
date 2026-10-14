import type {
  Repository,
  Commit,
  Catalog,
  History,
  Investigation,
  InvestigationInput,
  Graph,
  Run,
  Experiment,
  Report,
} from "./types";
export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
  ) {
    super(message);
    this.name = "ApiError";
  }
}
export async function request<T>(path: string, body?: unknown): Promise<T> {
  let response: Response;
  try {
    response = await fetch("/api/backend/" + path, {
      method: body === undefined ? "GET" : "POST",
      headers: { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
      cache: "no-store",
    });
  } catch {
    throw new ApiError(
      "Cannot reach the dashboard API. Check your connection and retry.",
      0,
    );
  }
  const value: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const detail =
      value && typeof value === "object" && "detail" in value
        ? value.detail
        : undefined;
    throw new ApiError(
      typeof detail === "string"
        ? detail
        : `Request failed (${response.status}). Check the supplied inputs and service logs.`,
      response.status,
    );
  }
  if (value === null)
    throw new ApiError(
      "The backend returned an unreadable response.",
      response.status,
    );
  return value as T;
}
export const api = {
  health: () => request<{ status: string }>("health"),
  repositories: () => request<Repository[]>("repositories"),
  register: (path: string) =>
    request<{ id: string; path: string }>("repositories", { path }),
  commits: (id: string) => request<Commit[]>(`repositories/${id}/history`),
  tests: (id: string, sha: string) =>
    request<Catalog>(
      `repositories/${id}/tests?revision=${encodeURIComponent(sha)}`,
    ),
  history: (id: string) =>
    request<History[]>(`repositories/${id}/investigations`),
  investigate: (input: InvestigationInput) =>
    request<Investigation>("investigations", input),
  investigation: (id: string) => request<Investigation>(`investigations/${id}`),
  evidence: (id: string, suspect: string) =>
    request<Graph>(`investigations/${id}/suspects/${suspect}/evidence`),
  run: (id: string) => request<Run>(`test-runs/${id}`),
  experiments: (id: string) =>
    request<Experiment[]>(`investigations/${id}/experiments`),
  verify: (id: string, suspect: string, repeats: number) =>
    request<Experiment>(`investigations/${id}/verify`, {
      suspect_id: suspect,
      repeats,
      timeout_seconds: 10,
      reapply: true,
    }),
  report: (id: string) => request<Report>(`experiments/${id}/report`),
  cancel: (id: string) => request<Experiment>(`experiments/${id}/cancel`, {}),
};
