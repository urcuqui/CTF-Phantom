import { cn } from "@/utils/cn";

/** Preformatted, untrusted text. Rendered as a text node only. */
export function CodeBlock({ text, className, label, maxHeight = "32rem" }: {
  text: string; className?: string; label?: string; maxHeight?: string;
}) {
  return (
    <pre
      tabIndex={0}
      aria-label={label}
      style={{ maxHeight }}
      className={cn("overflow-auto rounded-md border border-line bg-sunken p-3 font-mono text-xs leading-relaxed whitespace-pre-wrap break-words text-fg", className)}
    >
      {text}
    </pre>
  );
}
