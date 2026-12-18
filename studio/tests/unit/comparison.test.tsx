import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { health, mockApi, renderApp } from "./helpers";

// SYNTHETIC FIXTURE — NOT RESEARCH EVIDENCE. Shapes follow /api/v1/integrity/lab/*.
const LAZY = { timeout: 5000 };
const HOSTILE = "<img src=x onerror=alert(1)>";
const summary = (n: number, median: number, min: number, max: number) => ({ n, median, min, max });

const datasetRow = (id: string, population: string, units: number) => ({
  dataset_id: id, evidence_status: "empirical", evidence_label: null, data_kind: "empirical", dataset_version: "1.0.0",
  evidence_category: population.includes("agent") ? "exploratory_agent" : "scripted_automation", sessions: 5, valid: true,
  errors: [], warnings: [], grouping_keys: ["agent_configuration"], known_limitations: [], population,
  population_description: `${population} description`, independent_units: units,
  oracle_records: { research_records: 5, label_sources: [], available: true }, instrumentation_profile: "observation-compatible",
  coverage: {}, observation_modes: {}, backends: { docker: 5 }, environment_images: {}, collectors: {}, collection_mechanisms: {},
  timing_integrity: { continuous: 5 }, feature_contract: "1.0", provenance: {},
});

const feature = (kind: string, s: ReturnType<typeof summary>, units: number[]) => ({
  kind, available_sessions: s.n, missing: {}, over_sessions: s, per_unit_medians: units, independent_units_with_value: units.length,
  over_sessions_verified_continuous_clock: kind === "temporal" ? s : null,
});

const sequences = (traj: number) => ({
  observable_sessions: 5, unobservable_sessions: 0, repeated_requests: summary(5, 1, 0, 3), longest_identical_run: summary(5, 1, 1, 2),
  distinct_request_bigrams: summary(5, 4, 2, 9), client_error_responses: summary(5, 2, 0, 4), error_recoveries: summary(5, 1, 0, 3),
  progression_milestones: { "state:protected_view_reached": 2 }, distinct_trajectories: traj, trajectory_counts: { [HOSTILE]: 1 },
  distinct_trajectories_per_unit: [traj], first_request: { "GET /": 5 },
});

const verdict = (v: string, blocking: string[] = []) => ({
  analysis: "x", verdict: v, verdict_explanation: `${v} explanation`, instrumentation_compatible: true,
  dimensions: { schema_compatibility: { status: "match", blocking: true, explanation: "ok" } }, blocking, limitations: [],
});

const lab = (supported: boolean) => ({
  lab_version: "1.0", service_version: "1.3",
  datasets: {
    scripts: { ...datasetRow("scripts", "latency_matched_scripted_controls", 8), provenance: { collection_protocol: "protocol.md", challenges: [] } },
    agents: { ...datasetRow("agents", "exploratory_agent", 1), provenance: { collection_protocol: HOSTILE, challenges: [] } },
  },
  comparability: { descriptive: verdict(supported ? "experimentally_matched" : "not_suitable", supported ? [] : ["coverage"]),
                   inferential: verdict("not_suitable", ["statistical_comparability"]) },
  supported, unsupported_reason: supported ? null : "Not suitable. Blocking: coverage. Feature values are not shown for this selection.",
  groups: supported ? {
    scripts: { features: { request_count: feature("non_temporal", summary(40, 4, 3, 23), [4, 5]), median_inter_request_ms: feature("temporal", summary(40, 48000, 7000, 230000), [48000]) },
               sequences: sequences(6), clock: { continuous: 40 }, population: "latency_matched_scripted_controls", artifact: { dataset_id: "scripts", manifest: "t1/manifest.json", sessions: 40 } },
    agents: { features: { request_count: feature("non_temporal", summary(5, 11, 7, 14), [11]), median_inter_request_ms: { ...feature("temporal", summary(5, 55800, 19000, 83000), [55800]), over_sessions_verified_continuous_clock: summary(3, 30700, 20000, 41000) } },
              sequences: sequences(4), clock: { continuous: 3 }, population: "exploratory_agent", artifact: { dataset_id: "agents", manifest: "e1/manifest.json", sessions: 5 } },
  } : {},
  catalogue: [
    { name: "request_count", kind: "non_temporal", definition: "number of http_request events", unit: "requests", confounders: ["model capability"] },
    { name: "median_inter_request_ms", kind: "temporal", definition: "median gap", unit: "ms", confounders: ["model latency and hardware"] },
  ],
  interpretation: {
    observed: supported ? ["request_count over sessions — scripts: median 4; agents: median 11"] : [],
    supporting_artifacts: supported ? { scripts: { dataset_id: "scripts", manifest: "t1/manifest.json", sessions: 40 } } : {},
    limitations: ["Exploratory behavioural differences are not verified autonomous-agent detection."],
    not_justified: ["that any feature detects autonomous agents, or at what accuracy;"],
    additional_evidence_required: ["More agent configurations: 1 independent agent unit(s) selected."],
    verdicts: {},
  },
});

const routes = (supported: boolean) => ({
  "/api/v1/health": health,
  "/api/v1/integrity/datasets": [datasetRow("scripts", "latency_matched_scripted_controls", 8), datasetRow("agents", "exploratory_agent", 1)],
  "/api/v1/integrity/lab/compare": lab(supported),
});

