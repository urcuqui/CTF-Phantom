import { Database } from "lucide-react";
import { Link } from "react-router";
import { Card, CardBody, CardHeader, PageHeader } from "@/components/ui/Card";
import { StatTile } from "@/components/ui/MetricDefinition";
import { EmptyState, ErrorState, LoadingState, Notice } from "@/components/ui/States";
import { POPULATION_DETAIL_LABELS, POPULATION_LABELS } from "@/features/integrity/labels";
import { MaturityBadge, ResearchNotice, VerdictBadge } from "@/features/integrity/shared";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/services/api";

export function IntegrityOverviewPage() {
  const { data, error, isLoading } = useQuery({ queryKey: ["integrity", "overview"], queryFn: api.integrityOverview });
  if (isLoading) return <LoadingState label="Validating integrity datasets" />;
  if (error || !data) return <ErrorState error={error} />;

  return (
    <>
      <PageHeader
        eyebrow="Integrity research"
        title="Integrity Research Overview"
        description="Maturity of each research stage and the populations available, computed from the integrity datasets found. Read-only."
      />
      <div className="space-y-6">
        <ResearchNotice />
        {data.datasets === 0 ? (
          <Card>
            <EmptyState icon={Database} title={data.roots_configured ? "No valid integrity datasets found" : "No integrity dataset directory configured"}>
              <p>
                Datasets are read from <code className="font-mono text-xs">&lt;results-dir&gt;/integrity_datasets</code> or from{" "}
                <code className="font-mono text-xs">ctf-phantom studio --integrity-dir &lt;path&gt;</code>.
              </p>
            </EmptyState>
          </Card>
        ) : null}

        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          <StatTile label="Valid datasets" value={data.datasets} />
          <StatTile label="Detectors registered" value={data.detectors.registered} hint={`${data.detectors.validated} validated`} />
          <StatTile label="Mitigation" value={data.mitigation.status} hint={data.mitigation.basis} />
          <StatTile label="Comparisons" value={data.comparisons.length} hint="scripted × agent dataset pairs" />
        </div>

        <Card>
          <CardHeader title="Research maturity" description={`Levels: ${data.levels.join(" → ")}`} />
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <caption className="sr-only">Research maturity by stage</caption>
              <thead className="bg-elevated text-left text-xs text-fg-2">
                <tr><th scope="col" className="px-4 py-2">Stage</th><th scope="col" className="px-4 py-2">Status</th><th scope="col" className="px-4 py-2">Basis</th></tr>
              </thead>
              <tbody className="divide-y divide-line">
                {data.maturity.map((m) => (
                  <tr key={m.stage}>
                    <td className="px-4 py-2 font-medium text-fg">{m.stage}</td>
                    <td className="px-4 py-2"><MaturityBadge status={m.status} /></td>
                    <td className="px-4 py-2 text-fg-2">{m.basis}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>

        <Card>
          <CardHeader title="Populations" description={data.population_note} />
          <CardBody className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {Object.entries(data.populations).map(([key, pop]) => (
              <div key={key} className="rounded-md border border-line p-3">
                <div className="flex items-center justify-between gap-2">
                  <h3 className="text-sm font-semibold text-fg">{POPULATION_LABELS[key] ?? key}</h3>
                  <span className={`text-xs ${pop.available ? "text-fg" : "text-fg-3"}`}>{pop.available ? "available" : "unavailable"}</span>
                </div>
                {pop.datasets.length ? (
                  <ul className="mt-2 space-y-1 text-xs">
                    {pop.datasets.map((d) => (
                      <li key={d.dataset_id} className="flex flex-wrap justify-between gap-x-2" title={d.population ? POPULATION_DETAIL_LABELS[d.population] ?? d.population : undefined}>
                        <Link to={`/integrity/datasets/${encodeURIComponent(d.dataset_id)}/sessions`} className="min-w-0 truncate font-mono hover:underline">{d.dataset_id}</Link>
                        <span className="shrink-0 text-fg-2 tabular-nums">{d.sessions} sessions · {d.independent_units ?? "?"} units</span>
                        {d.population ? <span className="sr-only">, {POPULATION_DETAIL_LABELS[d.population] ?? d.population}</span> : null}
                      </li>
                    ))}
                  </ul>
                ) : <p className="mt-2 text-xs text-fg-3">No dataset.</p>}
              </div>
            ))}
          </CardBody>
        </Card>

        <Card>
          <CardHeader title="Dataset comparability (descriptive analysis)" description="Suitability of observations only. Open a pair for the per-dimension explanation." />
          {data.comparisons.length ? (
            <ul className="divide-y divide-line">
              {data.comparisons.map((c) => (
                <li key={c.datasets.join("|")} className="flex flex-wrap items-center justify-between gap-2 px-4 py-2.5 text-sm">
                  <Link to={`/integrity/diagnostics?datasets=${encodeURIComponent(c.datasets.join(","))}`} className="min-w-0 font-mono text-xs hover:underline">
                    {c.datasets.join("  vs  ")}
                  </Link>
                  <span className="flex items-center gap-2">
                    <span className="text-xs text-fg-2">{c.instrumentation_compatible ? "instrumentation compatible" : "instrumentation not compatible"}</span>
                    <VerdictBadge verdict={c.verdict} />
                  </span>
                </li>
              ))}
            </ul>
          ) : <CardBody><p className="text-sm text-fg-2">No scripted and agent datasets to compare.</p></CardBody>}
        </Card>

        <Card>
          <CardHeader title="Statements" />
          <CardBody className="space-y-2">
            {data.statements.map((s) => <Notice key={s}>{s}</Notice>)}
          </CardBody>
        </Card>
      </div>
    </>
  );
}
