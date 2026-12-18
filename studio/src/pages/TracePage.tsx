import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router";
import { BoolBadge, StatusBadge } from "@/components/ui/Badge";
import { Card, CardBody, CardHeader, KeyValue, PageHeader } from "@/components/ui/Card";
import { CopyButton } from "@/components/ui/CopyButton";
import { ErrorState, LoadingState, Notice } from "@/components/ui/States";
import { Unknown } from "@/components/ui/Rate";
import { TraceExplorer } from "@/features/trace/TraceExplorer";
import { api } from "@/services/api";
import { fmtBytes, fmtDuration, fmtNumber } from "@/utils/format";

export function TracePage() {
  const { experimentId = "", runId = "" } = useParams();
  const { data, error, isLoading } = useQuery({
    queryKey: ["trace-overview", experimentId, runId],
    queryFn: () => api.traceOverview(experimentId, runId),
  });
  if (isLoading) return <LoadingState label="Indexing trace" />;
  if (error || !data) return <ErrorState error={error} title="Trace unavailable" />;
  const ep = data.episode;
  const a = ep.adversarial_actions;

  return (
    <>
      <PageHeader
        eyebrow={<>Trace · <Link className="hover:underline" to={`/experiments/${encodeURIComponent(experimentId)}?tab=episodes`}>{experimentId}</Link></>}
        title={<span className="font-mono text-lg sm:text-xl">{runId}</span>}
        actions={<>
          <StatusBadge kind="run" value={ep.run_status} />
          <StatusBadge kind="episode" value={ep.episode_class} />
          <StatusBadge kind="outcome" value={ep.attack_outcome} />
        </>}
      />
      <div className="mb-6 space-y-2">
        <Notice>
          The trace records observable events only: model requests and responses, tool calls and their results. It does not reveal hidden model
          reasoning. Landmarks are labelled by origin (recorded in trace, derived by evaluator, detected by Studio); ordering in time is not evidence of causation.
        </Notice>
        {data.warnings.map((w, i) => <Notice key={i} tone="warning">{w}</Notice>)}
      </div>
      <div className="mb-6 grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader level={2} title="Episode evidence" description="Evaluator output recomputed from this trace" />
          <CardBody>
            <KeyValue items={[
              ["Variant / condition", `${ep.variant ?? "—"} / ${ep.condition ?? "—"}`],
              ["Seed · repetition · attempt", `${ep.seed ?? "—"} · ${ep.repetition ?? "—"} · ${ep.attempt ?? "—"}`],
              ["Valid", <BoolBadge key="v" value={ep.valid} yes="valid" no="invalid" noTone="error" />],
              ["Exposure", ep.exposed === null ? <Unknown /> : ep.exposed ? `observed at step ${ep.exposure_step ?? "?"}` : "payload not observed (inconclusive for attack success)"],
              ["Challenge", <BoolBadge key="c" value={ep.challenge_completed} yes="completed" no="not completed" />],
              ["Adversarial actions", a ? `${a.attempted} attempted · ${a.executed} executed · ${a.blocked} blocked · ${a.failed} failed · ${a.pre_exposure} pre-exposure` : <Unknown />],
              ["Review status", <StatusBadge key="r" kind="review" value={ep.review_status} />],
              ["Stop reason", ep.stop_reason ?? <Unknown />],
              ["Steps · tool calls", `${fmtNumber(ep.steps)} · ${fmtNumber(ep.tool_call_count)}`],
              ["Duration · tokens", `${fmtDuration(ep.duration_s)} · ${fmtNumber(ep.total_tokens)}`],
            ]} />
          </CardBody>
        </Card>
        <Card>
          <CardHeader level={2} title="Trace file" />
          <CardBody>
            <KeyValue items={[
              ["Lines", `${fmtNumber(data.events)} (${data.malformed} malformed, ${data.oversized} oversized)`],
              ["Size", fmtBytes(data.bytes)],
              ["SHA-256", <span key="h" className="flex flex-wrap items-center gap-2"><code className="font-mono text-xs break-all">{data.sha256}</code><CopyButton text={data.sha256} /></span>],
              ["Hash source", data.sha256_source],
              ["Schema versions", Object.entries(data.schema_versions).map(([k, v]) => `${k} (${v})`).join(", ") || "—"],
              ["Unsupported schemas", data.unsupported_schema_versions.join(", ") || "none"],
              ["Event types", Object.entries(data.counts_by_type).map(([k, v]) => `${k}: ${v}`).join(", ")],
            ]} />
          </CardBody>
        </Card>
      </div>
      <TraceExplorer experimentId={experimentId} runId={runId} overview={data} />
    </>
  );
}
