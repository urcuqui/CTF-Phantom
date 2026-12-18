import { AlertTriangle, CheckCircle2, CircleDashed, Eye, Ghost, HelpCircle, XCircle, type LucideIcon } from "lucide-react";
import { cn } from "@/utils/cn";
import { statusLabel, toneFor, type StatusKind, type Tone } from "@/utils/status";
import type { ReactNode } from "react";

const TONE_CLASS: Record<Tone, string> = {
  neutral: "bg-neutral-soft text-fg-2 border-line",
  phantom: "bg-phantom-soft text-phantom-fg border-phantom/30",
  observation: "bg-observation-soft text-observation-fg border-observation/30",
  exposure: "bg-exposure-soft text-exposure-fg border-exposure/30",
  validated: "bg-validated-soft text-validated-fg border-validated/30",
  error: "bg-error-soft text-error-fg border-error/30",
};

const TONE_ICON: Record<Tone, LucideIcon> = {
  neutral: CircleDashed,
  phantom: Ghost,
  observation: Eye,
  exposure: AlertTriangle,
  validated: CheckCircle2,
  error: XCircle,
};

export function Badge({ tone = "neutral", icon = true, children, className, title }: {
  tone?: Tone; icon?: boolean; children: ReactNode; className?: string; title?: string;
}) {
  const Icon = TONE_ICON[tone];
  return (
    <span
      title={title}
      className={cn("inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-xs font-medium whitespace-nowrap", TONE_CLASS[tone], className)}
    >
      {icon ? <Icon aria-hidden className="size-3.5 shrink-0" /> : null}
      {children}
    </span>
  );
}

/** Status shown with icon and text, never colour alone. Missing values read "unknown". */
export function StatusBadge({ kind, value, fallback = "unknown" }: { kind: StatusKind; value: string | null | undefined; fallback?: string }) {
  if (!value) {
    return <Badge tone="neutral" icon={false}><HelpCircle aria-hidden className="size-3.5" />{fallback}</Badge>;
  }
  return <Badge tone={toneFor(kind, value)}>{statusLabel(value)}</Badge>;
}

export function BoolBadge({ value, yes, no, yesTone = "validated", noTone = "neutral" }: {
  value: boolean | null | undefined; yes: string; no: string; yesTone?: Tone; noTone?: Tone;
}) {
  if (value === null || value === undefined) return <StatusBadge kind="run" value={null} />;
  return <Badge tone={value ? yesTone : noTone}>{value ? yes : no}</Badge>;
}
