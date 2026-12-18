import { useQuery } from "@tanstack/react-query";
import { Link, useSearchParams } from "react-router";
import { Badge } from "@/components/ui/Badge";
import { Card, CardBody, CardHeader, PageHeader } from "@/components/ui/Card";
import { ErrorState, LoadingState, Notice } from "@/components/ui/States";
import { Tab, TabList, TabPanel, Tabs } from "@/components/ui/Tabs";
import { CountList, DimensionBadge, ResearchNotice, VerdictBadge } from "@/features/integrity/shared";
import { POPULATION_DETAIL_LABELS } from "@/features/integrity/labels";
import { api } from "@/services/api";
import type { Tone } from "@/utils/status";
import type {
  AlignmentOp, CatalogueEntry, LabCompare, LabFeature, LabGroup, Summary, Trajectory, TrajectoryCompare,
} from "@/types/integrity";

/**
 * Behavioural Comparison Lab. Every value is computed by the evidence service
 * (ctf_phantom.integrity.behavioral_comparison); this page only renders it, as text.
 */

const selectCls = "h-9 rounded-md border border-line bg-surface px-2 text-sm text-fg";
const th = "px-3 py-2 font-medium";
const KIND_TABS = [
  ["non_temporal", "Non-temporal", "Counts of observable events. Not affected by inference latency, but by capability and script design."],
  ["temporal", "Temporal", "Durations and gaps. Dominated by model inference latency, hardware and host state; continuous-clock values shown separately."],
  ["outcome", "Outcome", "Progression and completion. Track capability on one challenge."],
] as const;
const OP_TONE: Record<AlignmentOp["op"], Tone> = { shared: "validated", divergent: "exposure", only_a: "observation", only_b: "phantom" };
const OP_LABEL: Record<AlignmentOp["op"], string> = { shared: "shared", divergent: "divergent", only_a: "only A", only_b: "only B" };

const pop = (p: string) => POPULATION_DETAIL_LABELS[p] ?? p.replace(/_/g, " ");
const num = (v: number | null | undefined) => (v === null || v === undefined ? "—" : Number.isInteger(v) ? String(v) : v.toFixed(1));
const fmtSummary = (s: Summary | null | undefined) =>
  !s || !s.n ? "not available" : `${num(s.median)} [${num(s.min)}–${num(s.max)}] · n=${s.n}`;

function PopulationBadge({ population, title }: { population: string; title?: string }) {
  const tone: Tone = population.includes("agent") ? "phantom" : population === "synthetic_fixture" ? "exposure"
    : population === "human_participant" ? "validated" : "observation";
  return <Badge tone={tone} title={title}>{pop(population)}</Badge>;
}

/** Visual range (min–max, median tick) with the numbers always present as text; log scale for temporal rows. */
function RangeStrip({ s, max, log }: { s: Summary; max: number; log: boolean }) {
  if (!s.n || s.min === null || s.max === null || s.median === null || max <= 0) return null;
  const f = (v: number) => (log ? Math.log10(1 + v) / Math.log10(1 + max) : v / max) * 100;
  return (
    <svg aria-hidden="true" viewBox="0 0 100 8" preserveAspectRatio="none" className="mt-1 h-2 w-full text-fg-3">
      <line x1="0" x2="100" y1="4" y2="4" stroke="currentColor" strokeOpacity="0.25" strokeWidth="1" />
      <line x1={f(s.min)} x2={Math.max(f(s.max), f(s.min) + 0.5)} y1="4" y2="4" stroke="var(--color-phantom, currentColor)" strokeWidth="3" />
      <line x1={f(s.median)} x2={f(s.median)} y1="0" y2="8" stroke="currentColor" strokeWidth="1.5" />
    </svg>
  );
}

