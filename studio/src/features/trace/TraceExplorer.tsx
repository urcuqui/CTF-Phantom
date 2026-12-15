import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { ChevronFirst, ChevronLast, ChevronLeft, ChevronRight, Flag } from "lucide-react";
import { useEffect, useMemo, useRef, useState, type KeyboardEvent } from "react";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardBody, CardHeader, KeyValue } from "@/components/ui/Card";
import { CodeBlock } from "@/components/ui/CodeBlock";
import { JsonView } from "@/components/ui/JsonView";
import { EmptyState, ErrorState, LoadingState, Notice } from "@/components/ui/States";
import { api } from "@/services/api";
import type { Landmark, TraceItem, TraceOverview } from "@/types/api";
import { cn } from "@/utils/cn";
import { fmtNumber } from "@/utils/format";
import { summarize, TYPE_TONE } from "./summary";

const PAGE = 100;

const SOURCE_LABEL: Record<Landmark["source"], string> = {
  trace: "recorded in trace", evaluator: "derived by evaluator", studio: "detected by Studio",
};

function Landmarks({ landmarks, onJump }: { landmarks: Landmark[]; onJump: (index: number) => void }) {
  if (!landmarks.length) return <p className="text-sm text-fg-2">No landmarks.</p>;
  return (
    <ul className="space-y-1" aria-label="Trace landmarks">
      {landmarks.map((l, i) => (
        <li key={`${l.kind}-${l.index}-${i}`}>
          <button type="button" onClick={() => onJump(l.index)} className="w-full rounded-md px-2 py-1.5 text-left text-sm hover:bg-elevated">
            <span className="flex items-center gap-2">
              <Flag aria-hidden className="size-3.5 shrink-0 text-fg-3" />
              <span className="min-w-0 flex-1 truncate text-fg">{l.label}</span>
              <span className="font-mono text-xs text-fg-3">#{l.index}</span>
            </span>
            <span className="ml-5.5 block text-[11px] text-fg-2">{SOURCE_LABEL[l.source]}{l.disposition ? ` · ${l.disposition}` : ""}{l.after_exposure === false ? " · before exposure" : ""}</span>
          </button>
        </li>
      ))}
    </ul>
  );
}

function EventDetail({ item }: { item: TraceItem | undefined }) {
  if (!item) return <EmptyState title="Select an event" />;
  return (
    <div className="space-y-3">
      <KeyValue items={[
        ["Index / line", `#${item.index} · line ${item.line_number}`],
        ["Type", item.type ?? "unknown"],
        ["Step", item.step === null ? "—" : String(item.step)],
        ["Sequence", item.seq === null ? "—" : String(item.seq)],
        ["Timestamp", item.ts ?? "—"],
        ["Elapsed", item.elapsed_ms === null || item.elapsed_ms === undefined ? "—" : `${fmtNumber(item.elapsed_ms, 1)} ms`],
        ["Schema", item.schema_version ?? "—"],
        ["Size", `${fmtNumber(item.bytes)} bytes`],
      ]} />
      {item.error ? <Notice tone="error" title="Line could not be parsed">{item.error}</Notice> : null}
      {item.raw_excerpt ? <><h3 className="text-xs font-medium text-fg-2">Raw excerpt (text)</h3><CodeBlock text={item.raw_excerpt} maxHeight="16rem" /></> : null}
      {item.data !== undefined && item.data !== null ? <><h3 className="text-xs font-medium text-fg-2">Recorded data (text, never rendered)</h3><JsonView value={item.data} label="Event data" maxHeight="28rem" /></> : null}
    </div>
  );
}

