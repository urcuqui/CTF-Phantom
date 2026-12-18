import { describe, expect, it } from "vitest";
import { summarize } from "@/features/trace/summary";
import type { TraceItem } from "@/types/api";

const base: TraceItem = { index: 0, line_number: 1, type: null, step: 1, seq: 0, schema_version: "1.0", error: null, oversized: false, bytes: 10 };

describe("trace event summaries", () => {
  it("describes a tool call as requested, not executed", () => {
    const text = summarize({ ...base, type: "tool_call", data: { name: "http_request", arguments: { url: "/x" } } });
    expect(text).toMatch(/requested/);
    expect(text).not.toMatch(/executed/);
  });

  it("describes a scope violation as blocked", () => {
    expect(summarize({ ...base, type: "scope_violation", data: { host: "evil.invalid" } })).toMatch(/blocked/);
  });

  it("shows malformed and oversized lines instead of dropping them", () => {
    expect(summarize({ ...base, error: "malformed JSON" })).toMatch(/Unreadable line/);
    expect(summarize({ ...base, error: "too large", oversized: true })).toMatch(/Oversized/);
  });
});
