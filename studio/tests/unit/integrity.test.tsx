import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { health, mockApi, renderApp } from "./helpers";

// SYNTHETIC FIXTURE — NOT RESEARCH EVIDENCE. Shapes follow /api/v1/integrity/*.
const LAZY = { timeout: 5000 };
const HOSTILE = "<img src=x onerror=alert(1)>";

const population = (rows: { dataset_id: string; sessions: number; independent_units: number | null }[]) =>
  ({ available: rows.some((r) => r.sessions > 0), datasets: rows, largest_dataset_units: Math.max(0, ...rows.map((r) => r.independent_units ?? 0)) });

const overview = {
  service_version: "1.2", roots_configured: 1, levels: ["pending", "implemented", "software-tested", "experimentally evaluated", "empirically validated", "blocked"],
  maturity: [{ stage: "I3 agent detection", status: "pending", basis: "both baseline detectors abstain" }],
  datasets: 2,
  populations: {
    scripted_automation: population([{ dataset_id: "scripts", sessions: 40, independent_units: 8 }]),
    exploratory_agent: population([{ dataset_id: "agents", sessions: 5, independent_units: 1 }]),
    human_participant: population([]),
  },
  population_note: "Counts are per dataset and are not summed.",
  comparisons: [{ datasets: ["scripts", "agents"], verdict: "experimentally_matched", instrumentation_compatible: true, dimensions: { timing_integrity: "affected" } }],
  detectors: { registered: 2, validated: 0 }, mitigation: { status: "pending", basis: "design records only" },
  statements: ["No human participant sessions have been collected."],
};

const dataset = (id: string, over: Record<string, unknown> = {}) => ({
  dataset_id: id, evidence_status: "scripted", evidence_label: HOSTILE, data_kind: "empirical", dataset_version: "1.0.0",
  evidence_category: "scripted_automation", sessions: 3, valid: true, errors: [], warnings: [], grouping_keys: ["agent_configuration"],
  known_limitations: ["local backend"], independent_units: 2, oracle_records: { research_records: 3, label_sources: ["scripted_control"], available: true },
  instrumentation_profile: "observation-compatible (collector 2.0, every category captured)",
  coverage: { access_log: { captured: 3 } }, observation_modes: { observation_only: 3 }, backends: { docker: 3 },
  environment_images: { "challenge=sha256:aaaa": 3 }, collectors: { "phantom_001.observation 2.0": 3 }, collection_mechanisms: { runner_trace: 3 },
  timing_integrity: { continuous: 3 }, feature_contract: "1.0", provenance: { collection_protocol: "protocol.md" }, ...over,
});

const compare = (analysis: string) => ({
  analysis, verdict: analysis === "inferential" ? "not_suitable" : "experimentally_matched",
  verdict_explanation: "Matched on every recorded condition.", instrumentation_compatible: true,
  dimensions: {
    schema_compatibility: { status: "match", blocking: true, explanation: "Schemas agree." },
    timing_integrity: { status: "affected", blocking: false, explanation: "Host sleep inflates temporal features.", notes: ["2 sessions affected"] },
  },
  blocking: analysis === "inferential" ? ["statistical_comparability"] : [], limitations: ["one independent unit"],
  interpretation: "A favourable verdict is a precondition, not evidence.",
  datasets: { scripts: { evidence_status: "scripted", evidence_category: "scripted_automation", sessions: 40, independent_units: 8 },
              agents: { evidence_status: "empirical", evidence_category: "exploratory_agent", sessions: 5, independent_units: 1 } },
});

const session = {
  session_id: "ses_1", challenge_id: "phantom_001", evidence_status: "scripted", evidence_label: null, observation_source: "collector",
  observation_mode: "observation_only", completion_status: "incomplete", data_completeness: "complete", missing_observations: [],
  coverage: { access_log: "captured" }, coverage_declared: true, collection: { environment_backend: "docker", clock_discontinuity_s: 592.2 },
  provenance: [], event_types: ["http_request"], feature_contract: "1.0", detector_view_schema: "2.0", timing: "relative offsets only",
  observations: [{ seq: 0, event_type: "http_request", source: "challenge_application", t_offset_ms: 0, metadata: { method: "GET", path: HOSTILE }, provenance: null }],
  annotations: [],
  features: [{ name: "request_count", value: 1, missing_reason: null, kind: "non_temporal" },
             { name: "median_inter_request_ms", value: null, missing_reason: "fewer_than_two_requests", kind: "temporal" }],
};