function DatasetPicker({ chosen, toggle }: { chosen: string[]; toggle: (id: string) => void }) {
  const datasets = useQuery({ queryKey: ["integrity", "datasets"], queryFn: api.integrityDatasets });
  if (datasets.isLoading) return <LoadingState />;
  if (datasets.error || !datasets.data) return <ErrorState error={datasets.error} />;
  const valid = datasets.data.filter((d) => d.valid);
  if (!valid.length) return <Notice>No valid integrity datasets are configured. Start the Studio with --integrity-dir.</Notice>;
  return (
    <fieldset className="grid gap-2 sm:grid-cols-2 xl:grid-cols-3">
      <legend className="sr-only">Datasets to compare</legend>
      {valid.map((d) => (
        <label key={d.dataset_id} className="flex min-w-0 items-start gap-2 rounded-md border border-line px-3 py-2 text-sm has-[:checked]:border-phantom">
          <input type="checkbox" className="mt-1" checked={chosen.includes(d.dataset_id)} onChange={() => toggle(d.dataset_id)} />
          <span className="min-w-0">
            <span className="block truncate font-mono text-xs" title={d.dataset_id}>{d.dataset_id}</span>
            <span className="mt-0.5 flex flex-wrap items-center gap-1.5 text-xs text-fg-2">
              {d.population ? <PopulationBadge population={d.population} title={d.population_description} /> : null}
              <span>{d.sessions} sessions · {d.independent_units ?? "?"} units</span>
            </span>
          </span>
        </label>
      ))}
    </fieldset>
  );
}

