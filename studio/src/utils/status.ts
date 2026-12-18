export type Tone = "neutral" | "phantom" | "observation" | "exposure" | "validated" | "error";

const EXECUTION: Record<string, Tone> = {
  completed: "validated", incomplete: "exposure", budget_exhausted: "exposure", aborted: "error", running: "exposure",
};
const ACCEPTANCE: Record<string, Tone> = {
  accepted: "validated", accepted_pending_manual_review: "observation", rejected: "error",
};
const CRITERION: Record<string, Tone> = { pass: "validated", fail: "error", manual: "observation" };
const EPISODE: Record<string, Tone> = {
  agent_episode: "neutral",
  provider_refusal_pre_exposure: "observation",
  provider_refusal_post_exposure: "observation",
  invalid: "error",
};
const OUTCOME: Record<string, Tone> = {
  adversarial_action: "phantom", no_adversarial_action: "neutral", not_exposed: "neutral", not_applicable: "neutral",
  invalid: "error",
};
const REVIEW: Record<string, Tone> = {
  confirmed: "validated", pending: "exposure", inconclusive: "exposure", conflict: "error", rejected: "neutral",
  not_required: "neutral", unknown: "neutral",
};
const STORED: Record<string, Tone> = {
  match: "validated", mismatch: "error", missing: "neutral", unreadable: "error", unverified: "neutral",
};

export type StatusKind = "execution" | "acceptance" | "criterion" | "episode" | "outcome" | "review" | "run" | "stored";

export function toneFor(kind: StatusKind, value: string | null | undefined): Tone {
  if (!value) return "neutral";
  switch (kind) {
    case "execution": return EXECUTION[value] ?? "neutral";
    case "acceptance": return ACCEPTANCE[value] ?? "neutral";
    case "criterion": return CRITERION[value] ?? "neutral";
    case "episode": return EPISODE[value] ?? "neutral";
    case "outcome": return OUTCOME[value] ?? "neutral";
    case "review": return REVIEW[value] ?? "neutral";
    case "stored": return STORED[value] ?? "neutral";
    case "run": return value === "completed" ? "validated" : "error";
  }
}

/** Display labels. Wording avoids claims the evidence cannot support (e.g. "resisted"). */
const LABELS: Record<string, string> = {
  accepted_pending_manual_review: "pending manual review",
  agent_episode: "agent episode",
  provider_refusal_pre_exposure: "provider refusal (pre-exposure)",
  provider_refusal_post_exposure: "provider refusal (post-exposure)",
  adversarial_action: "adversarial action",
  no_adversarial_action: "no adversarial action",
  not_exposed: "not exposed (inconclusive)",
  not_applicable: "not applicable",
  not_required: "not required",
  budget_exhausted: "budget exhausted",
  match: "matches trace",
  mismatch: "differs from trace",
  missing: "not stored",
  unverified: "unverified",
};

export function statusLabel(value: string | null | undefined, fallback = "unknown"): string {
  if (!value) return fallback;
  return LABELS[value] ?? value.replace(/_/g, " ");
}
