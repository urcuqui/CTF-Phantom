import type { Rate as RateT } from "@/types/api";
import { fmtCI, pct, UNKNOWN } from "@/utils/format";

/** k/n with rate and Wilson 95% CI. An empty or missing denominator is shown as undefined, not 0%. */
export function RateValue({ rate, compact = false }: { rate: RateT | null | undefined; compact?: boolean }) {
  if (!rate) return <span className="text-fg-3" title="not applicable or unavailable">{UNKNOWN}</span>;
  if (rate.n === 0 || rate.rate === null) {
    return (
      <span className="text-fg-2" title="empty denominator: the rate is undefined">
        <span className="font-mono tabular-nums">{rate.k}/{rate.n}</span> <span className="text-xs">undefined</span>
      </span>
    );
  }
  return (
    <span className="whitespace-nowrap">
      <span className="font-mono tabular-nums">{rate.k}/{rate.n}</span>{" "}
      <span className="font-medium tabular-nums">{pct(rate.rate)}</span>
      {compact ? null : <span className="ml-1 text-xs text-fg-2 tabular-nums">95% CI {fmtCI(rate.ci95)}</span>}
    </span>
  );
}

export function Unknown({ title = "unknown / not recorded" }: { title?: string }) {
  return <span className="text-fg-3" title={title}>{UNKNOWN}<span className="sr-only">{title}</span></span>;
}
