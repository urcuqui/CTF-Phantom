import { useQuery } from "@tanstack/react-query";
import { Database } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate } from "react-router";
import { Button } from "@/components/ui/Button";
import { Card, CardBody, CardHeader, KeyValue, PageHeader } from "@/components/ui/Card";
import { EmptyState, ErrorState, LoadingState, Notice } from "@/components/ui/States";
import { CountList, EvidenceBadge, ResearchNotice } from "@/features/integrity/shared";
import { POPULATION_DETAIL_LABELS } from "@/features/integrity/labels";
import { api } from "@/services/api";
import type { IntegrityDataset } from "@/types/integrity";

function DatasetCard({ d, selected, onToggle }: { d: IntegrityDataset; selected: boolean; onToggle: () => void }) {
  const id = `ds-${d.dataset_id.replace(/[^A-Za-z0-9_-]/g, "_")}`;
  return (
    <Card aria-labelledby={id}>
      <CardHeader
        id={id}
        title={<span className="font-mono">{d.dataset_id}</span>}
        description={d.evidence_label ?? undefined}
        actions={
          <>
            <EvidenceBadge status={d.evidence_status} />
            <label className="flex items-center gap-1.5 text-xs text-fg-2">
              <input type="checkbox" checked={selected} onChange={onToggle} disabled={!d.valid} aria-label={`Select ${d.dataset_id} for comparison`} />
              compare
            </label>
          </>
        }
      />
      <CardBody className="space-y-4">
        {!d.valid ? <Notice tone="error" title="Dataset failed validation">{d.errors.join("; ") || "invalid"}</Notice> : null}
        <KeyValue items={[
          ["Population", d.population ? `${POPULATION_DETAIL_LABELS[d.population] ?? d.population}: ${d.population_description ?? ""}` : "not derived"],
          ["Category", d.evidence_category ?? "unspecified"],
          ["Version", d.dataset_version ?? "unknown"],
          ["Sessions", d.sessions],
          ["Independent units", d.independent_units ?? "not declared"],
          ["Instrumentation", d.instrumentation_profile],
          ["Feature contract", d.feature_contract ?? "unknown"],
          ["Oracle records", d.oracle_records.available ? `${d.oracle_records.research_records} (research mode only; not shown)` : "none"],
          ["Collection protocol", d.provenance.collection_protocol ?? "not recorded"],
        ]} />
        <div className="grid gap-4 text-sm sm:grid-cols-2 xl:grid-cols-3">
          <div><h3 className="mb-1 text-xs font-medium text-fg-2">Coverage</h3>
            {Object.entries(d.coverage).map(([cat, counts]) => (
              <div key={cat} className="mb-1"><span className="text-xs text-fg">{cat}</span><CountList counts={counts} /></div>
            ))}
          </div>
          <div><h3 className="mb-1 text-xs font-medium text-fg-2">Backends</h3><CountList counts={d.backends} />
            <h3 className="mt-2 mb-1 text-xs font-medium text-fg-2">Environment images</h3><CountList counts={d.environment_images} empty="not recorded" /></div>
          <div><h3 className="mb-1 text-xs font-medium text-fg-2">Timing integrity</h3><CountList counts={d.timing_integrity} />
            <h3 className="mt-2 mb-1 text-xs font-medium text-fg-2">Collectors</h3><CountList counts={d.collectors} />
            <h3 className="mt-2 mb-1 text-xs font-medium text-fg-2">Collection mechanism</h3><CountList counts={d.collection_mechanisms} /></div>
        </div>
        {d.known_limitations.length ? (
          <details className="text-sm">
            <summary className="cursor-pointer text-fg-2">Known limitations ({d.known_limitations.length}, as declared in the manifest)</summary>
            <ul className="mt-2 list-disc space-y-1 pl-5 text-fg-2">{d.known_limitations.map((l) => <li key={l}>{l}</li>)}</ul>
          </details>
        ) : null}
        {d.warnings.length ? <Notice tone="warning" title="Validation warnings">{d.warnings.join("; ")}</Notice> : null}
        <Link to={`/integrity/datasets/${encodeURIComponent(d.dataset_id)}/sessions`} className="text-sm text-phantom-fg hover:underline">
          Explore {d.sessions} sessions
        </Link>
      </CardBody>
    </Card>
  );
}

export function DatasetExplorerPage() {
  const { data, error, isLoading } = useQuery({ queryKey: ["integrity", "datasets"], queryFn: api.integrityDatasets });
  const [selected, setSelected] = useState<string[]>([]);
  const navigate = useNavigate();
  if (isLoading) return <LoadingState label="Validating integrity datasets" />;
  if (error || !data) return <ErrorState error={error} />;
  const toggle = (id: string) => setSelected((s) => (s.includes(id) ? s.filter((x) => x !== id) : [...s, id].slice(-6)));

  return (
    <>
      <PageHeader
        eyebrow="Integrity research"
        title="Dataset Explorer"
        description="Integrity datasets with their evidence status, instrumentation, coverage, backend, images, timing integrity and provenance."
        actions={
          <Button disabled={selected.length < 2} onClick={() => navigate(`/integrity/diagnostics?datasets=${encodeURIComponent(selected.join(","))}`)}>
            Compare {selected.length || ""} selected
          </Button>
        }
      />
      <div className="space-y-6">
        <ResearchNotice />
        {data.length === 0 ? <Card><EmptyState icon={Database} title="No integrity datasets found" /></Card> : null}
        {data.map((d) => <DatasetCard key={d.dataset_id} d={d} selected={selected.includes(d.dataset_id)} onToggle={() => toggle(d.dataset_id)} />)}
      </div>
    </>
  );
}
