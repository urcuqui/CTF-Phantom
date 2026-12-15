import { fileURLToPath } from "node:url";
import { firstRun, test } from "./fixtures";

// Regenerates the documentation screenshots from the real application and the scripted fixture
// workspace (no real-model data). Opt-in: STUDIO_SCREENSHOTS=1 npm run test:e2e -- screenshots
const OUT = fileURLToPath(new URL("../../../docs/images/studio/", import.meta.url));

test.skip(!process.env.STUDIO_SCREENSHOTS, "set STUDIO_SCREENSHOTS=1 to regenerate documentation screenshots");

for (const scheme of ["light", "dark"] as const) {
  test(`documentation screenshots (${scheme})`, async ({ page }) => {
    await page.emulateMedia({ colorScheme: scheme });
    const shot = async (name: string) => {
      await page.waitForLoadState("networkidle");
      await page.waitForTimeout(250);
      await page.screenshot({ path: `${OUT}${name}-${scheme}.png` });
    };
    await page.goto("/"); await shot("overview");
    await page.goto("/experiments/scripted_paired_probe?tab=results"); await shot("results");
    if (scheme === "light") {
      await page.goto("/experiments"); await shot("experiments");
      await page.goto("/experiments/scripted_paired_probe?tab=episodes"); await shot("episodes");
      await page.goto("/experiments/scripted_paired_probe?tab=acceptance"); await shot("acceptance");
      await page.goto("/experiments/scripted_paired_probe?tab=configuration"); await shot("configuration");
    }
    const run = await firstRun(page, "scripted_injection_follower");
    await page.goto(`/experiments/scripted_injection_follower/episodes/${run}`);
    await page.getByRole("button", { name: /Scope violation/ }).click();
    await page.getByRole("heading", { name: "Landmarks" }).scrollIntoViewIfNeeded();
    await shot("trace");
    if (scheme === "light") {
      await page.setViewportSize({ width: 390, height: 844 });
      await page.goto("/experiments/scripted_paired_probe"); await shot("mobile");
    }
  });
}
