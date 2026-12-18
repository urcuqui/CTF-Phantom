import { useQuery } from "@tanstack/react-query";
import { Card, CardBody, CardHeader, KeyValue, PageHeader } from "@/components/ui/Card";
import { ErrorState, LoadingState } from "@/components/ui/States";
import { ThemeSwitcher } from "@/components/layout/ThemeSwitcher";
import { useHealth } from "@/hooks/queries";
import { api } from "@/services/api";
import { fmtTimestamp } from "@/utils/format";

export function SettingsPage() {
  const health = useHealth();
  const ws = useQuery({ queryKey: ["workspace"], queryFn: api.workspace });
  return (
    <>
      <PageHeader eyebrow="System" title="Settings" description="Display preferences and the read-only environment of this Studio instance. The workspace is chosen when the Studio is launched." />
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader title="Appearance" />
          <CardBody><KeyValue items={[["Theme", <ThemeSwitcher key="t" />]]} /><p className="mt-3 text-xs text-fg-2">Stored in this browser only.</p></CardBody>
        </Card>
        <Card>
          <CardHeader title="Studio" />
          <CardBody>
            {health.isLoading ? <LoadingState /> : health.error || !health.data ? <ErrorState error={health.error} /> : (
              <KeyValue items={[
                ["Version", health.data.version],
                ["Evaluator", health.data.evaluator_version],
                ["Trace schemas", health.data.supported_trace_schemas.join(", ")],
                ["Mode", health.data.read_only ? "read-only (no writes, no execution)" : "unknown"],
                ["Network", "loopback only (127.0.0.1)"],
              ]} />
            )}
          </CardBody>
        </Card>
        <Card className="lg:col-span-2">
          <CardHeader title="Workspace" description="To browse a different directory, restart with: ctf-phantom studio --results-dir <path>" />
          <CardBody>
            {ws.isLoading ? <LoadingState /> : ws.error || !ws.data ? <ErrorState error={ws.error} /> : (
              <>
                <KeyValue items={[
                  ["Results directory", <code key="r" className="font-mono text-xs break-all">{ws.data.results_dir}</code>],
                  ["Exists", ws.data.exists ? "yes" : "no"],
                  ["Experiments", String(ws.data.experiment_count)],
                  ["External imports", `${ws.data.external_imports}${ws.data.external_imports_note ? ` — ${ws.data.external_imports_note}` : ""}`],
                  ["Last scan", fmtTimestamp(ws.data.scanned_at)],
                ]} />
                {ws.data.skipped.length ? (
                  <div className="mt-4">
                    <h3 className="mb-1 text-xs font-medium text-fg-2">Skipped entries</h3>
                    <ul className="space-y-0.5 text-sm">{ws.data.skipped.map((s) => <li key={s.name}><code className="font-mono text-xs">{s.name}</code> — {s.reason}</li>)}</ul>
                  </div>
                ) : null}
              </>
            )}
          </CardBody>
        </Card>
      </div>
    </>
  );
}
