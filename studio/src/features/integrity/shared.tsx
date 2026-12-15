import { Badge } from "@/components/ui/Badge";
import { Notice } from "@/components/ui/States";
import type { Tone } from "@/utils/status";
import type { Counts } from "@/types/integrity";

/** Every value from the integrity API is rendered as text (React escapes it); nothing is rendered as HTML. */

const EVIDENCE: Record<string, Tone> = {
  synthetic: "exposure", scripted: "observation", empirical: "neutral", historical: "neutral",
  missing: "error", unvalidated: "error", unknown: "neutral",
};
const VERDICT: Record<string, Tone> = {
  experimentally_matched: "validated", comparable_with_limitations: "exposure", not_suitable: "error", single_group: "neutral",
};
const MATURITY: Record<string, Tone> = {
  pending: "neutral", implemented: "observation", "software-tested": "observation",
  "experimentally evaluated": "phantom", "empirically validated": "validated", blocked: "error",
};

const label = (v: string) => v.replace(/_/g, " ");

export function EvidenceBadge({ status }: { status: string }) {
  return <Badge tone={EVIDENCE[status] ?? "neutral"} title="Evidence status of the dataset">{label(status)}</Badge>;
}

export function VerdictBadge({ verdict }: { verdict: string }) {
  return <Badge tone={VERDICT[verdict] ?? "neutral"} title="Comparability verdict (suitability of observations, not detection evidence)">{label(verdict)}</Badge>;
}

export function MaturityBadge({ status }: { status: string }) {
  return <Badge tone={MATURITY[status] ?? "neutral"}>{status}</Badge>;
}

export function DimensionBadge({ status, blocking }: { status: string; blocking: boolean }) {
  const ok = status === "match" || status === "units_available";
  const tone: Tone = ok ? "validated" : status === "unverified" ? "neutral" : blocking ? "error" : "exposure";
  return <Badge tone={tone}>{label(status)}</Badge>;
}

export function CountList({ counts, empty = "none recorded" }: { counts: Counts | undefined; empty?: string }) {
  const entries = Object.entries(counts ?? {});
  if (!entries.length) return <span className="text-fg-3">{empty}</span>;
  return (
    <ul className="space-y-0.5">
      {entries.map(([k, v]) => (
        <li key={k} className="flex min-w-0 items-baseline gap-2">
          <span className="min-w-0 truncate font-mono text-xs" title={k}>{k}</span>
          <span className="shrink-0 text-xs text-fg-2 tabular-nums">× {v}</span>
        </li>
      ))}
    </ul>
  );
}

export function ResearchNotice() {
  return (
    <Notice title="Research evidence, not detection results">
      These views describe what was observed and whether datasets are suitable for an analysis. No detector is
      validated, no threshold is defined, and no human participant data exists. Oracle labels are not shown here.
    </Notice>
  );
}
