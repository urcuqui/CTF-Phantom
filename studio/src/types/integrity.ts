/**
 * Integrity evidence API (`/api/v1/integrity/*`), served by EvidenceService.
 * Ordinary views only: no oracle labels are ever part of these responses.
 */

export type Counts = Record<string, number>;

export interface MaturityRow { stage: string; status: string; basis: string }

export interface PopulationDataset { dataset_id: string; sessions: number; independent_units: number | null; population?: string }
export interface Population { available: boolean; datasets: PopulationDataset[]; largest_dataset_units: number }

export interface OverviewComparison {
  datasets: string[];
  verdict: string;
  instrumentation_compatible: boolean;
  dimensions: Record<string, string>;
}

export interface IntegrityOverview {
  service_version: string;
  roots_configured: number;
  levels: string[];
  maturity: MaturityRow[];
  datasets: number;
  populations: Record<string, Population>;
  population_note: string;
  comparisons: OverviewComparison[];
  detectors: { registered: number; validated: number };
  mitigation: { status: string; basis: string };
  statements: string[];
}

export interface IntegrityDataset {
  dataset_id: string;
  evidence_status: string;
  evidence_label: string | null;
  data_kind: string | null;
  dataset_version: string | null;
  evidence_category: string | null;
  sessions: number;
  valid: boolean;
  errors: string[];
  warnings: string[];
  grouping_keys: string[];
  known_limitations: string[];
  population?: string;
  population_description?: string;
  independent_units: number | null;
  oracle_records: { research_records: number; label_sources: string[]; available: boolean };
  instrumentation_profile: string;
  coverage: Record<string, Counts>;
  observation_modes: Counts;
  backends: Counts;
  environment_images: Counts;
  collectors: Counts;
  collection_mechanisms: Counts;
  timing_integrity: Counts;
  feature_contract: string | null;
  provenance: { collection_protocol?: string | null; challenges?: unknown[] } & Record<string, unknown>;
}

export interface SessionRow {
  session_id: string;
  events: number;
  data_completeness: string;
  completion_status: string;
  observation_mode: string;
  observation_source: string | null;
  missing: string[];
}

export interface SessionPage {
  dataset_id: string;
  evidence_status: string;
  total: number;
  offset: number;
  limit: number;
  items: SessionRow[];
}

export interface ObservedEvent {
  seq: number;
  event_type: string;
  source: string;
  t_offset_ms: number | null;
  metadata: Record<string, unknown>;
  provenance: unknown;
}

export interface SessionFeature { name: string; value: number | boolean | null; missing_reason: string | null; kind: string }

export interface SessionView {
  session_id: string;
  challenge_id: string;
  evidence_status: string;
  evidence_label: string | null;
  observation_source: string | null;
  observation_mode: string;
  completion_status: string;
  data_completeness: string;
  missing_observations: unknown[];
  coverage: Record<string, string>;
  coverage_declared: boolean;
  collection: Record<string, unknown> | null;
  provenance: unknown[];
  observations: ObservedEvent[];
  annotations: ObservedEvent[];
  event_types: string[];
  features: SessionFeature[];
  feature_contract: string;
  detector_view_schema: string;
  timing: string;
}

export interface EventEvidence {
  session_id: string;
  seq: number;
  event_type: string;
  source: string;
  metadata: Record<string, unknown>;
  provenance: unknown;
  derived_events: number[];
  note: string;
}

export interface Dimension {
  status: string;
  blocking: boolean;
  explanation: string;
  notes?: string[];
  differences?: unknown[];
  unverified_fields?: string[];
  [key: string]: unknown;
}

export interface CompareResult {
  analysis: string;
  verdict: string;
  verdict_explanation: string;
  instrumentation_compatible: boolean;
  dimensions: Record<string, Dimension>;
  blocking: string[];
  limitations: string[];
  interpretation: string;
  datasets: Record<string, {
    evidence_status: string;
    evidence_category: string;
    sessions: number;
    independent_units: number | null;
    data_completeness?: Counts;
    [key: string]: unknown;
  }>;
}

export interface DetectorEntry {
  detector_id: string;
  version: string;
  validation_status: string;
  score_semantics: string;
  output_semantics: string;
  required_observations: string[];
  limitations: string[];
}

/* ---- Behavioural Comparison Lab (`/integrity/lab/*`): every number is computed server-side. ---- */

export interface Summary { n: number; median: number | null; min: number | null; max: number | null }

export interface LabFeature {
  kind: string;
  available_sessions: number;
  missing: Counts;
  over_sessions: Summary;
  per_unit_medians: number[];
  independent_units_with_value: number;
  over_sessions_verified_continuous_clock: Summary | null;
}

export interface LabSequences {
  observable_sessions: number;
  unobservable_sessions: number;
  repeated_requests: Summary;
  longest_identical_run: Summary;
  distinct_request_bigrams: Summary;
  client_error_responses: Summary;
  error_recoveries: Summary;
  progression_milestones: Counts;
  distinct_trajectories: number;
  trajectory_counts: Counts;
  distinct_trajectories_per_unit: number[];
  first_request: Counts;
}

export interface LabGroup {
  features: Record<string, LabFeature>;
  sequences: LabSequences;
  clock: Counts;
  population: string;
  artifact: { dataset_id: string; manifest: string; sessions: number };
}

export interface LabDataset {
  population: string;
  population_description: string;
  dataset_version: string | null;
  evidence_status: string;
  sessions: number;
  independent_units: number | null;
  instrumentation_profile: string;
  coverage: Record<string, Counts>;
  backends: Counts;
  environment_images: Counts;
  timing_integrity: Counts;
  feature_contract: string;
  provenance: { collection_protocol?: string | null; challenges?: { challenge_id: string; challenge_hash: string; variants: string[] }[] };
}

export interface CatalogueEntry { name: string; kind: string; definition: string; unit: string; confounders: string[] }

export interface LabInterpretation {
  observed: string[];
  supporting_artifacts: Record<string, { dataset_id: string; manifest: string; sessions: number }>;
  limitations: string[];
  not_justified: string[];
  additional_evidence_required: string[];
  verdicts: Record<string, string>;
}

export interface LabCompare {
  lab_version: string;
  service_version: string;
  datasets: Record<string, LabDataset>;
  comparability: Record<"descriptive" | "inferential", CompareResult>;
  supported: boolean;
  unsupported_reason: string | null;
  groups: Record<string, LabGroup>;
  catalogue: CatalogueEntry[];
  interpretation: LabInterpretation;
}

export interface TrajectoryEvent { seq: number; event_type: string; label: string; status: number | null }

export interface Trajectory {
  session_id: string;
  dataset_id: string;
  population: string;
  observable: boolean;
  completion_status: string;
  events: TrajectoryEvent[];
  event_types: string[];
  request_sequence: string[];
  progression: string[];
  repeated_requests: number | null;
  longest_identical_run: number | null;
}

export interface AlignmentOp { op: "shared" | "divergent" | "only_a" | "only_b"; a: string[]; b: string[]; a_index: number; b_index: number }

export interface TrajectoryCompare {
  lab_version: string;
  a: Trajectory;
  b: Trajectory;
  shared_event_types: string[];
  only_a_event_types: string[];
  only_b_event_types: string[];
  alignment: AlignmentOp[];
  interpretation: string;
}
