import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Link, useParams, useSearchParams } from "react-router";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardBody, CardHeader, KeyValue, PageHeader } from "@/components/ui/Card";
import { JsonView } from "@/components/ui/JsonView";
import { EmptyState, ErrorState, LoadingState, Notice } from "@/components/ui/States";
import { EvidenceBadge, ResearchNotice } from "@/features/integrity/shared";
import { api } from "@/services/api";
import type { JsonValue } from "@/types/api";
import type { ObservedEvent, SessionView } from "@/types/integrity";

const PAGE = 50;
const COMPLETENESS = ["complete", "partial", "missing"];
const selectCls = "h-9 rounded-md border border-line bg-surface px-2 text-sm text-fg";

const fmtOffset = (ms: number | null) => (ms === null ? "—" : ms >= 1000 ? `${(ms / 1000).toFixed(2)} s` : `${ms.toFixed(1)} ms`);
const metaSummary = (m: Record<string, unknown>) =>
  Object.entries(m).filter(([, v]) => v !== null && v !== "" && !(Array.isArray(v) && !v.length))
    .map(([k, v]) => `${k}=${typeof v === "object" ? JSON.stringify(v) : String(v)}`).join("  ");

function EventTable({ events, caption, onSelect, selected }: {
  events: ObservedEvent[]; caption: string; onSelect: (seq: number) => void; selected: number | null;
}) {
  if (!events.length) return <p className="px-4 py-3 text-sm text-fg-2">None.</p>;
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <caption className="sr-only">{caption}</caption>
        <thead className="bg-elevated text-left text-xs text-fg-2">
          <tr>{["Seq", "Offset", "Event", "Source", "Metadata"].map((h) => <th key={h} scope="col" className="px-3 py-2 font-medium">{h}</th>)}</tr>
        </thead>
        <tbody className="divide-y divide-line">
          {events.map((e) => (
            <tr key={e.seq} className={selected === e.seq ? "bg-phantom-soft" : "hover:bg-elevated/60"}>
              <td className="px-3 py-1.5 font-mono tabular-nums">
                <button type="button" className="hover:underline" onClick={() => onSelect(e.seq)} aria-label={`Inspect event ${e.seq}`}>{e.seq}</button>
              </td>
              <td className="px-3 py-1.5 font-mono text-xs whitespace-nowrap tabular-nums">{fmtOffset(e.t_offset_ms)}</td>
              <td className="px-3 py-1.5 whitespace-nowrap">{e.event_type}</td>
              <td className="px-3 py-1.5 text-xs text-fg-2">{e.source}</td>
              <td className="max-w-xl truncate px-3 py-1.5 font-mono text-xs text-fg-2" title={metaSummary(e.metadata)}>{metaSummary(e.metadata)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function EventInspector({ datasetId, sessionId, seq }: { datasetId: string; sessionId: string; seq: number }) {
  const { data, error, isLoading } = useQuery({
    queryKey: ["integrity", "event", datasetId, sessionId, seq], queryFn: () => api.integrityEvent(datasetId, sessionId, seq),
  });
  if (isLoading) return <LoadingState label="Loading event" />;
  if (error || !data) return <ErrorState error={error} />;
  return (
    <Card>
      <CardHeader title={`Evidence inspector · event ${data.seq}`} description={data.note} level={3} />
      <CardBody className="space-y-3">
        <KeyValue items={[["Event", data.event_type], ["Source", data.source],
          ["Derived events", data.derived_events.length ? data.derived_events.join(", ") : "none"]]} />
        <JsonView label="Metadata" value={data.metadata as JsonValue} maxHeight="16rem" />
        <JsonView label="Provenance" value={(data.provenance ?? null) as JsonValue} maxHeight="12rem" />
      </CardBody>
    </Card>
  );
}

function SessionDetail({ datasetId, view }: { datasetId: string; view: SessionView }) {
  const [params, setParams] = useSearchParams();
  const seq = params.get("event");
  const select = (s: number) => { const next = new URLSearchParams(params); next.set("event", String(s)); setParams(next, { replace: true }); };
  const clock = view.collection?.["clock_discontinuity_s"];
  return (
    <div className="min-w-0 space-y-4">
      <Card>
        <CardHeader title={<span className="font-mono">{view.session_id}</span>} actions={<EvidenceBadge status={view.evidence_status} />}
          description={`${view.challenge_id} · timing: ${view.timing} · detector view ${view.detector_view_schema} · feature contract ${view.feature_contract}`} />
        <CardBody className="grid gap-4 2xl:grid-cols-2 [&>*]:min-w-0">
          <KeyValue items={[
            ["Observation", `${view.observation_mode} (${view.observation_source ?? "unknown source"})`],
            ["Completion", view.completion_status],
            ["Completeness", view.data_completeness],
            ["Coverage", Object.entries(view.coverage).map(([k, v]) => `${k}: ${v}`).join(" · ") + (view.coverage_declared ? "" : " (inferred)")],
            ["Backend", String(view.collection?.["environment_backend"] ?? "not recorded")],
            ["Host clock", clock === null || clock === undefined ? "unverified" : Number(clock) === 0 ? "continuous" : `discontinuity of ${Number(clock).toFixed(1)} s (temporal features affected)`],
          ]} />
          <div>
            <h3 className="mb-1 text-xs font-medium text-fg-2">Contract features (descriptive values, no thresholds)</h3>
            <table className="w-full text-sm">
              <caption className="sr-only">Feature values</caption>
              <tbody className="divide-y divide-line">
                {view.features.map((f) => (
                  <tr key={f.name}>
                    <td className="py-1 font-mono text-xs">{f.name}</td>
                    <td className="py-1"><Badge tone="neutral" icon={false}>{f.kind.replace(/_/g, " ")}</Badge></td>
                    <td className="py-1 text-right font-mono text-xs tabular-nums">{f.value === null ? <span className="text-fg-3">missing: {f.missing_reason}</span> : String(f.value)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </CardBody>
      </Card>
      {seq !== null && /^\d+$/.test(seq) ? <EventInspector datasetId={datasetId} sessionId={view.session_id} seq={Number(seq)} /> : null}
      <Card>
        <CardHeader title={`Observations (${view.observations.length})`} description="Events as recorded by the challenge-side collector." level={3} />
        <EventTable events={view.observations} caption="Observed events" onSelect={select} selected={seq === null ? null : Number(seq)} />
      </Card>
      <Card>
        <CardHeader title={`Annotations (${view.annotations.length})`} description="Derived events; each points to the observation it was derived from." level={3} />
        <EventTable events={view.annotations} caption="Derived events" onSelect={select} selected={seq === null ? null : Number(seq)} />
      </Card>
    </div>
  );
}

export function SessionExplorerPage() {
  const { datasetId = "" } = useParams();
  const [params, setParams] = useSearchParams();
  const offset = Number(params.get("offset") ?? 0) || 0;
  const sessionId = params.get("session");
  const query = { completeness: params.get("completeness") ?? undefined, q: params.get("q") ?? undefined, offset, limit: PAGE };
  const list = useQuery({ queryKey: ["integrity", "sessions", datasetId, query], queryFn: () => api.integritySessions(datasetId, query), placeholderData: keepPreviousData });
  const detail = useQuery({ queryKey: ["integrity", "session", datasetId, sessionId], queryFn: () => api.integritySession(datasetId, sessionId ?? ""), enabled: !!sessionId });

  const update = (key: string, value: string | null) => {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value); else next.delete(key);
    if (key !== "offset" && key !== "session" && key !== "event") next.delete("offset");
    if (key === "session") next.delete("event");
    setParams(next, { replace: true });
  };

  return (
    <>
      <PageHeader eyebrow={<Link to="/integrity/datasets" className="hover:underline">Dataset Explorer</Link>} title="Session Explorer"
        description={<>Sessions of <span className="font-mono">{datasetId}</span>: observations, derived annotations, coverage and features. Oracle labels are not shown.</>} />
      <div className="space-y-4">
        <ResearchNotice />
        <form role="search" className="flex flex-wrap items-end gap-2" onSubmit={(e) => e.preventDefault()}>
          <label className="flex flex-col gap-1 text-xs text-fg-2">Search (session id or path)
            <input type="search" maxLength={200} defaultValue={query.q} onChange={(e) => update("q", e.target.value)} className={`${selectCls} w-56`} />
          </label>
          <label className="flex flex-col gap-1 text-xs text-fg-2">Completeness
            <select className={selectCls} value={query.completeness ?? ""} onChange={(e) => update("completeness", e.target.value)}>
              <option value="">All</option>{COMPLETENESS.map((c) => <option key={c} value={c}>{c}</option>)}
            </select>
          </label>
        </form>
        {list.isLoading ? <LoadingState /> : list.error || !list.data ? <ErrorState error={list.error} /> : list.data.total === 0 ? (
          <Card><EmptyState title="No sessions match" /></Card>
        ) : (
          <div className="grid gap-4 xl:grid-cols-[minmax(18rem,1fr)_minmax(0,2.4fr)]">
            <div className="min-w-0">
              <Card>
                <ul className="divide-y divide-line">
                  {list.data.items.map((s) => (
                    <li key={s.session_id}>
                      <button type="button" onClick={() => update("session", s.session_id)} aria-current={s.session_id === sessionId ? "true" : undefined}
                        className={`w-full px-3 py-2 text-left text-sm ${s.session_id === sessionId ? "bg-phantom-soft" : "hover:bg-elevated/60"}`}>
                        <div className="font-mono text-xs text-fg">{s.session_id}</div>
                        <div className="text-xs text-fg-2">{s.events} events · {s.completion_status} · {s.data_completeness}{s.missing.length ? ` · missing: ${s.missing.join(", ")}` : ""}</div>
                      </button>
                    </li>
                  ))}
                </ul>
              </Card>
              <div className="mt-2 flex items-center justify-between text-sm text-fg-2">
                <span aria-live="polite">{offset + 1}–{Math.min(offset + PAGE, list.data.total)} of {list.data.total}</span>
                <div className="flex gap-2">
                  <Button size="sm" disabled={offset === 0} onClick={() => update("offset", String(Math.max(0, offset - PAGE)))}>Previous</Button>
                  <Button size="sm" disabled={offset + PAGE >= list.data.total} onClick={() => update("offset", String(offset + PAGE))}>Next</Button>
                </div>
              </div>
            </div>
            <div className="min-w-0">
              {!sessionId ? <Notice>Select a session to inspect its observations.</Notice>
                : detail.isLoading ? <LoadingState label="Loading session" />
                : detail.error || !detail.data ? <ErrorState error={detail.error} />
                : <SessionDetail datasetId={datasetId} view={detail.data} />}
            </div>
          </div>
        )}
      </div>
    </>
  );
}
