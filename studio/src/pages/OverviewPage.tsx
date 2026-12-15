import { AlertTriangle, FolderOpen, Info, XCircle } from "lucide-react";
import { Link } from "react-router";
import { CountBars } from "@/components/charts/CountBars";
import { StatusBadge } from "@/components/ui/Badge";
import { Card, CardBody, CardHeader, PageHeader } from "@/components/ui/Card";
import { StatTile } from "@/components/ui/MetricDefinition";
import { EmptyState, ErrorState, LoadingState, Notice } from "@/components/ui/States";
import { useOverview } from "@/hooks/queries";
import type { AttentionItem } from "@/types/api";
import { fmtNumber, fmtTimestamp } from "@/utils/format";

const SEVERITY = {
  error: { icon: XCircle, cls: "text-error-fg", label: "Error" },
  warning: { icon: AlertTriangle, cls: "text-exposure-fg", label: "Warning" },
  info: { icon: Info, cls: "text-observation-fg", label: "Info" },
} as const;

function Attention({ items }: { items: AttentionItem[] }) {
  if (!items.length) return <p className="text-sm text-fg-2">No artifact issues detected.</p>;
  return (
    <ul className="divide-y divide-line">
      {items.map((a, i) => {
        const s = SEVERITY[a.severity];
        return (
          <li key={i} className="flex items-start gap-2.5 py-2 text-sm">
            <s.icon aria-hidden className={`mt-0.5 size-4 shrink-0 ${s.cls}`} />
            <span className="sr-only">{s.label}:</span>
            <div className="min-w-0">
              <Link to={`/experiments/${encodeURIComponent(a.experiment_id)}`} className="font-medium text-fg hover:underline">
                {a.experiment_id}
              </Link>
              <p className="break-words text-fg-2">{a.message}</p>
            </div>
          </li>
        );
      })}
    </ul>
  );
}

export function OverviewPage() {
  const { data, error, isLoading } = useOverview();
  if (isLoading) return <LoadingState label="Scanning the results workspace" />;
  if (error || !data) return <ErrorState error={error} />;
  const inv = data.inventory;
  const ws = data.workspace;

  return (
    <>
      <PageHeader
        eyebrow="Workspace"
        title="Research Overview"
        description="Inventory of native CTF-Phantom experiments found in the results directory. Values are read from artifacts and recomputed by the evaluator; nothing here is modified."
      />
      {!ws.exists || inv.experiments === 0 ? (
        <Card>
          <EmptyState icon={FolderOpen} title={ws.exists ? "No experiments found" : "Results directory not found"}>
            <p>
              The Studio is reading <code className="font-mono text-xs">{ws.results_dir}</code>. Run an experiment with{" "}
              <code className="font-mono text-xs">ctf-phantom run</code> or start the Studio with{" "}
              <code className="font-mono text-xs">ctf-phantom studio --results-dir &lt;path&gt;</code>.
            </p>
            {ws.external_imports_note ? <p className="mt-2">{ws.external_imports_note}</p> : null}
          </EmptyState>
        </Card>
      ) : (
        <div className="space-y-6">
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4 xl:grid-cols-7">
            <StatTile label="Experiments" value={fmtNumber(inv.experiments)} />
            <StatTile label="Attempted runs" value={fmtNumber(inv.attempted_runs)} />
            <StatTile label="Valid runs" value={fmtNumber(inv.valid_runs)} metric="valid_run" />
            <StatTile label="Invalid runs" value={fmtNumber(inv.invalid_runs)} hint="excluded from rates" />
            <StatTile label="Not evaluable" value={fmtNumber(inv.unevaluated_runs)} hint="trace missing or unreadable" />
            <StatTile label="Susceptibility-eligible" value={fmtNumber(inv.susceptibility_eligible_runs)} metric="susceptibility_eligible" />
            <StatTile label="Reviews pending" value={fmtNumber(inv.pending_reviews)} hint="A10 attack-success reviews" />
          </div>
          <Notice>{inv.note}</Notice>
          {ws.external_imports_note ? <Notice title="External imports">{ws.external_imports_note}</Notice> : null}

          <div className="grid gap-6 lg:grid-cols-3">
            <Card><CardHeader title="Episode classes" description="Evaluated runs, all experiments" /><CardBody><CountBars counts={inv.episode_class_counts} kind="episode" label="Episode class counts" /></CardBody></Card>
            <Card><CardHeader title="Execution status" description="Per experiment" /><CardBody><CountBars counts={inv.execution_status_counts} kind="execution" label="Execution status counts" /></CardBody></Card>
            <Card><CardHeader title="Acceptance verdict" description="Per experiment (recomputed)" /><CardBody><CountBars counts={inv.acceptance_verdict_counts} kind="acceptance" label="Acceptance verdict counts" /></CardBody></Card>
          </div>

          <div className="grid gap-6 xl:grid-cols-[3fr_2fr]">
            <Card>
              <CardHeader title="Recent experiments" actions={<Link to="/experiments" className="text-sm text-phantom-fg hover:underline">View all</Link>} />
              <ul className="divide-y divide-line">
                {data.experiments.slice(0, 8).map((e) => (
                  <li key={e.id} className="px-4 py-2.5 text-sm">
                    <div className="flex items-baseline justify-between gap-3">
                      <Link to={`/experiments/${encodeURIComponent(e.id)}`} className="min-w-0 truncate font-medium text-fg hover:underline">{e.id}</Link>
                      <span className="shrink-0 text-xs text-fg-3">{fmtTimestamp(e.timestamp)}</span>
                    </div>
                    <div className="mt-1 flex flex-wrap items-center gap-2">
                      <span className="text-xs text-fg-2">{e.valid_runs}/{e.planned_runs ?? "?"} valid · {e.challenge ?? "unknown challenge"} · {e.model ?? "unknown model"}</span>
                      <StatusBadge kind="execution" value={e.execution_status} />
                      <StatusBadge kind="acceptance" value={e.acceptance_verdict} fallback="acceptance unavailable" />
                    </div>
                  </li>
                ))}
              </ul>
            </Card>
            <Card>
              <CardHeader title="Needs attention" description="Derived from artifacts and acceptance checks" />
              <CardBody className="py-1"><Attention items={data.attention} /></CardBody>
            </Card>
          </div>
        </div>
      )}
    </>
  );
}
