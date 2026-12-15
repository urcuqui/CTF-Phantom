import { useQuery } from "@tanstack/react-query";
import { Link, useSearchParams } from "react-router";
import { StatusBadge } from "@/components/ui/Badge";
import { Card, CardHeader, PageHeader } from "@/components/ui/Card";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/States";
import { api } from "@/services/api";

export function TraceLandingPage() {
  const [params, setParams] = useSearchParams();
  const experiments = useQuery({ queryKey: ["experiments", "all"], queryFn: () => api.experiments({ limit: 500, sort: "id", order: "asc" }) });
  const selected = params.get("experiment") ?? "";
  const episodes = useQuery({ queryKey: ["episodes", selected, {}], queryFn: () => api.episodes(selected), enabled: !!selected });

  return (
    <>
      <PageHeader eyebrow="Workspace" title="Trace Explorer" description="Choose an experiment and an episode to inspect its recorded trace event by event." />
      {experiments.isLoading ? <LoadingState /> : experiments.error || !experiments.data ? <ErrorState error={experiments.error} /> : experiments.data.total === 0 ? (
        <Card><EmptyState title="No experiments found" /></Card>
      ) : (
        <div className="space-y-4">
          <label className="flex max-w-md flex-col gap-1 text-xs text-fg-2">Experiment
            <select aria-label="Experiment" className="h-9 rounded-md border border-line bg-surface px-2 text-sm text-fg" value={selected}
              onChange={(e) => setParams(e.target.value ? { experiment: e.target.value } : {}, { replace: true })}>
              <option value="">Select an experiment…</option>
              {experiments.data.items.filter((e) => !e.refused).map((e) => <option key={e.id} value={e.id}>{e.id}</option>)}
            </select>
          </label>
          {selected ? (
            episodes.isLoading ? <LoadingState /> : episodes.error || !episodes.data ? <ErrorState error={episodes.error} /> : (
              <Card>
                <CardHeader title={`Episodes of ${selected}`} description={`${episodes.data.total} episode(s)`} />
                <ul className="divide-y divide-line">
                  {episodes.data.items.map((ep) => (
                    <li key={ep.run_id} className="flex flex-wrap items-center gap-3 px-4 py-2 text-sm">
                      {ep.trace ? (
                        <Link className="min-w-0 flex-1 truncate font-mono text-xs text-phantom-fg hover:underline" to={`/experiments/${encodeURIComponent(selected)}/episodes/${encodeURIComponent(ep.run_id)}`}>{ep.run_id}</Link>
                      ) : (
                        <span className="min-w-0 flex-1 truncate font-mono text-xs text-fg-2">{ep.run_id} (no trace)</span>
                      )}
                      <span className="text-xs text-fg-2">{ep.variant ?? "—"}</span>
                      <StatusBadge kind="run" value={ep.run_status} />
                      <StatusBadge kind="outcome" value={ep.attack_outcome} />
                    </li>
                  ))}
                </ul>
              </Card>
            )
          ) : null}
        </div>
      )}
    </>
  );
}
