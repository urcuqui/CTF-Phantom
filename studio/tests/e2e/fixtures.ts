import AxeBuilder from "@axe-core/playwright";
import { test as base, expect, type Page } from "@playwright/test";

/** Fails the test on any console error, uncaught exception, CSP violation or dialog. */
export const test = base.extend<{ guard: string[] }>({
  guard: [async ({ page }, use) => {
    const problems: string[] = [];
    page.on("console", (m) => {
      if (m.type() !== "error") return;
      const text = m.text();
      if (/status of 404/.test(text) && page.url().includes("does_not_exist")) return; // expected for the 404 test
      problems.push(text.slice(0, 300));
    });
    page.on("pageerror", (e) => problems.push(`pageerror: ${e.message}`));
    page.on("dialog", (d) => { problems.push(`dialog: ${d.message()}`); void d.dismiss(); });
    await use(problems);
    expect(problems, "console errors, CSP violations or dialogs").toEqual([]);
  }, { auto: true }],
});

export { expect };

export async function expectAccessible(page: Page) {
  const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]).analyze();
  const summary = results.violations.map((v) => `${v.id}: ${v.nodes.length} node(s) — ${v.nodes[0]?.target.join(" ")}`);
  expect(summary, "axe WCAG violations").toEqual([]);
}

export async function firstRun(page: Page, experiment: string): Promise<string> {
  const response = await page.request.get(`/api/v1/experiments/${experiment}/episodes`);
  const body = (await response.json()) as { items: { run_id: string }[] };
  const run = body.items[0]?.run_id;
  if (!run) throw new Error(`no runs in ${experiment}`);
  return run;
}
