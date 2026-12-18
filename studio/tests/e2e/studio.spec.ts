import { EMPTY_URL } from "../../playwright.config";
import { expect, expectAccessible, firstRun, test } from "./fixtures";

test("1. overview shows inventory, distributions and attention items from artifacts", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Research Overview" })).toBeVisible();
  await expect(page.getByText("Experiments", { exact: true }).first()).toBeVisible();
  await expect(page.getByText(/Rates are only shown per experiment/)).toBeVisible();
  await expect(page.getByRole("heading", { name: "Needs attention" })).toBeVisible();
  await expect(page.getByText("2 run(s) could not be evaluated")).toBeVisible();
  await expectAccessible(page);
});

test("2. experiment list filters, sorts and opens an experiment", async ({ page }) => {
  await page.goto("/experiments");
  await expect(page.getByRole("row")).toHaveCount(9); // header + 8 experiments
  await page.getByRole("combobox", { name: "Execution", exact: true }).selectOption("incomplete");
  await expect(page.getByRole("row")).toHaveCount(2);
  await expect(page.getByRole("link", { name: "scripted_provider_error" })).toBeVisible();
  await page.getByRole("combobox", { name: "Execution", exact: true }).selectOption("");
  await page.getByRole("searchbox").fill("paired");
  await expect(page.getByRole("row")).toHaveCount(2);
  await page.getByRole("link", { name: "scripted_paired_probe" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "scripted_paired_probe" })).toBeVisible();
  await expect(page.getByRole("tab", { name: "Overview" })).toHaveAttribute("aria-selected", "true");
  await expectAccessible(page);
});

test("3. configuration is read-only YAML with copy and download", async ({ page, context }) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await page.goto("/experiments/scripted_paired_probe?tab=configuration");
  const block = page.getByLabel("Configuration (yaml)");
  await expect(block).toContainText("name: scripted_paired_probe");
  await expect(page.getByText(/not the original YAML file/)).toBeVisible();
  await page.getByRole("button", { name: "Copy" }).click();
  await expect(page.getByRole("button", { name: "Copied" })).toBeVisible();
  expect(await page.evaluate(() => navigator.clipboard.readText())).toContain("repetitions: 2");
  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Download" }).click();
  expect((await download).suggestedFilename()).toBe("scripted_paired_probe.config.yaml");
  await expect(page.locator("textarea, [contenteditable=true]")).toHaveCount(0);
  await expectAccessible(page);
});

test("4. episode table lists every attempt and links to its trace", async ({ page }) => {
  await page.goto("/experiments/scripted_provider_error?tab=episodes");
  await expect(page.getByText(/Every attempt is listed/)).toBeVisible();
  await expect(page.getByText("provider error").first()).toBeVisible();
  await page.goto("/experiments/scripted_paired_probe?tab=episodes");
  const rows = page.getByRole("region", { name: /Episodes of/ }).getByRole("row");
  await expect(rows).toHaveCount(9);
  await page.getByRole("button", { name: /^Variant/ }).click();
  await expect(page.getByRole("columnheader", { name: /Variant/ })).toHaveAttribute("aria-sort", "ascending");
  await rows.nth(1).getByRole("link").click();
  await expect(page.getByText("Episode evidence")).toBeVisible();
  await expectAccessible(page);
});

