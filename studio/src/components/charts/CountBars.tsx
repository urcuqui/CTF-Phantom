import { statusLabel, toneFor, type StatusKind } from "@/utils/status";
import { cn } from "@/utils/cn";

const FILL: Record<string, string> = {
  neutral: "bg-fg-3", phantom: "bg-phantom", observation: "bg-observation", exposure: "bg-exposure",
  validated: "bg-validated", error: "bg-error",
};

/**
 * Horizontal count bars. Every bar carries its count and label as text, so the list doubles as the
 * accessible alternative; no information is encoded by colour alone.
 */
export function CountBars({ counts, kind, label }: { counts: Record<string, number>; kind: StatusKind; label: string }) {
  const entries = Object.entries(counts).sort((a, b) => b[1] - a[1]);
  const max = Math.max(1, ...entries.map(([, v]) => v));
  if (!entries.length) return <p className="text-sm text-fg-2">No data recorded.</p>;
  return (
    <ul aria-label={label} className="space-y-2">
      {entries.map(([key, value]) => (
        <li key={key} className="text-sm">
          <div className="flex justify-between gap-2">
            <span className="text-fg">{statusLabel(key)}</span>
            <span className="font-mono tabular-nums text-fg-2">{value}</span>
          </div>
          <div className="mt-1 h-1.5 rounded-full bg-elevated" aria-hidden>
            <div className={cn("h-1.5 rounded-full", FILL[toneFor(kind, key)])} style={{ width: `${(value / max) * 100}%` }} />
          </div>
        </li>
      ))}
    </ul>
  );
}
