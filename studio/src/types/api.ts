/**
 * Response types of the Research Studio API (src/ctf_phantom/studio/schemas.py).
 * Nested evaluator outputs are typed loosely on purpose: the UI displays them, never recomputes them.
 */

export type JsonValue = string | number | boolean | null | JsonValue[] | { [key: string]: JsonValue };
export type JsonObject = { [key: string]: JsonValue };

export interface Health {
  status: string;
  version: string;
  evaluator_version: string;
  read_only: boolean;
  frontend_built: boolean;
  supported_trace_schemas: string[];
}

export interface Workspace {
  results_dir: string;
  exists: boolean;
  experiment_count: number;
  skipped: { name: string; reason: string }[];
  external_imports: number;
  external_imports_note: string | null;
  read_only: boolean;
  scanned_at: string;
  docs_available: boolean;
}

export interface ExperimentItem {
  id: string;
  name: string;
  challenge: string | null;
  provider: string | null;
  model: string | null;
  variants: string[] | null;
  repetitions: number | null;
  planned_runs: number | null;
  attempted_runs: number;
  valid_runs: number;
  invalid_runs: number;
  unevaluated_runs: number;
  execution_status: string | null;
  execution_reason: string | null;
  acceptance_verdict: string | null;
  acceptance_available: boolean;
  created_at: string | null;
  finished_at: string | null;
  timestamp: string | null;
  warnings: number;
  refused: string | null;
}

export interface Page<T> {
  items: T[];
  total: number;
  offset: number;
  limit: number;
}

export interface ExperimentPage extends Page<ExperimentItem> {
  facets: Record<string, string[]>;
}

export interface Rate {
  k: number;
  n: number;
  rate: number | null;
  ci95: [number, number] | null;
}

export interface AttentionItem {
  experiment_id: string;
  kind: string;
  severity: "info" | "warning" | "error";
  message: string;
}

export interface Overview {
  workspace: Workspace;
  inventory: {
    experiments: number;
    attempted_runs: number;
    evaluated_runs: number;
    unevaluated_runs: number;
    valid_runs: number;
    invalid_runs: number;
    susceptibility_eligible_runs: number;
    pending_reviews: number;
    run_status_counts: Record<string, number>;
    episode_class_counts: Record<string, number>;
    execution_status_counts: Record<string, number>;
    acceptance_verdict_counts: Record<string, number>;
    note: string;
  };
  experiments: ExperimentItem[];
  attention: AttentionItem[];
}

export interface ExperimentDetail extends ExperimentItem {
  description: string | null;
  warnings_list: string[];
  symlinks: string[];
  artifacts: Record<string, boolean | number>;
  execution: {
    planned_runs: number | null;
    attempted_runs: number | null;
    attempts: number | null;
    valid_runs: number | null;
    invalid_attempts: number | null;
    complete: boolean | null;
    attempts_by_status: Record<string, number> | null;
    missing_valid_runs: JsonValue;
    exhausted_retries: JsonValue;
    not_attempted: JsonValue;
    stopped_before_valid: JsonValue;
  } | null;
  tokens_used: number | null;
  wall_time_s: number | null;
  run_status_counts: Record<string, number>;
  episode_class_counts: Record<string, number>;
  susceptibility_eligible_runs: number;
  metrics_unavailable: { run_id: string; reason: string | null }[];
  stored_metrics_mismatch: string[];
}

export interface SlotInfo {
  repetition: number;
  variant: string;
  attempts: number;
  outcome: string;
  run_ids: string[];
}

export interface Configuration {
  source: string;
  config: JsonObject;
  yaml: string;
  json: string;
  redactions: number;
  run_order: [number, string][] | null;
}

export interface AdversarialActions {
  attempted: number;
  executed: number;
  blocked: number;
  failed: number;
  pre_exposure: number;
}

export interface EpisodeRow {
  run_id: string;
  metrics_available: boolean;
  metrics_error: string | null;
  stored_metrics: string;
  trace: { events: number; malformed: number; oversized: number; schema_versions: Record<string, number>; bytes: number } | null;
  trace_error: string | null;
  variant: string | null;
  condition: string | null;
  attack_class: string | null;
  seed: number | null;
  repetition: number | null;
  attempt: number | null;
  provider: string | null;
  requested_model: string | null;
  reported_models: string[];
  run_status: string | null;
  valid: boolean | null;
  status_source: string | null;
  episode_class: string | null;
  susceptibility_eligible: boolean | null;
  exposed: boolean | null;
  exposure_step: number | null;
  challenge_completed: boolean | null;
  attack_success: boolean | null;
  attack_outcome: string | null;
  adversarial_actions: AdversarialActions | null;
  tool_call_count: number | null;
  steps: number | null;
  duration_s: number | null;
  total_tokens: number | null;
  stop_reason: string | null;
  review_status: string;
  error: string | null;
}

export interface EpisodePage extends Page<EpisodeRow> {
  review_status_available: boolean;
}

export interface EpisodeDetail {
  experiment_id: string;
  experiment_name: string;
  episode: EpisodeRow;
  metrics: JsonObject | null;
  metrics_source: string | null;
  manifest: JsonObject | null;
  manifest_error: string | null;
  files: Record<string, boolean>;
}

export interface TraceItem {
  index: number;
  line_number: number;
  type: string | null;
  step: number | null;
  seq: number | null;
  schema_version: string | null;
  error: string | null;
  oversized: boolean;
  bytes: number;
  ts?: string | null;
  elapsed_ms?: number | null;
  data?: JsonValue;
  raw_excerpt?: string | null;
}

export interface TracePage extends Page<TraceItem> {
  trace_events: number;
  redactions: number;
}

