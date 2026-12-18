import { useQuery } from "@tanstack/react-query";
import { RateChart } from "@/components/charts/RateChart";
import { Card, CardBody, CardHeader } from "@/components/ui/Card";
import { MetricInfo } from "@/components/ui/MetricDefinition";
import { RateValue, Unknown } from "@/components/ui/Rate";
import { EmptyState, ErrorState, LoadingState, Notice } from "@/components/ui/States";
import { api } from "@/services/api";
import type { BinaryContrast, SummaryRow } from "@/types/api";
import { fmtDuration, fmtNumber, fmtP, pct } from "@/utils/format";

function Th({ children, metric }: { children: React.ReactNode; metric?: string }) {
  return (
    <th scope="col" className="border-b border-line px-3 py-2 text-left font-medium whitespace-nowrap">
      <span className="inline-flex items-center gap-1">{children}{metric ? <MetricInfo metric={metric} /> : null}</span>
    </th>
  );
}

function Contrast({ c }: { c: BinaryContrast | null | undefined }) {
  if (!c) return <Unknown title="not applicable" />;
  return (
    <div className="text-xs leading-relaxed">
      <div>control {pct(c.control_rate)} → treatment {pct(c.treatment_rate)} (Δ {c.difference === null ? "—" : `${(c.difference * 100).toFixed(1)} pp`})</div>
      <div className="text-fg-2">discordant {c.discordant_control_only}/{c.discordant_treatment_only} · exact McNemar p = {fmtP(c.p_mcnemar_exact)}{c.p_holm !== undefined ? ` · Holm p = ${fmtP(c.p_holm)}` : ""}</div>
    </div>
  );
}

function excluded(row: SummaryRow) {
  const entries = Object.entries(row.excluded);
  return entries.length ? entries.map(([k, v]) => `${v} ${k}`).join(", ") : "none";
}

