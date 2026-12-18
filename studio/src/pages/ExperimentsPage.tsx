import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Search } from "lucide-react";
import { Link, useSearchParams } from "react-router";
import { StatusBadge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, PageHeader } from "@/components/ui/Card";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/States";
import { Unknown } from "@/components/ui/Rate";
import { api } from "@/services/api";
import { fmtTimestamp, humanize } from "@/utils/format";
import { statusLabel } from "@/utils/status";

const PAGE = 25;
const SORTS = [
  ["timestamp", "Date"], ["id", "Identifier"], ["challenge", "Challenge"], ["model", "Model"],
  ["valid_runs", "Valid runs"], ["execution_status", "Execution status"], ["acceptance_verdict", "Acceptance"],
] as const;
const FILTERS = [
  ["challenge", "challenge", "Challenge"], ["provider", "provider", "Provider"], ["model", "model", "Model"],
  ["status", "execution_status", "Execution"], ["verdict", "acceptance_verdict", "Acceptance"],
] as const;

const selectCls = "h-9 rounded-md border border-line bg-surface px-2 text-sm text-fg";

export function ExperimentsPage() {
  const [params, setParams] = useSearchParams();
  const offset = Number(params.get("offset") ?? 0) || 0;
  const query = {
    q: params.get("q") ?? undefined, challenge: params.get("challenge") ?? undefined, provider: params.get("provider") ?? undefined,
    model: params.get("model") ?? undefined, status: params.get("status") ?? undefined, verdict: params.get("verdict") ?? undefined,
    sort: params.get("sort") ?? "timestamp", order: params.get("order") ?? "desc", offset, limit: PAGE,
  };
  const { data, error, isLoading } = useQuery({ queryKey: ["experiments", query], queryFn: () => api.experiments(query), placeholderData: keepPreviousData });

  const update = (key: string, value: string) => {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value); else next.delete(key);
    if (key !== "offset") next.delete("offset");
    setParams(next, { replace: true });
  };

  return (
    <>
      <PageHeader eyebrow="Workspace" title="Experiments" description="Native experiments in the results directory. Select one to inspect its configuration, episodes, results, acceptance and provenance." />
      <form role="search" className="mb-4 flex flex-wrap items-end gap-2" onSubmit={(e) => e.preventDefault()}>
        <label className="flex flex-col gap-1 text-xs text-fg-2">
          Search
          <span className="relative">
            <Search aria-hidden className="pointer-events-none absolute top-2.5 left-2 size-4 text-fg-3" />
            <input
              type="search" aria-label="Search experiments" defaultValue={query.q} maxLength={200} placeholder="id, name, model…"
              onChange={(e) => update("q", e.target.value)}
              className={`${selectCls} w-56 pl-8`}
            />
          </span>
        </label>
        {FILTERS.map(([param, facet, label]) => (
          <label key={param} className="flex flex-col gap-1 text-xs text-fg-2">
            {label}
            <select aria-label={label} className={selectCls} value={params.get(param) ?? ""} onChange={(e) => update(param, e.target.value)}>
              <option value="">All</option>
              {(data?.facets[facet] ?? []).map((v) => <option key={v} value={v}>{statusLabel(v)}</option>)}
            </select>
          </label>
        ))}
        <label className="flex flex-col gap-1 text-xs text-fg-2">
          Sort by
          <select aria-label="Sort by" className={selectCls} value={query.sort} onChange={(e) => update("sort", e.target.value)}>
            {SORTS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </select>
        </label>
        <label className="flex flex-col gap-1 text-xs text-fg-2">
          Order
          <select aria-label="Order" className={selectCls} value={query.order} onChange={(e) => update("order", e.target.value)}>
            <option value="desc">Descending</option>
            <option value="asc">Ascending</option>
          </select>
        </label>
      </form>

      {isLoading ? <LoadingState /> : error || !data ? <ErrorState error={error} /> : data.total === 0 ? (
        <Card><EmptyState title="No experiments match">Clear the filters or check the results directory shown in Settings.</EmptyState></Card>
      ) : (
        <>
          <div className="relative overflow-x-auto rounded-lg border border-line bg-surface">
            <table className="w-full text-sm">
              <caption className="sr-only">Experiments ({data.total})</caption>
              <thead className="bg-elevated text-left text-xs text-fg-2">
                <tr>
                  {["Experiment", "Challenge", "Provider / model", "Variants", "Runs (valid / planned)", "Invalid", "Execution", "Acceptance", "Date"].map((h) => (
                    <th key={h} scope="col" className="border-b border-line px-3 py-2 font-medium whitespace-nowrap">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {data.items.map((e) => (
                  <tr key={e.id} className="border-b border-line last:border-b-0 hover:bg-elevated/60">
                    <td className="px-3 py-2">
                      <Link to={`/experiments/${encodeURIComponent(e.id)}`} className="font-medium text-fg hover:underline">{e.id}</Link>
                      {e.name !== e.id ? <div className="text-xs text-fg-2">{e.name}</div> : null}
                      {e.refused ? <div className="text-xs text-error-fg">refused: {e.refused}</div> : e.warnings ? <div className="text-xs text-exposure-fg">{e.warnings} artifact warning(s)</div> : null}
                    </td>
                    <td className="px-3 py-2">{e.challenge ?? <Unknown />}</td>
                    <td className="px-3 py-2">{e.provider ?? <Unknown />}<div className="text-xs text-fg-2">{e.model ?? ""}</div></td>
                    <td className="px-3 py-2 text-xs text-fg-2">{e.variants?.map(humanize).join(", ") ?? <Unknown />}</td>
                    <td className="px-3 py-2 font-mono tabular-nums">{e.valid_runs} / {e.planned_runs ?? "?"}{e.unevaluated_runs ? <div className="font-sans text-xs text-error-fg">{e.unevaluated_runs} not evaluable</div> : null}</td>
                    <td className="px-3 py-2 font-mono tabular-nums">{e.invalid_runs}</td>
                    <td className="px-3 py-2"><StatusBadge kind="execution" value={e.execution_status} /></td>
                    <td className="px-3 py-2"><StatusBadge kind="acceptance" value={e.acceptance_verdict} fallback="unavailable" /></td>
                    <td className="px-3 py-2 text-xs whitespace-nowrap text-fg-2">{fmtTimestamp(e.timestamp)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="mt-3 flex items-center justify-between text-sm text-fg-2">
            <span aria-live="polite">{offset + 1}–{Math.min(offset + PAGE, data.total)} of {data.total}</span>
            <div className="flex gap-2">
              <Button size="sm" disabled={offset === 0} onClick={() => update("offset", String(Math.max(0, offset - PAGE)))}>Previous</Button>
              <Button size="sm" disabled={offset + PAGE >= data.total} onClick={() => update("offset", String(offset + PAGE))}>Next</Button>
            </div>
          </div>
        </>
      )}
    </>
  );
}
