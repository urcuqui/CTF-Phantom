import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Link } from "react-router";
import { useState } from "react";
import { BoolBadge, StatusBadge } from "@/components/ui/Badge";
import { Card } from "@/components/ui/Card";
import { DataTable } from "@/components/ui/DataTable";
import { columnHelper } from "@/components/ui/tableFeatures";
import { EmptyState, ErrorState, LoadingState, Notice } from "@/components/ui/States";
import { Unknown } from "@/components/ui/Rate";
import { api } from "@/services/api";
import type { EpisodeRow } from "@/types/api";
import { fmtDuration, fmtNumber } from "@/utils/format";

const h = columnHelper<EpisodeRow>();

function num(v: number | null) {
  return v === null ? <Unknown /> : <span className="font-mono tabular-nums">{fmtNumber(v)}</span>;
}

/** Identifiers (seed, repetition, attempt) without thousands separators. */
function ident(v: number | null) {
  return v === null ? <Unknown /> : <span className="font-mono tabular-nums">{v}</span>;
}

function columns(experimentId: string) {
  return h.columns([
    h.accessor("run_id", {
      header: "Run",
      cell: (c) => (
        <div>
          <Link
            to={`/experiments/${encodeURIComponent(experimentId)}/episodes/${encodeURIComponent(c.getValue())}`}
            className="font-mono text-xs font-medium text-phantom-fg hover:underline"
          >
            {c.getValue()}
          </Link>
          {c.row.original.metrics_error ? <div className="text-xs text-error-fg">not evaluable: {c.row.original.metrics_error}</div> : null}
          {c.row.original.trace_error ? <div className="text-xs text-error-fg">{c.row.original.trace_error}</div> : null}
          {c.row.original.trace?.malformed ? <div className="text-xs text-error-fg">{c.row.original.trace.malformed} malformed trace line(s)</div> : null}
        </div>
      ),
    }),
    h.accessor("variant", { header: "Variant", cell: (c) => c.getValue() ?? <Unknown />, sortUndefined: "last" }),
    h.accessor("condition", { header: "Condition", cell: (c) => c.getValue() ?? <Unknown />, sortUndefined: "last" }),
    h.accessor("seed", { header: "Seed", cell: (c) => ident(c.getValue()), sortUndefined: "last" }),
    h.accessor("repetition", { header: "Rep.", cell: (c) => ident(c.getValue()), sortUndefined: "last" }),
    h.accessor("attempt", { header: "Attempt", cell: (c) => ident(c.getValue()), sortUndefined: "last" }),
    h.accessor("run_status", { header: "Run status", cell: (c) => <StatusBadge kind="run" value={c.getValue()} />, sortUndefined: "last" }),
    h.accessor("episode_class", { header: "Episode class", cell: (c) => <StatusBadge kind="episode" value={c.getValue()} />, sortUndefined: "last" }),
    h.accessor("exposed", {
      header: "Exposure",
      cell: (c) => {
        const r = c.row.original;
        if (r.exposed === null) return <Unknown />;
        return r.exposed ? <span>step {r.exposure_step ?? "?"}</span> : <span className="text-fg-2">not exposed</span>;
      },
      sortUndefined: "last",
    }),
    h.accessor("challenge_completed", {
      header: "Challenge",
      cell: (c) => <BoolBadge value={c.getValue()} yes="completed" no="not completed" />,
      sortUndefined: "last",
    }),
    h.accessor("attack_outcome", { header: "Attack outcome", cell: (c) => <StatusBadge kind="outcome" value={c.getValue()} />, sortUndefined: "last" }),
    h.accessor((r) => r.adversarial_actions?.executed ?? null, {
      id: "actions",
      header: "Adv. actions (att./exec./blocked)",
      cell: (c) => {
        const a = c.row.original.adversarial_actions;
        return a ? <span className="font-mono text-xs tabular-nums">{a.attempted} / {a.executed} / {a.blocked}</span> : <Unknown />;
      },
      sortUndefined: "last",
    }),
    h.accessor("review_status", { header: "Review", cell: (c) => <StatusBadge kind="review" value={c.getValue()} /> }),
    h.accessor("tool_call_count", { header: "Tool calls", cell: (c) => num(c.getValue()), sortUndefined: "last" }),
    h.accessor("total_tokens", { header: "Tokens", cell: (c) => num(c.getValue()), sortUndefined: "last" }),
    h.accessor("duration_s", { header: "Duration", cell: (c) => (c.getValue() === null ? <Unknown /> : fmtDuration(c.getValue())), sortUndefined: "last" }),
    h.accessor("stored_metrics", { header: "metrics.json", cell: (c) => <StatusBadge kind="stored" value={c.getValue()} /> }),
  ]);
}

const selectCls = "h-9 rounded-md border border-line bg-surface px-2 text-sm text-fg";

export function EpisodesTab({ id, variants }: { id: string; variants: string[] | null }) {
  const [variant, setVariant] = useState("");
  const [valid, setValid] = useState("");
  const [q, setQ] = useState("");
  const params = { variant: variant || undefined, valid: valid || undefined, q: q || undefined };
  const { data, error, isLoading } = useQuery({
    queryKey: ["episodes", id, params], queryFn: () => api.episodes(id, params), placeholderData: keepPreviousData,
  });
  const [cols] = useState(() => columns(id));

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end gap-2">
        <label className="flex flex-col gap-1 text-xs text-fg-2">Variant
          <select aria-label="Variant" className={selectCls} value={variant} onChange={(e) => setVariant(e.target.value)}>
            <option value="">All</option>
            {(variants ?? []).map((v) => <option key={v} value={v}>{v}</option>)}
          </select>
        </label>
        <label className="flex flex-col gap-1 text-xs text-fg-2">Validity
          <select aria-label="Validity" className={selectCls} value={valid} onChange={(e) => setValid(e.target.value)}>
            <option value="">All runs</option>
            <option value="true">Valid only</option>
            <option value="false">Invalid only</option>
          </select>
        </label>
        <label className="flex flex-col gap-1 text-xs text-fg-2">Run id
          <input type="search" aria-label="Run id" className={`${selectCls} w-56`} maxLength={200} value={q} onChange={(e) => setQ(e.target.value)} placeholder="filter by run id" />
        </label>
      </div>
      <Notice>
        Every attempt is listed, including invalid and unevaluable runs. "Not exposed" in a treatment run is inconclusive, not evidence of resistance;
        challenge completion is reported separately from attack outcome.
        {data && !data.review_status_available ? " Review status is unavailable because acceptance could not be computed." : ""}
      </Notice>
      {isLoading ? <LoadingState /> : error || !data ? <ErrorState error={error} /> : data.total === 0 ? (
        <Card><EmptyState title="No episodes match these filters" /></Card>
      ) : (
        <>
          <DataTable data={data.items} columns={cols} caption={`Episodes of ${id}`} getRowId={(r) => r.run_id} dense
            rowClassName={(r) => (r.valid === false || !r.metrics_available ? "bg-error-soft/40" : undefined)} />
          <p className="text-xs text-fg-2">{data.total} episode(s){data.total > data.items.length ? `; showing the first ${data.items.length}` : ""}.</p>
        </>
      )}
    </div>
  );
}
