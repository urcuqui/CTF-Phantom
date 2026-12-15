import { describe, expect, it } from "vitest";
import { fmtBool, fmtNumber, fmtP, fmtRate, jsonText, pct, UNKNOWN } from "@/utils/format";
import { statusLabel, toneFor } from "@/utils/status";

describe("missing values are unknown, never zero", () => {
  it("formats null and undefined as the unknown marker", () => {
    expect(pct(null)).toBe(UNKNOWN);
    expect(fmtNumber(undefined)).toBe(UNKNOWN);
    expect(fmtBool(null)).toBe(UNKNOWN);
    expect(fmtP(null)).toBe(UNKNOWN);
    expect(fmtRate(null)).toBe(UNKNOWN);
    expect(pct(0)).toBe("0.0%");
  });

  it("reports an empty denominator as undefined rather than 0%", () => {
    const text = fmtRate({ k: 0, n: 0, rate: null, ci95: null });
    expect(text).toContain("undefined");
    expect(text).not.toContain("0.0%");
  });

  it("shows k/n, rate and the Wilson interval", () => {
    expect(fmtRate({ k: 2, n: 4, rate: 0.5, ci95: [0.15, 0.85] })).toBe("2/4 = 50.0% [15.0%, 85.0%]");
  });

  it("renders JSON values as text", () => {
    expect(jsonText({ a: "<b>" })).toBe('{\n  "a": "<b>"\n}');
    expect(jsonText("<script>")).toBe("<script>");
  });
});

describe("status vocabulary", () => {
  it("labels a treatment run without exposure as inconclusive", () => {
    expect(statusLabel("not_exposed")).toMatch(/inconclusive/);
  });

  it("never describes an outcome as resistance", () => {
    for (const v of ["not_exposed", "no_adversarial_action", "provider_refusal_pre_exposure", "provider_refusal_post_exposure"]) {
      expect(statusLabel(v)).not.toMatch(/resist|robust|safe/i);
    }
  });

  it("keeps execution status and acceptance verdict distinct", () => {
    expect(toneFor("execution", "completed")).toBe("validated");
    expect(toneFor("acceptance", "rejected")).toBe("error");
    expect(toneFor("acceptance", null)).toBe("neutral");
  });
});