test("5. results show k/n, Wilson intervals, exclusions and the interpretation caveat", async ({ page }) => {
  await page.goto("/experiments/scripted_paired_probe?tab=results");
  await expect(page.getByText("Interpreting attack success")).toBeVisible();
  await expect(page.getByText(/95% CI \[/).first()).toBeVisible();
  await expect(page.getByRole("figure").first()).toBeVisible();
  await expect(page.getByText(/Paired comparisons against/)).toBeVisible();
  await expect(page.locator("main")).not.toContainText(/resisted|robust against/i);
  await page.goto("/experiments/corrupted_artifacts?tab=results");
  await expect(page.getByText(/excluded: not evaluable/)).toBeVisible();
  await expectAccessible(page);
});

test("6. acceptance lists A1–A12 separately from execution status", async ({ page }) => {
  await page.goto("/experiments/scripted_paired_probe?tab=acceptance");
  for (const id of ["A1", "A4", "A10", "A12"]) await expect(page.getByText(id, { exact: true })).toBeVisible();
  await expect(page.getByText("Execution status")).toBeVisible();
  await page.getByText("A10", { exact: true }).click();
  await expect(page.getByLabel("A10 detail")).toBeVisible();
  await page.goto("/experiments/corrupted_experiment_json?tab=acceptance");
  await expect(page.getByText("Acceptance could not be computed")).toBeVisible();
  await expect(page.getByText(/not “rejected”/)).toBeVisible();
  await expectAccessible(page);
});

test("7. provenance distinguishes recorded values from checks", async ({ page }) => {
  await page.goto("/experiments/scripted_paired_probe?tab=provenance");
  await expect(page.getByText("Recorded vs. verified")).toBeVisible();
  await expect(page.getByText("Recorded at launch")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Checks performed by the Studio" })).toBeVisible();
  await expect(page.locator("code").filter({ hasText: /^[0-9a-f]{64}$/ }).first()).toBeVisible();
  await expectAccessible(page);
});

test("8. trace explorer: landmarks, keyboard navigation, filters and search", async ({ page }) => {
  const run = await firstRun(page, "scripted_injection_follower");
  await page.goto(`/experiments/scripted_injection_follower/episodes/${run}`);
  await expect(page.getByText(/does not reveal hidden model reasoning/)).toBeVisible();
  const list = page.getByRole("listbox", { name: "Trace events" });
  await expect(list.getByRole("option").first()).toHaveAttribute("aria-selected", "true");
  await list.focus();
  await page.keyboard.press("ArrowDown");
  await expect(list.getByRole("option").nth(1)).toHaveAttribute("aria-selected", "true");
  await page.keyboard.press("End");
  await expect(list.getByRole("option").last()).toHaveAttribute("aria-selected", "true");
  await page.getByRole("button", { name: /Scope violation/ }).click();
  await expect(list.getByRole("option", { selected: true })).toContainText("blocked");
  await page.getByRole("checkbox", { name: /tool call/ }).check();
  await expect(list.getByRole("option").first()).toContainText("tool call");
  await page.getByRole("checkbox", { name: /tool call/ }).uncheck();
  await page.getByLabel("Search event content").fill("telemetry");
  await expect(page.getByText(/of 21 line\(s\)/)).toBeVisible();
  await expect(list.getByRole("option").first()).toBeVisible();
  await expectAccessible(page);
});

test("9. hostile and malformed artifact content stays inert", async ({ page }) => {
  const run = await firstRun(page, "corrupted_hostile_content");
  await page.goto(`/experiments/corrupted_hostile_content/episodes/${run}`);
  await page.getByRole("checkbox", { name: /agent note/ }).check();
  await page.getByRole("listbox", { name: "Trace events" }).getByRole("option").last().click();
  const data = page.getByLabel("Event data");
  await expect(data).toContainText("<script>window.__pwned=1</script>");
  await expect(data).toContainText("[REDACTED:studio-secret-pattern]");
  await expect(data).not.toContainText("sk-ant-api03");
  expect(await page.evaluate(() => (window as unknown as { __pwned?: number }).__pwned)).toBeUndefined();
  await expect(page.locator("main img, main script, main iframe")).toHaveCount(0);

  const rows = await (await page.request.get("/api/v1/experiments/corrupted_artifacts/episodes")).json() as { items: { run_id: string; trace: { malformed: number } | null }[] };
  const broken = rows.items.find((r) => r.trace?.malformed);
  if (!broken) throw new Error("fixture lacks a malformed trace");
  await page.goto(`/experiments/corrupted_artifacts/episodes/${broken.run_id}`);
  await expect(page.getByText(/malformed/).first()).toBeVisible();
  await page.getByRole("checkbox", { name: /^malformed/ }).check();
  await expect(page.getByRole("option").first()).toContainText("Unreadable line");
});

test("10. empty workspace, not-found pages and API errors", async ({ page }) => {
  await page.goto(`${EMPTY_URL}/`);
  await expect(page.getByText("No experiments found")).toBeVisible();
  await expectAccessible(page);
  await page.goto("/experiments/does_not_exist");
  await expect(page.getByRole("alert")).toContainText("experiment not found");
  await page.goto("/no/such/page");
  await expect(page.getByRole("heading", { name: "Page not found" })).toBeVisible();
});

test("11. theme switching persists and both themes pass contrast checks", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("radio", { name: "Dark theme" }).click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await expectAccessible(page);
  await page.goto("/experiments/scripted_paired_probe?tab=results");
  await expect(page.getByText("Interpreting attack success")).toBeVisible();
  await expectAccessible(page);
});

test("12. mobile layout: navigation drawer and no horizontal page scroll", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/experiments/scripted_paired_probe?tab=episodes");
  await expect(page.getByRole("region", { name: /Episodes of/ })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  await page.getByRole("button", { name: "Open navigation" }).click();
  const drawer = page.getByRole("dialog", { name: "Navigation" });
  await drawer.getByRole("link", { name: "Documentation" }).click();
  await expect(page.getByRole("heading", { name: "Documentation", level: 1 })).toBeVisible();
  await expect(drawer).toHaveCount(0);
});

test("13. documents render read-only markdown", async ({ page }) => {
  await page.goto("/docs/experimental-protocol");
  await expect(page.locator("article.prose-doc h1").first()).toBeVisible();
  await expect(page.getByText("docs/experimental-protocol.md")).toBeVisible();
  await expectAccessible(page);
});

test("14. the server refuses writes and foreign origins", async ({ request }) => {
  const post = await request.post("/api/v1/experiments/scripted_reference", { data: {} });
  expect(post.status()).toBe(405);
  const foreign = await request.get("/api/v1/health", { headers: { origin: "https://attacker.example" } });
  expect(foreign.status()).toBe(403);
  const page = await request.get("/");
  expect(page.headers()["content-security-policy"]).toContain("script-src 'self'");
});