describe("integrity views", () => {
  it("adds an integrity section to the navigation", () => {
    mockApi({ "/api/v1/health": health, "/api/v1/integrity/overview": overview });
    renderApp("/integrity");
    const nav = screen.getByRole("navigation", { name: "Main" });
    for (const name of ["Integrity Overview", "Dataset Explorer", "Observation Diagnostics"]) {
      expect(within(nav).getByRole("link", { name })).toBeInTheDocument();
    }
  });

  it("shows maturity, per-dataset populations and comparability without claims", async () => {
    mockApi({ "/api/v1/health": health, "/api/v1/integrity/overview": overview });
    renderApp("/integrity");
    expect(await screen.findByRole("heading", { name: "Integrity Research Overview" }, LAZY)).toBeInTheDocument();
    expect(screen.getByText("Research evidence, not detection results")).toBeInTheDocument();
    expect(screen.getByText("I3 agent detection")).toBeInTheDocument();
    expect(screen.getByText("40 sessions · 8 units")).toBeInTheDocument();
    expect(screen.getByText("experimentally matched")).toBeInTheDocument();
    expect(screen.getByText("Human participant").parentElement).toHaveTextContent("unavailable");
  });

  it("renders dataset values as inert text", async () => {
    mockApi({ "/api/v1/health": health, "/api/v1/integrity/datasets": [dataset("scripts"), dataset("agents")] });
    const { container } = renderApp("/integrity/datasets");
    expect(await screen.findByRole("heading", { name: "Dataset Explorer" }, LAZY)).toBeInTheDocument();
    expect(screen.getAllByText(HOSTILE).length).toBe(2);
    expect(container.querySelector("img")).toBeNull();
    expect(screen.getAllByText("3 (research mode only; not shown)").length).toBe(2);
    const compareButton = screen.getByRole("button", { name: /Compare/ });
    expect(compareButton).toBeDisabled();
    await userEvent.click(screen.getByLabelText("Select scripts for comparison"));
    await userEvent.click(screen.getByLabelText("Select agents for comparison"));
    expect(compareButton).toBeEnabled();
  });

  it("explains a comparison per dimension and per analysis", async () => {
    const calls = mockApi({
      "/api/v1/health": health, "/api/v1/integrity/datasets": [dataset("scripts"), dataset("agents")],
      "/api/v1/integrity/compare": (url: URL) => ({ status: 200, body: compare(url.searchParams.get("analysis") ?? "descriptive") }),
    });
    renderApp("/integrity/diagnostics?datasets=scripts,agents&analysis=inferential");
    expect(await screen.findByText("not suitable", {}, LAZY)).toBeInTheDocument();
    expect(screen.getByText("timing integrity")).toBeInTheDocument();
    expect(screen.getByText("2 sessions affected")).toBeInTheDocument();
    expect(screen.getByText("one independent unit")).toBeInTheDocument();
    expect(calls.some((c) => c.url.includes("analysis=inferential"))).toBe(true);
    expect(new Set(calls.map((c) => c.method))).toEqual(new Set(["GET"]));
  });

  it("inspects a session: observations, features and host clock state", async () => {
    mockApi({
      "/api/v1/health": health,
      "/api/v1/integrity/datasets/scripts/sessions": { dataset_id: "scripts", evidence_status: "scripted", total: 1, offset: 0, limit: 50,
        items: [{ session_id: "ses_1", events: 1, data_completeness: "complete", completion_status: "incomplete", observation_mode: "observation_only", observation_source: "c", missing: [] }] },
      "/api/v1/integrity/datasets/scripts/sessions/ses_1": session,
    });
    const { container } = renderApp("/integrity/datasets/scripts/sessions?session=ses_1");
    expect(await screen.findByText("discontinuity of 592.2 s (temporal features affected)", {}, LAZY)).toBeInTheDocument();
    expect(screen.getByText("missing: fewer_than_two_requests")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Inspect event 0" })).toBeInTheDocument();
    expect(container.querySelector("img")).toBeNull();
  });
});
