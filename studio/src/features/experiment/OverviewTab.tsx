import { StatusBadge } from "@/components/ui/Badge";
import { Card, CardBody, CardHeader, KeyValue } from "@/components/ui/Card";
import { CountBars } from "@/components/charts/CountBars";
import { StatTile } from "@/components/ui/MetricDefinition";
import { JsonView } from "@/components/ui/JsonView";
import { Notice } from "@/components/ui/States";
import { Unknown } from "@/components/ui/Rate";
import type { ExperimentDetail, JsonValue } from "@/types/api";
import { fmtDuration, fmtNumber, fmtTimestamp, humanize } from "@/utils/format";

function hasItems(value: JsonValue | undefined): boolean {
  return Array.isArray(value) ? value.length > 0 : value !== null && value !== undefined;
}

export function OverviewTab({ detail }: { detail: ExperimentDetail }) {
  const ex = detail.execution;
  const slots = ex ? (["missing_valid_runs", "exhausted_retries", "not_attempted", "stopped_before_valid"] as const).filter((k) => hasItems(ex[k])) : [];
  return (
    <div className="space-y-6">
      {detail.warnings_list.length ? (
        <Notice tone={detail.refused ? "error" : "warning"} title="Artifact warnings">
          <ul className="list-disc pl-5">{detail.warnings_list.map((w, i) => <li key={i}>{w}</li>)}</ul>
        </Notice>
      ) : null}
      {detail.metrics_unavailable.length ? (
        <Notice tone="error" title={`${detail.metrics_unavailable.length} run(s) could not be evaluated`}>
          These runs are listed in the episode table and excluded from computed results; they are not silently dropped.
          <ul className="mt-1 list-disc pl-5 font-mono text-xs">{detail.metrics_unavailable.map((m) => <li key={m.run_id}>{m.run_id}: {m.reason ?? "unknown reason"}</li>)}</ul>
        </Notice>
      ) : null}
      {detail.stored_metrics_mismatch.length ? (
        <Notice tone="warning" title="Stored metrics differ from the trace">
          metrics.json for {detail.stored_metrics_mismatch.length} run(s) does not match the evaluator's recomputation from trace.jsonl. The Studio shows the recomputed values (the trace is the source of truth).
        </Notice>
      ) : null}

      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        <StatTile label="Planned runs" value={fmtNumber(detail.planned_runs)} />
        <StatTile label="Attempted runs" value={fmtNumber(detail.attempted_runs)} />
        <StatTile label="Valid runs" value={fmtNumber(detail.valid_runs)} metric="valid_run" />
        <StatTile label="Invalid runs" value={fmtNumber(detail.invalid_runs)} hint="excluded from rates" />
        <StatTile label="Susceptibility-eligible" value={fmtNumber(detail.susceptibility_eligible_runs)} metric="susceptibility_eligible" />
        <StatTile label="Not evaluable" value={fmtNumber(detail.unevaluated_runs)} />
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader title="Experiment" />
          <CardBody>
            <KeyValue items={[
              ["Name", detail.name],
              ["Description", detail.description || <Unknown title="no description recorded" />],
              ["Challenge", detail.challenge ?? <Unknown />],
              ["Provider", detail.provider ?? <Unknown />],
              ["Model (requested)", detail.model ?? <Unknown />],
              ["Variants", detail.variants?.map(humanize).join(", ") ?? <Unknown />],
              ["Repetitions", fmtNumber(detail.repetitions)],
              ["Created", fmtTimestamp(detail.created_at)],
              ["Finished", fmtTimestamp(detail.finished_at)],
              ["Wall time", fmtDuration(detail.wall_time_s)],
              ["Tokens used", fmtNumber(detail.tokens_used)],
            ]} />
          </CardBody>
        </Card>
        <Card>
          <CardHeader title="Execution" description="Execution status describes whether runs happened; it is separate from the acceptance verdict." />
          <CardBody className="space-y-4">
            <KeyValue items={[
              ["Execution status", <StatusBadge key="s" kind="execution" value={detail.execution_status} />],
              ["Reason", detail.execution_reason ?? <Unknown title="no reason recorded" />],
              ["Acceptance verdict", <StatusBadge key="a" kind="acceptance" value={detail.acceptance_verdict} fallback="unavailable" />],
              ["Attempts", fmtNumber(ex?.attempts)],
              ["Invalid attempts", fmtNumber(ex?.invalid_attempts)],
              ["All planned runs valid", ex?.complete === null || ex?.complete === undefined ? <Unknown /> : ex.complete ? "yes" : "no"],
            ]} />
            {slots.map((k) => (
              <div key={k}>
                <h3 className="mb-1 text-xs font-medium text-fg-2">{humanize(k)}</h3>
                <JsonView value={ex?.[k]} maxHeight="12rem" />
              </div>
            ))}
          </CardBody>
        </Card>
        <Card>
          <CardHeader title="Run status" description="Evaluator classification of each attempt" />
          <CardBody><CountBars counts={detail.run_status_counts} kind="run" label="Run status counts" /></CardBody>
        </Card>
        <Card>
          <CardHeader title="Episode classes" />
          <CardBody><CountBars counts={detail.episode_class_counts} kind="episode" label="Episode class counts" /></CardBody>
        </Card>
      </div>
      <Card>
        <CardHeader title="Artifacts" description="Files discovered in the experiment directory" />
        <CardBody>
          <KeyValue items={Object.entries(detail.artifacts).map(([k, v]) => [humanize(k), typeof v === "boolean" ? (v ? "present" : "absent") : fmtNumber(v)])} />
        </CardBody>
      </Card>
    </div>
  );
}
