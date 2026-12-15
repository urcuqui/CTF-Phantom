import { AlertOctagon, Inbox, Loader2, type LucideIcon } from "lucide-react";
import { ApiError } from "@/services/api";
import type { ReactNode } from "react";

export function LoadingState({ label = "Loading" }: { label?: string }) {
  return (
    <div role="status" aria-live="polite" className="flex items-center gap-2 p-6 text-sm text-fg-2">
      <Loader2 aria-hidden className="size-4 animate-spin" />
      {label}…
    </div>
  );
}

export function EmptyState({ title, children, icon: Icon = Inbox, action }: {
  title: string; children?: ReactNode; icon?: LucideIcon; action?: ReactNode;
}) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 px-6 py-10 text-center">
      <Icon aria-hidden className="size-8 text-fg-3" />
      <p className="text-sm font-medium text-fg">{title}</p>
      {children ? <div className="max-w-lg text-sm text-fg-2">{children}</div> : null}
      {action}
    </div>
  );
}

export function ErrorState({ error, title = "Could not load this view" }: { error: unknown; title?: string }) {
  const message = error instanceof ApiError ? error.message : "An unexpected error occurred.";
  const code = error instanceof ApiError ? `${error.code}${error.status ? ` · HTTP ${error.status}` : ""}` : null;
  return (
    <div role="alert" className="flex items-start gap-3 rounded-lg border border-error/40 bg-error-soft p-4 text-sm">
      <AlertOctagon aria-hidden className="mt-0.5 size-5 shrink-0 text-error-fg" />
      <div>
        <p className="font-medium text-error-fg">{title}</p>
        <p className="mt-1 text-fg">{message}</p>
        {code ? <p className="mt-1 font-mono text-xs text-fg-2">{code}</p> : null}
      </div>
    </div>
  );
}

export function Notice({ tone = "info", children, title }: { tone?: "info" | "warning" | "error"; children: ReactNode; title?: string }) {
  const cls = {
    info: "border-observation/40 bg-observation-soft",
    warning: "border-exposure/40 bg-exposure-soft",
    error: "border-error/40 bg-error-soft",
  }[tone];
  return (
    <div className={`rounded-md border px-3 py-2 text-sm text-fg ${cls}`} role={tone === "error" ? "alert" : "note"}>
      {title ? <p className="font-medium">{title}</p> : null}
      <div className={title ? "mt-0.5" : undefined}>{children}</div>
    </div>
  );
}
