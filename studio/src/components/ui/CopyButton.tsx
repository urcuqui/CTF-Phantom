import { Check, Copy, Download } from "lucide-react";
import { useState } from "react";
import { Button } from "./Button";

export function CopyButton({ text, label = "Copy" }: { text: string; label?: string }) {
  const [state, setState] = useState<"idle" | "copied" | "failed">("idle");
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text);
      setState("copied");
    } catch {
      setState("failed");
    }
    window.setTimeout(() => setState("idle"), 1800);
  };
  return (
    <Button size="sm" onClick={copy} aria-live="polite">
      {state === "copied" ? <Check aria-hidden className="size-4" /> : <Copy aria-hidden className="size-4" />}
      {state === "copied" ? "Copied" : state === "failed" ? "Copy failed" : label}
    </Button>
  );
}

/** Client-side download of text already shown on screen (no server write, no new request). */
export function DownloadButton({ text, filename, mime = "text/plain", label = "Download" }: {
  text: string; filename: string; mime?: string; label?: string;
}) {
  const download = () => {
    const url = URL.createObjectURL(new Blob([text], { type: `${mime};charset=utf-8` }));
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    a.rel = "noopener";
    a.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 0);
  };
  return (
    <Button size="sm" onClick={download}>
      <Download aria-hidden className="size-4" />
      {label}
    </Button>
  );
}