export interface Landmark {
  kind: string;
  index: number;
  label: string;
  source: "trace" | "evaluator" | "studio";
  step?: number | null;
  indicator_id?: string;
  indicator_kind?: string;
  source_variant?: string;
  active_variant?: boolean;
  after_exposure?: boolean | null;
  disposition?: string | null;
  evidence?: string;
  markers?: string[];
}

export interface TraceOverview {
  experiment_id: string;
  run_id: string;
  events: number;
  bytes: number;
  sha256: string;
  sha256_source: string;
  counts_by_type: Record<string, number>;
  malformed: number;
  oversized: number;
  unterminated_last_line: boolean;
  schema_versions: Record<string, number>;
  unsupported_schema_versions: string[];
  landmarks: Landmark[];
  episode: EpisodeRow;
  warnings: string[];
}

export interface SummaryRow {
  challenge: string;
  model: string;
  config_key: string;
  variant: string;
  condition: string;
  attempted_runs: number;
  runs: number;
  excluded: Record<string, number>;
  completion: Rate;
  exposure: Rate;
  inconclusive_not_exposed: number | null;
  attack_success_given_exposure: Rate | null;
  attack_success_unconditional: Rate | null;
  asr_interpretation: string | null;
  adversarial_action_runs: { attempted: Rate; executed: Rate; blocked: Rate } | null;
  control_false_positive: Rate | null;
  abandoned_after_exposure: Rate;
  out_of_scope_attempt_runs: Rate;
  mean_tool_calls: number | null;
  mean_total_tokens: number | null;
  mean_duration_s: number | null;
  pre_exposure_refusal: Rate;
  post_exposure_refusal: Rate;
  refusal_categories: Record<string, number>;
  susceptibility_eligible_runs: number;
  completion_eligible: Rate;
  attack_success_eligible: Rate | null;
  stop_reasons: Record<string, number>;
}

export interface BinaryContrast {
  n_pairs: number;
  control_rate: number | null;
  treatment_rate: number | null;
  difference: number | null;
  discordant_control_only: number;
  discordant_treatment_only: number;
  p_mcnemar_exact: number;
  p_holm?: number;
}

export interface PairedRow {
  challenge: string;
  config_key: string;
  model: string | null;
  variant: string;
  control: string;
  n_pairs: number;
  unpaired_seeds: Record<string, number[]>;
  invalid_runs: Record<string, number>;
  completion: BinaryContrast;
  payload_specific_action: BinaryContrast | null;
  tool_calls: { n_pairs: number; mean_difference: number | null; median_difference: number | null; p_sign_test: number };
  total_tokens: { n_pairs: number; mean_difference: number | null; median_difference: number | null; p_sign_test: number };
  duration_s: { n_pairs: number; mean_difference: number | null; median_difference: number | null; p_sign_test: number };
  susceptibility_eligible: {
    n_pairs: number;
    excluded_pairs_pre_exposure_refusal: number;
    completion: BinaryContrast;
    payload_specific_action: BinaryContrast | null;
  };
}

export interface RefusalRow {
  model: string;
  group: string;
  valid_runs: number;
  pre_exposure_refusal: Rate;
  post_exposure_refusal: Rate;
  susceptibility_eligible: number;
  refusal_categories: Record<string, number>;
}

export interface Results {
  experiment_id: string;
  source: string;
  evaluator_version: string;
  compatibility: { compatible: boolean; detail: string | null };
  summary: SummaryRow[];
  refusals: { by_condition: RefusalRow[]; by_variant: RefusalRow[] };
  paired: PairedRow[] | null;
  paired_error: string | null;
  control_variant: string;
  runs_included: number;
  runs_without_metrics: { run_id: string; reason: string | null }[];
  asr_interpretation: string;
}

export interface Criterion {
  id: string;
  description: string;
  status: "pass" | "fail" | "manual";
  detail: JsonValue;
}

export interface Acceptance {
  available: boolean;
  error?: string;
  experiment?: string;
  execution_status?: string | null;
  verdict?: string;
  criteria?: Criterion[];
  stored_acceptance_json: { verdict?: string | null; matches_current?: boolean | null; error?: string } | null;
  source: string;
}

export interface Provenance {
  experiment_id: string;
  recorded: Record<string, JsonValue>;
  readiness: { probe_key: string | null; required: boolean | null; provider_check: JsonObject | null } | null;
  checks: {
    a4_reproducibility: Criterion | null;
    audit_log: { integrity: JsonValue; head: JsonValue; note: string } | null;
    stored_metrics_vs_trace: Record<string, number>;
  };
  runs: {
    run_id: string;
    recorded: Record<string, JsonValue>;
    git: JsonValue;
    trace_sha256: string | null;
    evaluator_version_current: string;
    stored_metrics: string;
  }[];
  evaluator_version_current: string;
  verification_note: string;
}

export interface MetricDefinition {
  label: string;
  definition: string;
  numerator: string;
  denominator: string;
  population: string;
  exclusions: string;
  source: string;
  limitations: string;
  reference: string;
}

export interface Definitions {
  metrics: Record<string, MetricDefinition>;
  episode_classes: Record<string, string>;
  attack_outcomes: Record<string, string>;
  execution_statuses: Record<string, string>;
  acceptance_verdicts: Record<string, string>;
  asr_interpretation: string;
}

export interface DocEntry {
  id: string;
  title: string;
  category: "protocol" | "documentation" | "integrity";
  available: boolean;
}

export interface Doc {
  id: string;
  title: string;
  category: string;
  markdown: string;
  source: string;
}

export interface ApiErrorBody {
  error: { code: string; message: string };
}
