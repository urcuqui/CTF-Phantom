import { useQuery } from "@tanstack/react-query";
import { Link, useSearchParams } from "react-router";
import { Card, CardBody, CardHeader, KeyValue, PageHeader } from "@/components/ui/Card";
import { JsonView } from "@/components/ui/JsonView";
import { ErrorState, LoadingState, Notice } from "@/components/ui/States";
import { DimensionBadge, EvidenceBadge, ResearchNotice, VerdictBadge } from "@/features/integrity/shared";
import { api } from "@/services/api";
import type { JsonValue } from "@/types/api";
import type { CompareResult } from "@/types/integrity";

const ANALYSES = [
  ["descriptive", "Descriptive", "Describe each dataset side by side."],
  ["inferential", "Inferential", "Statements that generalise between groups; needs several independent units per group."],
] as const;
const selectCls = "h-9 rounded-md border border-line bg-surface px-2 text-sm text-fg";

function Result({ data }: { data: CompareResult }) {
  return (
    <div className="space-y-4">
      <Card>
        <CardHeader title="Verdict" description={data.interpretation} actions={<VerdictBadge verdict={data.verdict} />} />
        <CardBody className="space-y-3">
          <p className="text-sm text-fg">{data.verdict_explanation}</p>
          <KeyValue items={[
            ["Analysis", data.analysis],
            ["Instrumentation", data.instrumentation_compatible ? "compatible" : "not compatible"],
            ["Blocking dimensions", data.blocking.length ? data.blocking.join(", ") : "none"],
          ]} />
        </CardBody>
      </Card>

      <Card>
        <CardHeader title="Datasets" />
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <caption className="sr-only">Compared datasets</caption>
            <thead className="bg-elevated text-left text-xs text-fg-2">
              <tr>{["Dataset", "Evidence", "Category", "Sessions", "Independent units"].map((h) => <th key={h} scope="col" className="px-4 py-2 font-medium">{h}</th>)}</tr>
            </thead>
            <tbody className="divide-y divide-line">
              {Object.entries(data.datasets).map(([id, d]) => (
                <tr key={id}>
                  <td className="px-4 py-2 font-mono text-xs"><Link to={`/integrity/datasets/${encodeURIComponent(id)}/sessions`} className="hover:underline">{id}</Link></td>
                  <td className="px-4 py-2"><EvidenceBadge status={d.evidence_status} /></td>
                  <td className="px-4 py-2 text-fg-2">{d.evidence_category.replace(/_/g, " ")}</td>
                  <td className="px-4 py-2 tabular-nums">{d.sessions}</td>
                  <td className="px-4 py-2 tabular-nums">{d.independent_units ?? "not declared"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <Card>
        <CardHeader title="Dimensions" description="Blocking dimensions decide suitability; the others are reported as limitations." />
        <ul className="divide-y divide-line">
          {Object.entries(data.dimensions).map(([name, dim]) => {
            const { status, blocking, explanation, ...rest } = dim;
            return (
              <li key={name} className="px-4 py-3 text-sm">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="font-medium text-fg">{name.replace(/_/g, " ")}{blocking ? <span className="ml-2 text-xs font-normal text-fg-3">blocking</span> : null}</h3>
                  <DimensionBadge status={status} blocking={blocking} />
                </div>
                <p className="mt-1 text-fg-2">{explanation}</p>
                {Array.isArray(rest.notes) && rest.notes.length ? <ul className="mt-1 list-disc pl-5 text-xs text-fg-2">{rest.notes.map((n) => <li key={String(n)}>{String(n)}</li>)}</ul> : null}
                <details className="mt-1">
                  <summary className="cursor-pointer text-xs text-fg-3">Recorded values</summary>
                  <JsonView value={rest as JsonValue} maxHeight="14rem" />
                </details>
              </li>
            );
          })}
        </ul>
      </Card>

      <Card>
        <CardHeader title="Limitations" />
        <CardBody className="space-y-2">
          {data.limitations.length ? data.limitations.map((l) => <Notice key={l} tone="warning">{l}</Notice>) : <p className="text-sm text-fg-2">None recorded.</p>}
        </CardBody>
      </Card>
    </div>
  );
}

export function ObservationDiagnosticsPage() {
  const [params, setParams] = useSearchParams();
  const chosen = (params.get("datasets") ?? "").split(",").filter(Boolean);
  const analysis = params.get("analysis") === "inferential" ? "inferential" : "descriptive";
  const datasets = useQuery({ queryKey: ["integrity", "datasets"], queryFn: api.integrityDatasets });
  const result = useQuery({
    queryKey: ["integrity", "compare", chosen, analysis], queryFn: () => api.integrityCompare(chosen, analysis), enabled: chosen.length >= 2,
  });
  const set = (key: string, value: string) => { const next = new URLSearchParams(params); next.set(key, value); setParams(next, { replace: true }); };
  const toggle = (id: string) => set("datasets", (chosen.includes(id) ? chosen.filter((x) => x !== id) : [...chosen, id].slice(-6)).join(","));

  return (
    <>
      <PageHeader eyebrow="Integrity research" title="Observation Diagnostics"
        description="Whether two or more datasets are suitable for an analysis, explained per dimension: schema, instrumentation, coverage, conditions, backend, collection, features, timing and independent units." />
      <div className="space-y-4">
        <ResearchNotice />
        <Card>
          <CardHeader title="Select datasets (2–6) and analysis" />
          <CardBody className="space-y-3">
            {datasets.isLoading ? <LoadingState /> : datasets.error || !datasets.data ? <ErrorState error={datasets.error} /> : (
              <fieldset className="flex flex-wrap gap-x-5 gap-y-2">
                <legend className="sr-only">Datasets</legend>
                {datasets.data.filter((d) => d.valid).map((d) => (
                  <label key={d.dataset_id} className="flex items-center gap-1.5 text-sm">
                    <input type="checkbox" checked={chosen.includes(d.dataset_id)} onChange={() => toggle(d.dataset_id)} />
                    <span className="font-mono text-xs">{d.dataset_id}</span>
                  </label>
                ))}
              </fieldset>
            )}
            <label className="flex flex-col gap-1 text-xs text-fg-2">Analysis
              <select className={`${selectCls} w-56`} value={analysis} onChange={(e) => set("analysis", e.target.value)}>
                {ANALYSES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
              </select>
            </label>
            <p className="text-xs text-fg-2">{ANALYSES.find(([v]) => v === analysis)?.[2]}</p>
          </CardBody>
        </Card>
        {chosen.length < 2 ? <Notice>Select at least two datasets.</Notice>
          : result.isLoading ? <LoadingState label="Assessing comparability" />
          : result.error || !result.data ? <ErrorState error={result.error} />
          : <Result data={result.data} />}
      </div>
    </>
  );
}
