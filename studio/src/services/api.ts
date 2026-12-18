import type {
  Acceptance,
  ApiErrorBody,
  Configuration,
  Definitions,
  Doc,
  DocEntry,
  EpisodeDetail,
  EpisodePage,
  ExperimentDetail,
  ExperimentPage,
  Health,
  Overview,
  Provenance,
  Results,
  TraceOverview,
  TracePage,
  Workspace,
} from "@/types/api";
import type {
  CompareResult, DetectorEntry, EventEvidence, IntegrityDataset, IntegrityOverview, MaturityRow, SessionPage, SessionView,
  LabCompare,
  TrajectoryCompare,
} from "@/types/integrity";

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

const BASE = "/api/v1";

function isErrorBody(value: unknown): value is ApiErrorBody {
  if (typeof value !== "object" || value === null || !("error" in value)) return false;
  const error = (value as { error: unknown }).error;
  return typeof error === "object" && error !== null && "message" in error;
}

/** GET only: the API is read-only and the client never sends anything else. */
export async function getJson<T>(path: string, params?: Record<string, string | number | boolean | null | undefined>): Promise<T> {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(params ?? {})) {
    if (value !== undefined && value !== null && value !== "") query.set(key, String(value));
  }
  const url = `${BASE}${path}${query.size ? `?${query.toString()}` : ""}`;
  let response: Response;
  try {
    response = await fetch(url, { method: "GET", headers: { Accept: "application/json" }, credentials: "same-origin" });
  } catch {
    throw new ApiError(0, "backend_unavailable", "The Research Studio backend is not reachable. Is `ctf-phantom studio` running?");
  }
  const type = response.headers.get("content-type") ?? "";
  const body: unknown = type.includes("application/json") ? await response.json().catch(() => null) : null;
  if (!response.ok) {
    if (isErrorBody(body)) throw new ApiError(response.status, body.error.code, body.error.message);
    throw new ApiError(response.status, "http_error", `Request failed with HTTP ${response.status}`);
  }
  if (body === null) throw new ApiError(response.status, "invalid_response", "The backend returned a non-JSON response.");
  return body as T;
}

const enc = encodeURIComponent;

export const api = {
  health: () => getJson<Health>("/health"),
  workspace: () => getJson<Workspace>("/workspace"),
  overview: () => getJson<Overview>("/overview"),
  definitions: () => getJson<Definitions>("/definitions"),
  experiments: (params: Record<string, string | number | undefined>) => getJson<ExperimentPage>("/experiments", params),
  experiment: (id: string) => getJson<ExperimentDetail>(`/experiments/${enc(id)}`),
  configuration: (id: string) => getJson<Configuration>(`/experiments/${enc(id)}/configuration`),
  results: (id: string) => getJson<Results>(`/experiments/${enc(id)}/results`),
  acceptance: (id: string) => getJson<Acceptance>(`/experiments/${enc(id)}/acceptance`),
  provenance: (id: string) => getJson<Provenance>(`/experiments/${enc(id)}/provenance`),
  episodes: (id: string, params: Record<string, string | number | boolean | undefined> = {}) =>
    getJson<EpisodePage>(`/experiments/${enc(id)}/episodes`, { limit: 500, ...params }),
  episode: (id: string, runId: string) => getJson<EpisodeDetail>(`/experiments/${enc(id)}/episodes/${enc(runId)}`),
  traceOverview: (id: string, runId: string) =>
    getJson<TraceOverview>(`/experiments/${enc(id)}/episodes/${enc(runId)}/trace/overview`),
  trace: (id: string, runId: string, params: { offset: number; limit: number; types?: string; q?: string }) =>
    getJson<TracePage>(`/experiments/${enc(id)}/episodes/${enc(runId)}/trace`, params),
  documents: () => getJson<DocEntry[]>("/documents"),
  document: (docId: string) => getJson<Doc>(`/documents/${enc(docId)}`),
  // Integrity evidence (ordinary views only; research-mode views are not served by the Studio).
  integrityOverview: () => getJson<IntegrityOverview>("/integrity/overview"),
  integrityMaturity: () => getJson<MaturityRow[]>("/integrity/maturity"),
  integrityDatasets: () => getJson<IntegrityDataset[]>("/integrity/datasets"),
  integrityDetectors: () => getJson<DetectorEntry[]>("/integrity/detectors"),
  integritySessions: (datasetId: string, params: Record<string, string | number | undefined> = {}) =>
    getJson<SessionPage>(`/integrity/datasets/${enc(datasetId)}/sessions`, params),
  integritySession: (datasetId: string, sessionId: string) =>
    getJson<SessionView>(`/integrity/datasets/${enc(datasetId)}/sessions/${enc(sessionId)}`),
  integrityEvent: (datasetId: string, sessionId: string, seq: number) =>
    getJson<EventEvidence>(`/integrity/datasets/${enc(datasetId)}/sessions/${enc(sessionId)}/events/${seq}`),
  integrityCompare: (datasetIds: string[], analysis: string) =>
    getJson<CompareResult>("/integrity/compare", { datasets: datasetIds.join(","), analysis }),
  integrityLabCompare: (datasetIds: string[]) =>
    getJson<LabCompare>("/integrity/lab/compare", { datasets: datasetIds.join(",") }),
  integrityLabTrajectories: (a: [string, string], b: [string, string]) =>
    getJson<TrajectoryCompare>("/integrity/lab/trajectories", { a_dataset: a[0], a_session: a[1], b_dataset: b[0], b_session: b[1] }),
};