describe("behavioral comparison lab", () => {
  it("emphasises the research workflow in the navigation", () => {
    mockApi(routes(true));
    renderApp("/integrity/comparison");
    const nav = screen.getByRole("navigation", { name: "Main" });
    for (const name of ["Integrity Overview", "Dataset Explorer", "Sessions", "Observation Diagnostics", "Behavioral Comparison", "Research Protocols"]) {
      expect(within(nav).getByRole("link", { name })).toBeInTheDocument();
    }
  });

  it("renders sections A–E from server-computed values, with units, confounders and limits", async () => {
    const calls = mockApi(routes(true));
    const { container } = renderApp("/integrity/comparison?datasets=scripts,agents");
    expect(await screen.findByRole("heading", { name: "A. Selected datasets" }, LAZY)).toBeInTheDocument();
    expect(screen.getAllByText("Latency-matched scripted controls (T1)").length).toBeGreaterThan(0);
    expect(screen.getByText("descriptive suitability")).toBeInTheDocument();
    expect(screen.getByText("experimentally matched")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "C. Feature comparison" })).toBeInTheDocument();
    expect(screen.getByText("11 [7–14] · n=5")).toBeInTheDocument();
    expect(screen.getByText("model capability")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("tab", { name: "Temporal" }));
    expect(screen.getByText("model latency and hardware")).toBeInTheDocument();
    expect(screen.getAllByText(/continuous clock only/).length).toBe(2);
    // Temporal values shown are the continuous-clock subset; clock-affected sessions are named, never pooled silently.
    expect(screen.getByText("30700 [20000–41000] · n=3")).toBeInTheDocument();
    expect(screen.getByText(/2 sessions with clock discontinuity or unverified clock excluded/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("tab", { name: "Sequences" }));
    expect(screen.getByText("Observable error recoveries")).toBeInTheDocument();
    expect(screen.getByText("Not justified by these data")).toBeInTheDocument();
    expect(screen.getByText(/More agent configurations/)).toBeInTheDocument();
    expect(screen.getByText("Exploratory differences are not detection")).toBeInTheDocument();
    expect(screen.getAllByText(HOSTILE).length).toBeGreaterThan(0);
    expect(container.querySelector("img")).toBeNull();
    expect(new Set(calls.map((c) => c.method))).toEqual(new Set(["GET"]));
  });

  it("explains an unsuitable selection and shows no feature values", async () => {
    mockApi(routes(false));
    renderApp("/integrity/comparison?datasets=scripts,agents");
    expect(await screen.findByText("This selection is not suitable for comparison", {}, LAZY)).toBeInTheDocument();
    expect(screen.getByText(/Blocking: coverage/)).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "C. Feature comparison" })).toBeNull();
    expect(screen.queryByRole("heading", { name: "D. Trajectory inspection" })).toBeNull();
    expect(screen.getByText("Nothing is described for an unsuitable selection.")).toBeInTheDocument();
  });

  it("aligns two recorded trajectories side by side with evidence references", async () => {
    const traj = (id: string, ds: string, reqs: string[]) => ({
      session_id: id, dataset_id: ds, population: ds === "agents" ? "exploratory_agent" : "latency_matched_scripted_controls",
      observable: true, completion_status: "incomplete", events: reqs.map((r, i) => ({ seq: i, event_type: "http_request", label: r, status: 200 })),
      event_types: ["http_request"], request_sequence: reqs, progression: [], repeated_requests: 0, longest_identical_run: 1,
    });
    mockApi({
      ...routes(true),
      "/api/v1/integrity/datasets/scripts/sessions": { dataset_id: "scripts", evidence_status: "scripted", total: 1, offset: 0, limit: 200, items: [] },
      "/api/v1/integrity/datasets/agents/sessions": { dataset_id: "agents", evidence_status: "empirical", total: 1, offset: 0, limit: 200, items: [] },
      "/api/v1/integrity/lab/trajectories": {
        lab_version: "1.0", a: traj("s1", "scripts", ["GET /", "GET /a"]), b: traj("s2", "agents", ["GET /", "GET /b"]),
        shared_event_types: ["http_request"], only_a_event_types: [], only_b_event_types: [],
        alignment: [{ op: "shared", a: ["GET /"], b: ["GET /"], a_index: 0, b_index: 0 }, { op: "divergent", a: ["GET /a"], b: ["GET /b"], a_index: 1, b_index: 1 }],
        interpretation: "An alignment shows where two recorded request sequences agree and differ. It implies no cause and is not evidence about the solver.",
      },
    });
    renderApp("/integrity/comparison?datasets=scripts,agents&a=scripts/s1&b=agents/s2");
    expect(await screen.findByText("divergent", {}, LAZY)).toBeInTheDocument();
    expect(screen.getByText(/is not evidence about the solver/)).toBeInTheDocument();
    const refs = screen.getAllByTitle("Evidence reference: open in Session Explorer");
    expect(refs[0]).toHaveAttribute("href", "/integrity/datasets/scripts/sessions?session=s1&event=0");
  });
});
