import { Bar, BarChart, CartesianGrid, ErrorBar, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { Rate } from "@/types/api";
import { fmtCI, pct } from "@/utils/format";

export interface RatePoint {
  label: string;
  rate: Rate | null | undefined;
}

/**
 * Rates with Wilson 95% intervals. Points with an undefined rate are omitted from the chart and
 * listed as such; the table next to the chart remains the authoritative, accessible representation.
 */
export function RateChart({ points, title, color = "var(--observation)" }: { points: RatePoint[]; title: string; color?: string }) {
  const data = points
    .filter((p) => p.rate && p.rate.n > 0 && p.rate.rate !== null)
    .map((p) => {
      const r = p.rate as Rate;
      const value = (r.rate ?? 0) * 100;
      const ci = r.ci95 ? [value - r.ci95[0] * 100, r.ci95[1] * 100 - value] : [0, 0];
      return { label: p.label, value, ci, text: `${r.k}/${r.n} = ${pct(r.rate)} ${fmtCI(r.ci95)}` };
    });
  const undefinedLabels = points.filter((p) => !p.rate || p.rate.n === 0 || p.rate.rate === null).map((p) => p.label);
  return (
    <figure className="space-y-2">
      <figcaption className="text-xs font-medium text-fg-2">{title} (bars: rate; whiskers: Wilson 95% CI)</figcaption>
      {data.length ? (
        <div className="h-56" role="img" aria-label={`${title}: ${data.map((d) => `${d.label} ${d.text}`).join("; ")}`}>
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={data} margin={{ top: 8, right: 8, bottom: 4, left: -12 }}>
              <CartesianGrid stroke="var(--chart-grid)" vertical={false} />
              <XAxis dataKey="label" tick={{ fill: "var(--text-2)", fontSize: 11 }} stroke="var(--border)" />
              <YAxis domain={[0, 100]} unit="%" tick={{ fill: "var(--text-2)", fontSize: 11 }} stroke="var(--border)" />
              <Tooltip
                cursor={{ fill: "var(--elevated)" }}
                contentStyle={{ background: "var(--elevated)", border: "1px solid var(--border)", color: "var(--text)", fontSize: 12 }}
                formatter={(_v, _n, item) => [String((item.payload as { text: string }).text), "rate"]}
              />
              <Bar dataKey="value" fill={color} radius={[3, 3, 0, 0]} isAnimationActive={false}>
                <ErrorBar dataKey="ci" width={6} stroke="var(--text)" strokeWidth={1.2} />
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      ) : (
        <p className="text-sm text-fg-2">No group has a defined rate (every denominator is empty).</p>
      )}
      {undefinedLabels.length ? (
        <p className="text-xs text-fg-2">Undefined (empty denominator, not 0%): {undefinedLabels.join(", ")}</p>
      ) : null}
    </figure>
  );
}