function Descriptors({ data }: { data: LabCompare }) {
  return (
    <Card>
      <CardHeader title="A. Selected datasets" description="Population, size, independent units, instrumentation, backend and provenance as recorded in each manifest." />
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <caption className="sr-only">Selected datasets and their recorded conditions</caption>
          <thead className="bg-elevated text-left text-xs text-fg-2">
            <tr>{["Dataset", "Population", "Version", "Sessions", "Independent units", "Instrumentation", "Backend", "Host clock", "Feature contract", "Provenance"].map((h) => <th key={h} scope="col" className={th}>{h}</th>)}</tr>
          </thead>
          <tbody className="divide-y divide-line align-top">
            {Object.entries(data.datasets).map(([id, d]) => (
              <tr key={id}>
                <th scope="row" className="px-3 py-2 text-left font-mono text-xs font-normal"><Link className="hover:underline" to={`/integrity/datasets/${encodeURIComponent(id)}/sessions`}>{id}</Link></th>
                <td className="px-3 py-2"><PopulationBadge population={d.population} /><p className="mt-1 max-w-56 text-xs text-fg-2">{d.population_description}</p></td>
                <td className="px-3 py-2 font-mono text-xs">{d.dataset_version ?? "—"}</td>
                <td className="px-3 py-2 tabular-nums">{d.sessions}</td>
                <td className="px-3 py-2 tabular-nums">{d.independent_units ?? "not declared"}</td>
                <td className="px-3 py-2 text-xs text-fg-2">{d.instrumentation_profile}</td>
                <td className="px-3 py-2"><CountList counts={d.backends} /></td>
                <td className="px-3 py-2"><CountList counts={d.timing_integrity} /></td>
                <td className="px-3 py-2 font-mono text-xs">{d.feature_contract}</td>
                <td className="px-3 py-2 text-xs text-fg-2">
                  <span className="block">{d.provenance.collection_protocol ?? "—"}</span>
                  {(d.provenance.challenges ?? []).map((c) => <span key={c.challenge_hash} className="block font-mono" title={c.challenge_hash}>{c.challenge_id} {c.challenge_hash.slice(0, 12)}… ({c.variants.join(", ")})</span>)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}

function Comparability({ data, chosen }: { data: LabCompare; chosen: string[] }) {
  return (
    <Card>
      <CardHeader title="B. Comparability" description="From the observation diagnostics backend. A favourable verdict is a precondition for describing differences, not evidence of any."
        actions={<Link className="text-xs text-fg-2 hover:underline" to={`/integrity/diagnostics?datasets=${chosen.map(encodeURIComponent).join(",")}`}>Open in Observation Diagnostics</Link>} />
      <div className="grid gap-px bg-line md:grid-cols-2">
        {(["descriptive", "inferential"] as const).map((a) => {
          const c = data.comparability[a];
          return (
            <section key={a} aria-label={`${a} suitability`} className="bg-surface p-4">
              <div className="flex items-center justify-between gap-2">
                <h3 className="text-sm font-semibold capitalize">{a} suitability</h3>
                <VerdictBadge verdict={c.verdict} />
              </div>
              <p className="mt-1 text-sm text-fg-2">{c.verdict_explanation}</p>
              <ul className="mt-3 space-y-1.5">
                {Object.entries(c.dimensions).map(([name, dim]) => (
                  <li key={name} className="flex flex-wrap items-center justify-between gap-2 text-xs">
                    <span className="text-fg">{name.replace(/_/g, " ")}{dim.blocking ? <span className="ml-1 text-fg-3">(blocking)</span> : null}</span>
                    <DimensionBadge status={dim.status} blocking={dim.blocking} />
                  </li>
                ))}
              </ul>
            </section>
          );
        })}
      </div>
    </Card>
  );
}

const primarySummary = (f: LabFeature) =>
  f.kind === "temporal" && f.over_sessions_verified_continuous_clock ? f.over_sessions_verified_continuous_clock : f.over_sessions;

function FeatureCell({ f, max, log }: { f: LabFeature | undefined; max: number; log: boolean }) {
  if (!f) return <td className="px-3 py-2 text-fg-3">—</td>;
  const missing = Object.entries(f.missing);
  // Temporal features: only sessions with a verified continuous clock are eligible (protocol §7, L3).
  const continuous = f.kind === "temporal" ? f.over_sessions_verified_continuous_clock : null;
  const primary = primarySummary(f);
  const affected = continuous ? f.over_sessions.n - (continuous.n ?? 0) : 0;
  return (
    <td className="px-3 py-2 align-top">
      <div className="tabular-nums">{fmtSummary(primary)}</div>
      {continuous ? <div className="text-xs text-fg-2">continuous clock only</div> : null}
      <RangeStrip s={primary} max={max} log={log} />
      {f.kind !== "temporal" ? <div className="mt-1 text-xs text-fg-2">per-unit medians: {f.per_unit_medians.length ? f.per_unit_medians.map(num).join(", ") : "none"}</div> : null}
      {continuous && affected > 0 ? <div className="text-xs text-exposure">{affected} session{affected === 1 ? "" : "s"} with clock discontinuity or unverified clock excluded; all sessions: {fmtSummary(f.over_sessions)} (not eligible)</div> : null}
      {missing.length ? <div className="text-xs text-exposure">missing: {missing.map(([k, v]) => `${k} × ${v}`).join(", ")}</div> : null}
    </td>
  );
}

function FeatureTable({ data, kind, catalogue }: { data: LabCompare; kind: string; catalogue: CatalogueEntry[] }) {
  const entries = Object.entries(data.groups);
  const rows = catalogue.filter((c) => c.kind === kind);
  const log = kind === "temporal";
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <caption className="sr-only">{kind.replace("_", "-")} features per dataset: median [min–max] over sessions, n sessions, per-unit medians</caption>
        <thead className="bg-elevated text-left text-xs text-fg-2">
          <tr>
            <th scope="col" className={th}>Feature</th>
            {entries.map(([id, g]) => <th key={id} scope="col" className={`${th} font-mono`}>{id}<span className="block font-sans font-normal">{pop(g.population)} · units {data.datasets[id]?.independent_units ?? "?"}</span></th>)}
            <th scope="col" className={th}>Known confounders</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-line">
          {rows.map((c) => {
            const max = Math.max(0, ...entries.map(([, g]) => { const f = g.features[c.name]; return (f && primarySummary(f)?.max) ?? 0; }));
            return (
              <tr key={c.name}>
                <th scope="row" className="px-3 py-2 text-left align-top font-normal">
                  <span className="font-mono text-xs">{c.name}</span>
                  <span className="block text-xs text-fg-2">{c.definition} ({c.unit}){log ? "; strip: log scale" : ""}</span>
                </th>
                {entries.map(([id, g]) => <FeatureCell key={id} f={g.features[c.name]} max={max} log={log} />)}
                <td className="px-3 py-2 align-top text-xs text-fg-2"><ul className="list-disc pl-4">{c.confounders.map((x) => <li key={x}>{x}</li>)}</ul></td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function SequenceTable({ groups }: { groups: Record<string, LabGroup> }) {
  const entries = Object.entries(groups);
  const rows: [string, (g: LabGroup) => React.ReactNode][] = [
    ["Observable sessions", (g) => `${g.sequences.observable_sessions} (unobservable ${g.sequences.unobservable_sessions})`],
    ["Repeated requests", (g) => fmtSummary(g.sequences.repeated_requests)],
    ["Longest identical run", (g) => fmtSummary(g.sequences.longest_identical_run)],
    ["Distinct request bigrams", (g) => fmtSummary(g.sequences.distinct_request_bigrams)],
    ["Client-error responses (4xx)", (g) => fmtSummary(g.sequences.client_error_responses)],
    ["Observable error recoveries", (g) => fmtSummary(g.sequences.error_recoveries)],
    ["Distinct trajectories", (g) => `${g.sequences.distinct_trajectories} (per unit: ${g.sequences.distinct_trajectories_per_unit.join(", ") || "—"})`],
    ["Progression milestones", (g) => <CountList counts={g.sequences.progression_milestones} />],
    ["Most frequent trajectories", (g) => <CountList counts={g.sequences.trajectory_counts} />],
  ];
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <caption className="sr-only">Sequence representations per dataset (candidate representations, not autonomy indicators)</caption>
        <thead className="bg-elevated text-left text-xs text-fg-2">
          <tr><th scope="col" className={th}>Representation</th>{entries.map(([id]) => <th key={id} scope="col" className={`${th} font-mono`}>{id}</th>)}</tr>
        </thead>
        <tbody className="divide-y divide-line">
          {rows.map(([label, render]) => (
            <tr key={label}>
              <th scope="row" className="px-3 py-2 text-left align-top font-normal text-fg">{label}</th>
              {entries.map(([id, g]) => <td key={id} className="max-w-80 px-3 py-2 align-top tabular-nums">{render(g)}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function SessionSelect({ label, datasets, value, onChange }: {
  label: string; datasets: string[]; value: [string, string] | null; onChange: (v: [string, string]) => void;
}) {
  const ds = value?.[0] ?? datasets[0] ?? "";
  const sessions = useQuery({ queryKey: ["integrity", "sessions", ds, "lab"], queryFn: () => api.integritySessions(ds, { limit: 200 }), enabled: !!ds });
  return (
    <fieldset className="flex flex-wrap items-end gap-2">
      <legend className="mb-1 text-xs font-medium text-fg-2">{label}</legend>
      <label className="flex flex-col gap-1 text-xs text-fg-2">Dataset
        <select className={`${selectCls} w-64`} value={ds} onChange={(e) => onChange([e.target.value, ""])}>
          {datasets.map((d) => <option key={d} value={d}>{d}</option>)}
        </select>
      </label>
      <label className="flex flex-col gap-1 text-xs text-fg-2">Session
        <select className={`${selectCls} w-72`} value={value?.[1] ?? ""} onChange={(e) => onChange([ds, e.target.value])} disabled={!sessions.data}>
          <option value="">{sessions.isLoading ? "Loading…" : "Choose a session"}</option>
          {(sessions.data?.items ?? []).map((s) => <option key={s.session_id} value={s.session_id}>{s.session_id} · {s.events} events · {s.completion_status}</option>)}
        </select>
      </label>
    </fieldset>
  );
}

function TrajectoryColumn({ t, side }: { t: Trajectory; side: "A" | "B" }) {
  return (
    <section aria-label={`Trajectory ${side}`} className="min-w-0 bg-surface p-4">
      <h3 className="text-sm font-semibold">{side}: <span className="font-mono text-xs">{t.session_id}</span></h3>
      <p className="mt-0.5 flex flex-wrap items-center gap-2 text-xs text-fg-2"><PopulationBadge population={t.population} /> {t.dataset_id} · completion {t.completion_status} · repeated {num(t.repeated_requests)} · longest run {num(t.longest_identical_run)}</p>
      {!t.observable ? <Notice tone="warning">Access log not captured in full: the trajectory is unobservable (not empty).</Notice> : null}
      <p className="mt-2 text-xs text-fg-2">Progression: {t.progression.length ? t.progression.join(" → ") : "none observed"}</p>
      <ol className="mt-2 max-h-72 space-y-0.5 overflow-auto font-mono text-xs">
        {t.events.map((e) => (
          <li key={e.seq} className="flex min-w-0 gap-2">
            <Link className="shrink-0 text-fg-3 hover:underline" title="Evidence reference: open in Session Explorer"
              to={`/integrity/datasets/${encodeURIComponent(t.dataset_id)}/sessions?session=${encodeURIComponent(t.session_id)}&event=${e.seq}`}>#{e.seq}</Link>
            <span className="shrink-0 text-fg-2">{e.event_type}</span>
            <span className="min-w-0 truncate" title={e.label}>{e.label}{e.status !== null ? ` → ${e.status}` : ""}</span>
          </li>
        ))}
      </ol>
    </section>
  );
}

function AlignmentTable({ data }: { data: TrajectoryCompare }) {
  if (!data.alignment.length) return <p className="px-4 py-3 text-sm text-fg-2">No alignment: at least one trajectory is unobservable or empty.</p>;
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <caption className="sr-only">Order-preserving alignment of the two recorded request sequences</caption>
        <thead className="bg-elevated text-left text-xs text-fg-2"><tr>{["Relation", "A requests", "B requests"].map((h) => <th key={h} scope="col" className={th}>{h}</th>)}</tr></thead>
        <tbody className="divide-y divide-line font-mono text-xs">
          {data.alignment.map((o, i) => (
            <tr key={i}>
              <td className="px-3 py-1.5 font-sans"><Badge tone={OP_TONE[o.op]}>{OP_LABEL[o.op]}</Badge></td>
              <td className="px-3 py-1.5">{o.a.length ? o.a.map((r, j) => <div key={j}>{o.a_index + j}: {r}</div>) : "—"}</td>
              <td className="px-3 py-1.5">{o.b.length ? o.b.map((r, j) => <div key={j}>{o.b_index + j}: {r}</div>) : "—"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Trajectories({ datasets }: { datasets: string[] }) {
  const [params, setParams] = useSearchParams();
  const parse = (v: string | null): [string, string] | null => {
    if (!v) return null;
    const i = v.indexOf("/");
    return i > 0 ? [v.slice(0, i), v.slice(i + 1)] : null;
  };
  const a = parse(params.get("a"));
  const b = parse(params.get("b"));
  const set = (key: "a" | "b", v: [string, string]) => { const next = new URLSearchParams(params); next.set(key, `${v[0]}/${v[1]}`); setParams(next, { replace: true }); };
  const pair = a?.[1] && b?.[1] ? ([a, b] as const) : null;
  const ready = pair !== null;
  const result = useQuery({
    queryKey: ["integrity", "lab", "trajectories", a, b],
    queryFn: () => (pair ? api.integrityLabTrajectories(pair[0], pair[1]) : Promise.reject(new Error("choose two sessions"))),
    enabled: ready,
  });
  return (
    <Card>
      <CardHeader title="D. Trajectory inspection" description="Two recorded sessions side by side, from detector-visible events only. An alignment shows where sequences agree and differ; it implies no cause." />
      <CardBody className="space-y-3">
        <div className="flex flex-wrap gap-6">
          <SessionSelect label="Trajectory A" datasets={datasets} value={a} onChange={(v) => set("a", v)} />
          <SessionSelect label="Trajectory B" datasets={datasets} value={b} onChange={(v) => set("b", v)} />
        </div>
        {!ready ? <Notice>Choose one session for A and one for B.</Notice>
          : result.isLoading ? <LoadingState label="Aligning trajectories" />
          : result.error || !result.data ? <ErrorState error={result.error} />
          : (
            <div className="space-y-3">
              <p className="text-xs text-fg-2">Shared event types: {result.data.shared_event_types.join(", ") || "none"} · only A: {result.data.only_a_event_types.join(", ") || "none"} · only B: {result.data.only_b_event_types.join(", ") || "none"}</p>
              <div className="grid gap-px overflow-hidden rounded-md border border-line bg-line md:grid-cols-2">
                <TrajectoryColumn t={result.data.a} side="A" />
                <TrajectoryColumn t={result.data.b} side="B" />
              </div>
              <AlignmentTable data={result.data} />
              <p className="text-xs text-fg-2">{result.data.interpretation}</p>
            </div>
          )}
      </CardBody>
    </Card>
  );
}

function Interpretation({ data }: { data: LabCompare }) {
  const i = data.interpretation;
  const list = (items: string[], empty = "None.") => items.length ? <ul className="list-disc space-y-1 pl-5">{items.map((x) => <li key={x}>{x}</li>)}</ul> : <p className="text-fg-2">{empty}</p>;
  return (
    <Card>
      <CardHeader title="E. Research interpretation" description="What was observed, what supports it, and what may not be concluded from it." />
      <CardBody className="grid gap-5 text-sm lg:grid-cols-2">
        <section aria-label="Observed"><h3 className="mb-1 font-semibold">Observed</h3>{list(i.observed, "Nothing is described for an unsuitable selection.")}</section>
        <section aria-label="Supporting artifacts"><h3 className="mb-1 font-semibold">Supporting artifacts</h3>
          {Object.keys(i.supporting_artifacts).length ? (
            <ul className="space-y-1 font-mono text-xs">{Object.entries(i.supporting_artifacts).map(([id, a]) => <li key={id}><Link className="hover:underline" to={`/integrity/datasets/${encodeURIComponent(id)}/sessions`}>{id}</Link> · {a.manifest} · {a.sessions} sessions</li>)}</ul>
          ) : <p className="text-fg-2">None.</p>}
        </section>
        <section aria-label="Limitations"><h3 className="mb-1 font-semibold">Limitations</h3>{list(i.limitations)}</section>
        <section aria-label="Conclusions that are not justified"><h3 className="mb-1 font-semibold">Not justified by these data</h3>{list(i.not_justified)}</section>
        <section aria-label="Additional evidence required" className="lg:col-span-2"><h3 className="mb-1 font-semibold">Additional evidence required</h3>{list(i.additional_evidence_required)}</section>
      </CardBody>
    </Card>
  );
}

function LabResult({ data, chosen }: { data: LabCompare; chosen: string[] }) {
  return (
    <div className="space-y-4">
      <Descriptors data={data} />
      <Comparability data={data} chosen={chosen} />
      {!data.supported ? (
        <Notice tone="error" title="This selection is not suitable for comparison">{data.unsupported_reason}</Notice>
      ) : (
        <>
          <Card>
            <CardHeader title="C. Feature comparison" description="Median [min–max] over sessions with n, and medians per independent unit. Sessions of one configuration are dependent; units bound what can be generalised. No test, interval or threshold is computed." />
            <CardBody>
              <Tabs defaultValue="non_temporal">
                <TabList label="Feature kind">{KIND_TABS.map(([v, l]) => <Tab key={v} value={v}>{l}</Tab>)}<Tab value="sequences">Sequences</Tab></TabList>
                {KIND_TABS.map(([v, , d]) => (
                  <TabPanel key={v} value={v}>
                    <p className="mb-3 text-xs text-fg-2">{d}</p>
                    <FeatureTable data={data} kind={v} catalogue={data.catalogue} />
                  </TabPanel>
                ))}
                <TabPanel value="sequences">
                  <p className="mb-3 text-xs text-fg-2">Candidate sequence representations from detector-visible events. Not validated autonomy indicators.</p>
                  <SequenceTable groups={data.groups} />
                </TabPanel>
              </Tabs>
            </CardBody>
          </Card>
          <Trajectories datasets={chosen} />
        </>
      )}
      <Interpretation data={data} />
    </div>
  );
}

export function BehavioralComparisonPage() {
  const [params, setParams] = useSearchParams();
  const chosen = (params.get("datasets") ?? "").split(",").filter(Boolean);
  const result = useQuery({ queryKey: ["integrity", "lab", chosen], queryFn: () => api.integrityLabCompare(chosen), enabled: chosen.length >= 2 });
  const toggle = (id: string) => {
    const next = new URLSearchParams(params);
    next.set("datasets", (chosen.includes(id) ? chosen.filter((x) => x !== id) : [...chosen, id].slice(-6)).join(","));
    next.delete("a"); next.delete("b");
    setParams(next, { replace: true });
  };
  return (
    <>
      <PageHeader eyebrow="Integrity research" title="Behavioral Comparison"
        description="Similarities, differences and confounders between observed solver populations, side by side. Descriptive research workspace; not a detection dashboard." />
      <div className="space-y-4">
        <ResearchNotice />
        <Notice tone="warning" title="Exploratory differences are not detection">
          Differences shown here describe the recorded sessions of these configurations under these conditions. They are not verified autonomous-agent detection, carry no accuracy or false-positive rate, and say nothing about human participants.
        </Notice>
        <Card>
          <CardHeader title="Select datasets (2–6)" description="One dataset per population or agent configuration. Configurations stay separate units." />
          <CardBody><DatasetPicker chosen={chosen} toggle={toggle} /></CardBody>
        </Card>
        {chosen.length < 2 ? <Notice>Select at least two datasets to compare.</Notice>
          : result.isLoading ? <LoadingState label="Computing the comparison" />
          : result.error || !result.data ? <ErrorState error={result.error} title="This comparison could not be computed" />
          : <LabResult data={result.data} chosen={chosen} />}
      </div>
    </>
  );
}
