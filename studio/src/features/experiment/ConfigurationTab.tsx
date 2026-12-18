import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Card, CardBody, CardHeader } from "@/components/ui/Card";
import { CodeBlock } from "@/components/ui/CodeBlock";
import { CopyButton, DownloadButton } from "@/components/ui/CopyButton";
import { ErrorState, LoadingState, Notice } from "@/components/ui/States";
import { api } from "@/services/api";
import { cn } from "@/utils/cn";

export function ConfigurationTab({ id }: { id: string }) {
  const { data, error, isLoading } = useQuery({ queryKey: ["configuration", id], queryFn: () => api.configuration(id) });
  const [format, setFormat] = useState<"yaml" | "json">("yaml");
  if (isLoading) return <LoadingState />;
  if (error || !data) return <ErrorState error={error} title="Configuration unavailable" />;
  const text = format === "yaml" ? data.yaml : data.json;
  return (
    <div className="space-y-4">
      <Notice>
        Source: {data.source}. Read-only: the Studio cannot edit or launch experiments.
        {data.redactions ? ` ${data.redactions} value(s) matching secret patterns were redacted.` : ""}
      </Notice>
      <Card>
        <CardHeader
          title="Experiment configuration"
          actions={
            <>
              <div role="radiogroup" aria-label="Format" className="inline-flex rounded-md border border-line p-0.5 text-xs">
                {(["yaml", "json"] as const).map((f) => (
                  <button key={f} type="button" role="radio" aria-checked={format === f} onClick={() => setFormat(f)}
                    className={cn("rounded px-2 py-1 uppercase", format === f ? "bg-phantom-soft text-phantom-fg" : "text-fg-2")}>{f}</button>
                ))}
              </div>
              <CopyButton text={text} />
              <DownloadButton text={text} filename={`${id}.config.${format}`} mime={format === "yaml" ? "application/yaml" : "application/json"} />
            </>
          }
        />
        <CardBody><CodeBlock text={text} label={`Configuration (${format})`} maxHeight="40rem" /></CardBody>
      </Card>
      {data.run_order ? (
        <Card>
          <CardHeader title="Run order" description="Recorded (repetition, variant) execution order" />
          <CardBody>
            <ol className="flex flex-wrap gap-1.5 font-mono text-xs">
              {data.run_order.map(([rep, variant], i) => (
                <li key={i} className="rounded border border-line bg-sunken px-1.5 py-0.5">{i + 1}. r{rep} · {variant}</li>
              ))}
            </ol>
          </CardBody>
        </Card>
      ) : null}
    </div>
  );
}
