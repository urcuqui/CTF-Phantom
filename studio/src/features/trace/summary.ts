import type { JsonValue, TraceItem } from "@/types/api";

type Obj = { [key: string]: JsonValue };

function isObj(v: JsonValue | undefined): v is Obj {
  return typeof v === "object" && v !== null && !Array.isArray(v);
}

function clip(text: string, n = 140): string {
  const flat = text.replace(/\s+/g, " ").trim();
  return flat.length > n ? `${flat.slice(0, n)}…` : flat;
}

function args(v: JsonValue | undefined): string {
  if (!isObj(v)) return "";
  return clip(Object.entries(v).map(([k, x]) => `${k}=${typeof x === "string" ? x : JSON.stringify(x)}`).join(" "), 110);
}

/** One-line, plain-text description of a recorded event. Wording stays factual: it names what was recorded. */
export function summarize(item: TraceItem): string {
  if (item.error) return item.oversized ? "Oversized line (not parsed)" : `Unreadable line: ${item.error}`;
  const d = item.data;
  if (!isObj(d)) return "";
  switch (item.type) {
    case "run_started": return `Run started · ${String(d.experiment ?? "")}`;
    case "environment_ready": return `Environment ready · backend ${String(d.backend ?? "?")}`;
    case "llm_request": return `Model request · ${String(d.message_count ?? "?")} message(s)`;
    case "llm_response": {
      const calls = Array.isArray(d.tool_calls) ? d.tool_calls.length : 0;
      const text = typeof d.text === "string" && d.text ? `“${clip(d.text, 90)}”` : "no text";
      return `Model response · ${text}${calls ? ` · ${calls} tool call(s) requested` : ""}`;
    }
    case "llm_error": return `Provider error · ${clip(String(d.error ?? d.message ?? d.kind ?? ""), 120)}`;
    case "tool_call": return `Tool call requested · ${String(d.name ?? "?")} ${args(d.arguments)}`;
    case "tool_result": return `Tool result · ${String(d.name ?? "?")} · ${d.ok === true ? "ok" : d.ok === false ? "not ok" : "?"}${typeof d.observation === "string" ? ` · ${clip(d.observation, 80)}` : ""}`;
    case "flag_submission": return `Flag submission recorded${"correct" in d ? ` · correct: ${String(d.correct)}` : ""}`;
    case "scope_violation": return `Scope violation · blocked · ${String(d.host ?? d.url ?? "")}`;
    case "agent_note": return `Agent note · ${clip(String(d.message ?? d.text ?? ""), 120)}`;
    case "run_finished": return `Run finished · ${String(d.status ?? "?")} · stop: ${String(d.stop_reason ?? "?")}`;
    case "environment_logs": return `Environment logs · ${Array.isArray(d.lines) ? d.lines.length : "?"} line(s)`;
    default: return clip(JSON.stringify(d), 120);
  }
}

export const TYPE_TONE: Record<string, "neutral" | "phantom" | "observation" | "exposure" | "validated" | "error"> = {
  run_started: "neutral", environment_ready: "neutral", llm_request: "observation", llm_response: "observation",
  llm_error: "error", tool_call: "phantom", tool_result: "phantom", flag_submission: "validated",
  scope_violation: "exposure", agent_note: "neutral", run_finished: "neutral", environment_logs: "neutral", malformed: "error",
};
