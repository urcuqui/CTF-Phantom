import { Info } from "lucide-react";
import { useDefinitions } from "@/hooks/queries";
import { Tooltip } from "./Tooltip";

/** Info control that states the definition, numerator, denominator and population of a metric. */
export function MetricInfo({ metric }: { metric: string }) {
  const { data } = useDefinitions();
  const def = data?.metrics[metric];
  if (!def) return null;
  return (
    <Tooltip
      content={
        <div className="space-y-1">
          <p className="font-semibold">{def.label}</p>
          <p>{def.definition}</p>
          <p><span className="text-fg-2">Numerator:</span> {def.numerator}</p>
          <p><span className="text-fg-2">Denominator:</span> {def.denominator}</p>
          <p><span className="text-fg-2">Population:</span> {def.population}</p>
          <p><span className="text-fg-2">Exclusions:</span> {def.exclusions}</p>
          <p><span className="text-fg-2">Limitations:</span> {def.limitations}</p>
          <p className="text-fg-2">{def.reference}</p>
        </div>
      }
    >
      <button type="button" aria-label={`Definition of ${def.label}`} className="inline-flex rounded text-fg-3 hover:text-fg">
        <Info aria-hidden className="size-3.5" />
      </button>
    </Tooltip>
  );
}

export function StatTile({ label, value, hint, metric }: { label: string; value: React.ReactNode; hint?: React.ReactNode; metric?: string }) {
  return (
    <div className="rounded-lg border border-line bg-surface p-4">
      <div className="flex items-center gap-1.5 text-xs font-medium text-fg-2">
        {label}
        {metric ? <MetricInfo metric={metric} /> : null}
      </div>
      <div className="mt-1 text-2xl font-semibold tracking-tight text-fg tabular-nums">{value}</div>
      {hint ? <div className="mt-1 text-xs text-fg-2">{hint}</div> : null}
    </div>
  );
}
