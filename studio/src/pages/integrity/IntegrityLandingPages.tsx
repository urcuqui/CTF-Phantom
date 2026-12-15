import { useQuery } from "@tanstack/react-query";
import { FileText } from "lucide-react";
import { Link } from "react-router";
import { Card, CardHeader, PageHeader } from "@/components/ui/Card";
import { ErrorState, LoadingState, Notice } from "@/components/ui/States";
import { EvidenceBadge } from "@/features/integrity/shared";
import { POPULATION_DETAIL_LABELS } from "@/features/integrity/labels";
import { useDocuments } from "@/hooks/queries";
import { api } from "@/services/api";

/** Sessions entry point: choose a dataset, then browse its sessions in the Session Explorer. */
export function SessionsLandingPage() {
  const datasets = useQuery({ queryKey: ["integrity", "datasets"], queryFn: api.integrityDatasets });
  return (
    <>
      <PageHeader eyebrow="Integrity research" title="Sessions"
        description="Choose a dataset to browse its sessions, observations, annotations, features and evidence references." />
      {datasets.isLoading ? <LoadingState /> : datasets.error || !datasets.data ? <ErrorState error={datasets.error} /> : (
        datasets.data.length === 0 ? <Notice>No integrity datasets are configured. Start the Studio with --integrity-dir.</Notice> : (
          <Card>
            <ul className="divide-y divide-line">
              {datasets.data.map((d) => (
                <li key={d.dataset_id} className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 text-sm">
                  <div className="min-w-0">
                    {d.valid ? <Link className="font-mono text-xs hover:underline" to={`/integrity/datasets/${encodeURIComponent(d.dataset_id)}/sessions`}>{d.dataset_id}</Link>
                      : <span className="font-mono text-xs text-fg-3">{d.dataset_id} (invalid; not browsable)</span>}
                    <p className="text-xs text-fg-2">{POPULATION_DETAIL_LABELS[d.population ?? ""] ?? d.population ?? "—"} · {d.sessions} sessions · {d.independent_units ?? "?"} independent units</p>
                  </div>
                  <EvidenceBadge status={d.evidence_status} />
                </li>
              ))}
            </ul>
          </Card>
        )
      )}
    </>
  );
}

/** Research protocols and reports of the integrity line, rendered read-only by the documentation view. */
export function ProtocolsPage() {
  const { data, error, isLoading } = useDocuments();
  if (isLoading) return <LoadingState />;
  if (error || !data) return <ErrorState error={error} />;
  const docs = data.filter((d) => d.category === "integrity");
  return (
    <>
      <PageHeader eyebrow="Integrity research" title="Research Protocols"
        description="Protocols, registrations and reports that define how integrity evidence is collected and interpreted." />
      <Card>
        <CardHeader title="Available documents" />
        <ul className="divide-y divide-line">
          {docs.map((d) => (
            <li key={d.id} className="flex items-center gap-2 px-4 py-2.5 text-sm">
              <FileText aria-hidden className="size-4 text-fg-3" />
              {d.available ? <Link to={`/docs/${d.id}`} className="text-fg hover:underline">{d.title}</Link> : <span className="text-fg-3">{d.title} (not found)</span>}
            </li>
          ))}
        </ul>
      </Card>
    </>
  );
}