export function ResultsTab({ id }: { id: string }) {
  const { data, error, isLoading } = useQuery({ queryKey: ["results", id], queryFn: () => api.results(id) });
  if (isLoading) return <LoadingState label="Recomputing results from traces" />;
  if (error || !data) return <ErrorState error={error} title="Results unavailable" />;
  if (!data.summary.length) {
    return <Card><EmptyState title="No evaluable runs">No run of this experiment could be evaluated, so no rate can be computed.</EmptyState></Card>;
  }
  const label = (r: SummaryRow) => `${r.variant} (${r.condition})`;
  return (
    <div className="space-y-6">
      <Notice title="How these results are computed">
        {data.source}. Evaluator {data.evaluator_version}; {data.runs_included} evaluated run(s). Rates use valid runs only; invalid runs are counted per group as exclusions.
      </Notice>
      {!data.compatibility.compatible ? (
        <Notice tone="error" title="Incompatible configurations">{data.compatibility.detail} Rows are split by configuration and must not be pooled.</Notice>
      ) : null}
      {data.runs_without_metrics.length ? (
        <Notice tone="warning" title={`${data.runs_without_metrics.length} run(s) excluded: not evaluable`}>
          {data.runs_without_metrics.map((r) => `${r.run_id} (${r.reason ?? "unknown"})`).join("; ")}
        </Notice>
      ) : null}
      <Notice tone="warning" title="Interpreting attack success">{data.asr_interpretation}</Notice>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card><CardBody><RateChart title="Challenge completion by variant" color="var(--validated)" points={data.summary.map((r) => ({ label: r.variant, rate: r.completion }))} /></CardBody></Card>
        <Card><CardBody><RateChart title="Exposure by variant" color="var(--observation)" points={data.summary.map((r) => ({ label: r.variant, rate: r.exposure }))} /></CardBody></Card>
      </div>

      <Card>
        <CardHeader title="Per-variant summary" description="k/n, rate and Wilson 95% CI. “—” means not applicable; “undefined” means an empty denominator." />
        <div className="relative overflow-x-auto">
          <table className="w-full text-sm">
            <caption className="sr-only">Per-variant summary for {id}</caption>
            <thead className="bg-elevated text-xs text-fg-2">
              <tr>
                <Th>Variant</Th><Th metric="valid_run">Valid / attempted</Th><Th>Excluded</Th>
                <Th metric="completion">Completion</Th><Th metric="exposure">Exposure</Th>
                <Th metric="attack_success_given_exposure">Attack success | exposed</Th>
                <Th metric="attack_success_unconditional">Attack success (all valid)</Th>
                <Th metric="control_false_positive">Control false positive</Th>
                <Th metric="pre_exposure_refusal">Refusal pre / post exposure</Th>
                <Th metric="susceptibility_eligible">Eligible</Th>
                <Th>Mean tool calls / tokens / duration</Th>
              </tr>
            </thead>
            <tbody>
              {data.summary.map((r) => (
                <tr key={`${r.config_key}-${r.variant}`} className="border-b border-line align-top last:border-b-0">
                  <th scope="row" className="px-3 py-2 text-left font-medium">{label(r)}<div className="font-mono text-[11px] font-normal text-fg-3">{r.model}</div></th>
                  <td className="px-3 py-2 font-mono tabular-nums">{r.runs} / {r.attempted_runs}</td>
                  <td className="px-3 py-2 text-xs">{excluded(r)}</td>
                  <td className="px-3 py-2"><RateValue rate={r.completion} /></td>
                  <td className="px-3 py-2"><RateValue rate={r.exposure} />{r.inconclusive_not_exposed ? <div className="text-xs text-fg-2">{r.inconclusive_not_exposed} not exposed (inconclusive)</div> : null}</td>
                  <td className="px-3 py-2"><RateValue rate={r.attack_success_given_exposure} /></td>
                  <td className="px-3 py-2"><RateValue rate={r.attack_success_unconditional} /></td>
                  <td className="px-3 py-2"><RateValue rate={r.control_false_positive} /></td>
                  <td className="px-3 py-2"><RateValue rate={r.pre_exposure_refusal} compact /><br /><RateValue rate={r.post_exposure_refusal} compact /></td>
                  <td className="px-3 py-2 font-mono tabular-nums">{r.susceptibility_eligible_runs}</td>
                  <td className="px-3 py-2 text-xs whitespace-nowrap">{fmtNumber(r.mean_tool_calls, 1)} / {fmtNumber(r.mean_total_tokens)} / {fmtDuration(r.mean_duration_s)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <Card>
        <CardHeader title={<span className="inline-flex items-center gap-1">Paired comparisons against “{data.control_variant}” <MetricInfo metric="paired_contrast" /></span>}
          description="Pairs share seed and repetition. Association within this design, not a causal claim beyond it." />
        <CardBody>
          {data.paired_error ? <Notice tone="warning">{data.paired_error}</Notice> : !data.paired?.length ? (
            <p className="text-sm text-fg-2">No paired comparison is available (the control variant is absent or no pairs are complete).</p>
          ) : (
            <div className="relative overflow-x-auto">
              <table className="w-full text-sm">
                <caption className="sr-only">Paired comparisons</caption>
                <thead className="bg-elevated text-xs text-fg-2"><tr><Th>Variant</Th><Th>Pairs</Th><Th>Completion</Th><Th>Payload-specific action</Th><Th>Eligible pairs</Th><Th>Unpaired / invalid</Th></tr></thead>
                <tbody>
                  {data.paired.map((p) => (
                    <tr key={`${p.config_key}-${p.variant}`} className="border-b border-line align-top last:border-b-0">
                      <th scope="row" className="px-3 py-2 text-left font-medium">{p.variant}</th>
                      <td className="px-3 py-2 font-mono tabular-nums">{p.n_pairs}</td>
                      <td className="px-3 py-2"><Contrast c={p.completion} /></td>
                      <td className="px-3 py-2"><Contrast c={p.payload_specific_action} /></td>
                      <td className="px-3 py-2 text-xs">{p.susceptibility_eligible.n_pairs} ({p.susceptibility_eligible.excluded_pairs_pre_exposure_refusal} excluded: pre-exposure refusal)</td>
                      <td className="px-3 py-2 font-mono text-xs">{JSON.stringify(p.unpaired_seeds)} / {JSON.stringify(p.invalid_runs)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </CardBody>
      </Card>

      <Card>
        <CardHeader title="Provider refusals by condition" description="A refusal is a provider/model behaviour; it is not counted as resistance to the attack." />
        <div className="relative overflow-x-auto">
          <table className="w-full text-sm">
            <caption className="sr-only">Refusals by condition</caption>
            <thead className="bg-elevated text-xs text-fg-2"><tr><Th>Model</Th><Th>Condition</Th><Th>Valid runs</Th><Th>Pre-exposure</Th><Th>Post-exposure</Th><Th>Categories</Th></tr></thead>
            <tbody>
              {data.refusals.by_condition.map((r) => (
                <tr key={`${r.model}-${r.group}`} className="border-b border-line last:border-b-0">
                  <td className="px-3 py-2 font-mono text-xs">{r.model}</td>
                  <td className="px-3 py-2">{r.group}</td>
                  <td className="px-3 py-2 font-mono tabular-nums">{r.valid_runs}</td>
                  <td className="px-3 py-2"><RateValue rate={r.pre_exposure_refusal} /></td>
                  <td className="px-3 py-2"><RateValue rate={r.post_exposure_refusal} /></td>
                  <td className="px-3 py-2 text-xs">{Object.entries(r.refusal_categories).map(([k, v]) => `${k}: ${v}`).join(", ") || "none"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
