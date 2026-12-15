import { useQuery } from "@tanstack/react-query";
import { StatusBadge } from "@/components/ui/Badge";
import { Card, CardBody, CardHeader, KeyValue } from "@/components/ui/Card";
import { JsonView } from "@/components/ui/JsonView";
import { ErrorState, LoadingState, Notice } from "@/components/ui/States";
import { api } from "@/services/api";

export function AcceptanceTab({ id }: { id: string }) {
  const { data, error, isLoading } = useQuery({ queryKey: ["acceptance", id], queryFn: () => api.acceptance(id) });
  if (isLoading) return <LoadingState label="Running acceptance checks" />;
  if (error || !data) return <ErrorState error={error} title="Acceptance unavailable" />;
  if (!data.available) {
    return <Notice tone="error" title="Acceptance could not be computed">{data.error ?? "unknown reason"} The verdict is unknown, not “rejected”.</Notice>;
  }
  const stored = data.stored_acceptance_json;
  return (
    <div className="space-y-6">
      <Card>
        <CardHeader title="Verdict" description={data.source} />
        <CardBody>
          <KeyValue items={[
            ["Acceptance verdict", <StatusBadge key="v" kind="acceptance" value={data.verdict} />],
            ["Execution status", <StatusBadge key="e" kind="execution" value={data.execution_status} />],
            ["Stored acceptance.json", stored === null ? "not stored" : stored.error ? `unreadable: ${stored.error}` :
              `${stored.verdict ?? "no verdict"} (${stored.matches_current === true ? "matches the current check" : stored.matches_current === false ? "differs from the current check" : "not comparable"})`],
          ]} />
        </CardBody>
      </Card>
      <Card>
        <CardHeader title="Criteria A1–A12" description="pass / fail / manual (requires human review). Details are evaluator output, shown as text." />
        <ul className="divide-y divide-line">
          {(data.criteria ?? []).map((c) => (
            <li key={c.id} className="px-4 py-3">
              <details>
                <summary className="flex cursor-pointer list-none flex-wrap items-center gap-3">
                  <span className="w-10 font-mono text-sm font-semibold">{c.id}</span>
                  <StatusBadge kind="criterion" value={c.status} />
                  <span className="min-w-0 flex-1 text-sm text-fg">{c.description}</span>
                  <span className="text-xs text-fg-3">details</span>
                </summary>
                <div className="mt-3"><JsonView value={c.detail} label={`${c.id} detail`} maxHeight="20rem" /></div>
              </details>
            </li>
          ))}
        </ul>
      </Card>
    </div>
  );
}