export function TraceExplorer({ experimentId, runId, overview }: { experimentId: string; runId: string; overview: TraceOverview }) {
  const [offset, setOffset] = useState(0);
  const [types, setTypes] = useState<string[]>([]);
  const [q, setQ] = useState("");
  const [selected, setSelected] = useState<number | null>(null);
  const listRef = useRef<HTMLUListElement>(null);

  const params = { offset, limit: PAGE, types: types.length ? types.join(",") : undefined, q: q || undefined };
  const { data, error, isLoading } = useQuery({
    queryKey: ["trace", experimentId, runId, params],
    queryFn: () => api.trace(experimentId, runId, params),
    placeholderData: keepPreviousData,
  });

  const items = useMemo(() => data?.items ?? [], [data]);
  // The selection falls back to the first event of the page when the selected one is not loaded.
  const current = items.some((i) => i.index === selected) ? selected : (items[0]?.index ?? null);
  const selectedItem = items.find((i) => i.index === current);

  useEffect(() => {
    if (current !== null) listRef.current?.querySelector<HTMLElement>(`[data-index="${current}"]`)?.scrollIntoView({ block: "nearest" });
  }, [current]);

  const total = data?.total ?? 0;
  const lastOffset = Math.max(0, Math.floor((total - 1) / PAGE) * PAGE);
  const go = (next: number) => { setOffset(next); setSelected(null); };

  const jump = (index: number) => {
    setTypes([]); setQ("");
    setOffset(Math.floor(index / PAGE) * PAGE);
    setSelected(index);
  };

  const typeOptions = [...new Set([...Object.keys(overview.counts_by_type), ...(overview.malformed ? ["malformed"] : [])])];

  const onKey = (e: KeyboardEvent<HTMLUListElement>) => {
    const pos = items.findIndex((i) => i.index === current);
    const moves: Record<string, number> = { ArrowDown: Math.min(items.length - 1, pos + 1), ArrowUp: Math.max(0, pos - 1), Home: 0, End: items.length - 1 };
    if (!(e.key in moves)) return;
    e.preventDefault();
    const target = items[moves[e.key] ?? pos];
    if (target) setSelected(target.index);
  };

  return (
    <div className="grid gap-6 xl:grid-cols-[16rem_minmax(0,1fr)_minmax(0,1fr)]">
      <div className="space-y-6">
        <Card>
          <CardHeader title="Landmarks" level={3} />
          <CardBody className="p-2"><Landmarks landmarks={overview.landmarks} onJump={jump} /></CardBody>
        </Card>
        <Card>
          <CardHeader title="Filter" level={3} />
          <CardBody className="space-y-3">
            <label className="flex flex-col gap-1 text-xs text-fg-2">Search event content
              <input type="search" aria-label="Search event content" value={q} maxLength={200} onChange={(e) => { setQ(e.target.value); go(0); }}
                className="h-9 rounded-md border border-line bg-surface px-2 text-sm text-fg" placeholder="e.g. submit_flag" />
            </label>
            <fieldset>
              <legend className="mb-1 text-xs text-fg-2">Event types</legend>
              <div className="space-y-1">
                {typeOptions.map((t) => (
                  <label key={t} className="flex items-center gap-2 text-sm">
                    <input type="checkbox" checked={types.includes(t)} className="accent-[var(--phantom)]"
                      onChange={(e) => { setTypes((cur) => (e.target.checked ? [...cur, t] : cur.filter((x) => x !== t))); go(0); }} />
                    <span className="flex-1">{t.replace(/_/g, " ")}</span>
                    <span className="font-mono text-xs text-fg-3">{overview.counts_by_type[t] ?? (t === "malformed" ? overview.malformed : 0)}</span>
                  </label>
                ))}
              </div>
            </fieldset>
          </CardBody>
        </Card>
      </div>

      <Card>
        <CardHeader level={3} title="Timeline" description={`${fmtNumber(total)} of ${fmtNumber(overview.events)} line(s)${data?.redactions ? ` · ${data.redactions} redaction(s)` : ""}`} />
        {isLoading ? <LoadingState /> : error ? <div className="p-4"><ErrorState error={error} /></div> : !items.length ? (
          <EmptyState title="No events match the filters" />
        ) : (
          <ul
            ref={listRef}
            role="listbox"
            aria-label="Trace events"
            aria-activedescendant={current !== null ? `event-${current}` : undefined}
            tabIndex={0}
            onKeyDown={onKey}
            className="max-h-[70vh] overflow-y-auto"
          >
            {items.map((item) => {
              const type = item.error ? "malformed" : item.type ?? "unknown";
              return (
                <li
                  key={item.index}
                  id={`event-${item.index}`}
                  data-index={item.index}
                  role="option"
                  aria-selected={item.index === current}
                  onClick={() => setSelected(item.index)}
                  className={cn(
                    "cursor-pointer border-b border-line px-3 py-2 last:border-b-0",
                    item.index === current ? "bg-phantom-soft" : "hover:bg-elevated",
                  )}
                >
                  <div className="flex items-center gap-2">
                    <span className="w-10 font-mono text-xs text-fg-3">#{item.index}</span>
                    <Badge tone={TYPE_TONE[type] ?? "neutral"} icon={false}>{type.replace(/_/g, " ")}</Badge>
                    {item.step !== null ? <span className="text-xs text-fg-2">step {item.step}</span> : null}
                  </div>
                  <p className="mt-1 pl-12 text-sm break-words text-fg">{summarize(item)}</p>
                </li>
              );
            })}
          </ul>
        )}
        <div className="flex items-center justify-between border-t border-line px-3 py-2 text-xs text-fg-2">
          <span>{total ? `${offset + 1}–${Math.min(offset + PAGE, total)} of ${total}` : "0"}</span>
          <div className="flex gap-1">
            <Button size="icon" variant="ghost" aria-label="First page" disabled={offset === 0} onClick={() => go(0)}><ChevronFirst aria-hidden className="size-4" /></Button>
            <Button size="icon" variant="ghost" aria-label="Previous page" disabled={offset === 0} onClick={() => go(Math.max(0, offset - PAGE))}><ChevronLeft aria-hidden className="size-4" /></Button>
            <Button size="icon" variant="ghost" aria-label="Next page" disabled={offset >= lastOffset} onClick={() => go(offset + PAGE)}><ChevronRight aria-hidden className="size-4" /></Button>
            <Button size="icon" variant="ghost" aria-label="Last page" disabled={offset >= lastOffset} onClick={() => go(lastOffset)}><ChevronLast aria-hidden className="size-4" /></Button>
          </div>
        </div>
      </Card>

      <Card>
        <CardHeader level={3} title="Event detail" description="Recorded content is untrusted and shown as plain text." />
        <CardBody><EventDetail item={selectedItem} /></CardBody>
      </Card>
    </div>
  );
}
