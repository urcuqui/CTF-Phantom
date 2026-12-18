import { useQuery } from "@tanstack/react-query";
import { StatusBadge } from "@/components/ui/Badge";
import { Card, CardBody, CardHeader, KeyValue } from "@/components/ui/Card";
import { CopyButton } from "@/components/ui/CopyButton";
import { JsonView } from "@/components/ui/JsonView";
import { Unknown } from "@/components/ui/Rate";
import { ErrorState, LoadingState, Notice } from "@/components/ui/States";
import { api } from "@/services/api";
import type { JsonValue } from "@/types/api";
import { humanize, jsonText } from "@/utils/format";

function Value({ value }: { value: JsonValue | undefined }) {
  if (value === null || value === undefined) return <Unknown title="not recorded" />;
  if (typeof value === "object") return <JsonView value={value} maxHeight="14rem" />;
  return <span className="font-mono text-xs break-all">{jsonText(value)}</span>;
}

export function ProvenanceTab({ id }: { id: string }) {
  const { data, error, isLoading } = useQuery({ queryKey: ["provenance", id], queryFn: () => api.provenance(id) });
  if (isLoading) return <LoadingState />;
  if (error || !data) return <ErrorState error={error} title="Provenance unavailable" />;
  const audit = data.checks.audit_log;
  return (
    <div className="space-y-6">
      <Notice title="Recorded vs. verified">{data.verification_note}</Notice>
      <Card>
        <CardHeader title="Recorded at launch" description="Values as written by the runner in experiment.json" />
        <CardBody><KeyValue items={Object.entries(data.recorded).map(([k, v]) => [humanize(k), <Value key={k} value={v} />])} /></CardBody>
      </Card>
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader title="Checks performed by the Studio" />
          <CardBody>
            <KeyValue items={[
              ["A4 reproducibility", data.checks.a4_reproducibility ? <StatusBadge key="a4" kind="criterion" value={data.checks.a4_reproducibility.status} /> : <Unknown title="acceptance unavailable" />],
              ["Audit log integrity", audit ? <span key="al">{jsonText(audit.integrity)}<span className="block text-xs text-fg-2">{audit.note}</span></span> : <Unknown title="no audit log" />],
              ["Stored metrics vs trace", Object.entries(data.checks.stored_metrics_vs_trace).map(([k, v]) => `${v} ${k}`).join(", ") || "none"],
              ["Evaluator (current)", data.evaluator_version_current],
            ]} />
          </CardBody>
        </Card>
        <Card>
          <CardHeader title="Provider readiness" />
          <CardBody>
            {data.readiness ? (
              <KeyValue items={[
                ["Probe key", data.readiness.probe_key ?? <Unknown />],
                ["Required", data.readiness.required === null ? <Unknown /> : data.readiness.required ? "yes" : "no"],
                ["Check", <Value key="c" value={data.readiness.provider_check} />],
              ]} />
            ) : <p className="text-sm text-fg-2">No readiness record.</p>}
          </CardBody>
        </Card>
      </div>
      <Card>
        <CardHeader title="Per-run provenance" description="trace SHA-256 is computed by the Studio from the trace file as read now." />
        <div className="relative overflow-x-auto">
          <table className="w-full text-sm">
            <caption className="sr-only">Per-run provenance</caption>
            <thead className="bg-elevated text-left text-xs text-fg-2">
              <tr>{["Run", "Trace SHA-256", "metrics.json", "Recorded hashes"].map((x) => <th key={x} scope="col" className="border-b border-line px-3 py-2 font-medium">{x}</th>)}</tr>
            </thead>
            <tbody>
              {data.runs.map((r) => (
                <tr key={r.run_id} className="border-b border-line align-top last:border-b-0">
                  <td className="px-3 py-2 font-mono text-xs">{r.run_id}</td>
                  <td className="px-3 py-2">
                    {r.trace_sha256 ? (
                      <div className="flex items-center gap-2"><code className="font-mono text-xs break-all">{r.trace_sha256}</code><CopyButton text={r.trace_sha256} label="Copy" /></div>
                    ) : <Unknown title="trace missing" />}
                  </td>
                  <td className="px-3 py-2"><StatusBadge kind="stored" value={r.stored_metrics} /></td>
                  <td className="px-3 py-2"><JsonView value={r.recorded} maxHeight="8rem" /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
