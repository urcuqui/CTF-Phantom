/**
 * Integrity evidence API (`/api/v1/integrity/*`), served by EvidenceService.
 * Ordinary views only: no oracle labels are ever part of these responses.
 */

export type Counts = Record<string, number>;

export interface MaturityRow { stage: string; status: string; basis: string }

export interface PopulationDataset { dataset_id: string; sessions: number; independent_units: number | null }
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
