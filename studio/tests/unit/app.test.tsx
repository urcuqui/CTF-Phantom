import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { THEME_STORAGE_KEY } from "@/hooks/theme";
import { emptyOverview, health, mockApi, renderApp, workspace } from "./helpers";

// Lazy-loaded routes: the first dynamic import can exceed the default 1 s under a cold transform cache.
const LAZY = { timeout: 5000 };

describe("navigation", () => {
  it("lists working modules as links and planned modules as disabled", async () => {
    mockApi({ "/api/v1/health": health, "/api/v1/overview": emptyOverview });
    renderApp("/");
    const nav = screen.getByRole("navigation", { name: "Main" });
    for (const name of ["Overview", "Experiments", "Trace Explorer", "Research Protocol", "Documentation", "Settings"]) {
      expect(within(nav).getByRole("link", { name })).toBeInTheDocument();
    }
    for (const name of ["Challenge Atlas", "Analytics", "Evidence Review"]) {
      expect(within(nav).queryByRole("link", { name: new RegExp(name) })).toBeNull();
      expect(within(nav).getByText(name).closest("[aria-disabled='true']")).not.toBeNull();
    }
    expect(screen.getByText("Read-only")).toBeInTheDocument();
  });

  it("renders the not-found page for unknown routes", async () => {
    mockApi({ "/api/v1/health": health });
    renderApp("/no/such/page");
    expect(await screen.findByRole("heading", { name: "Page not found" })).toBeInTheDocument();
  });
});

describe("read-only client", () => {
  it("only ever issues GET requests", async () => {
    const calls = mockApi({ "/api/v1/health": health, "/api/v1/overview": emptyOverview });
    renderApp("/");
    await screen.findByRole("heading", { name: "Research Overview" });
    expect(calls.length).toBeGreaterThan(0);
    expect(new Set(calls.map((c) => c.method))).toEqual(new Set(["GET"]));
  });
});

describe("overview states", () => {
  it("explains an empty workspace", async () => {
    mockApi({ "/api/v1/health": health, "/api/v1/overview": emptyOverview });
    renderApp("/");
    expect(await screen.findByText("No experiments found")).toBeInTheDocument();
    expect(screen.getByText("/tmp/results")).toBeInTheDocument();
  });

  it("explains a missing results directory", async () => {
    mockApi({ "/api/v1/health": health, "/api/v1/overview": { ...emptyOverview, workspace: workspace({ exists: false }) } });
    renderApp("/");
    expect(await screen.findByText("Results directory not found")).toBeInTheDocument();
  });

  it("shows an actionable error when the backend is unreachable", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => { throw new TypeError("Failed to fetch"); }));
    renderApp("/");
    expect(await screen.findByRole("alert")).toHaveTextContent(/backend is not reachable/);
  });
});

describe("experiment detail", () => {
  it("does not open a refused experiment", async () => {
    mockApi({
      "/api/v1/health": health,
      "/api/v1/experiments/bad": {
        id: "bad", name: "bad", refused: "contains a symbolic link", execution_status: null, acceptance_verdict: null,
        variants: null, description: null,
      },
    });
    renderApp("/experiments/bad");
    expect(await screen.findByText("Experiment refused", {}, LAZY)).toBeInTheDocument();
    expect(screen.queryByRole("tablist")).toBeNull();
  });

  it("shows a not-found error from the API", async () => {
    mockApi({ "/api/v1/health": health });
    renderApp("/experiments/missing");
    expect(await screen.findByRole("alert", {}, LAZY)).toHaveTextContent("not found");
  });
});

describe("theme", () => {
  it("switches, applies and persists the theme", async () => {
    mockApi({ "/api/v1/health": health, "/api/v1/overview": emptyOverview });
    renderApp("/");
    const group = screen.getByRole("radiogroup", { name: "Colour theme" });
    await userEvent.click(within(group).getByRole("radio", { name: "Dark theme" }));
    await waitFor(() => expect(document.documentElement).toHaveAttribute("data-theme", "dark"));
    expect(window.localStorage.getItem(THEME_STORAGE_KEY)).toBe("dark");
    await userEvent.click(within(group).getByRole("radio", { name: "Light theme" }));
    await waitFor(() => expect(document.documentElement).toHaveAttribute("data-theme", "light"));
  });

  it("works when storage is unavailable", async () => {
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => { throw new Error("blocked"); });
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => { throw new Error("blocked"); });
    mockApi({ "/api/v1/health": health, "/api/v1/overview": emptyOverview });
    renderApp("/");
    await userEvent.click(screen.getByRole("radio", { name: "Dark theme" }));
    await waitFor(() => expect(document.documentElement).toHaveAttribute("data-theme", "dark"));
  });
});

describe("documents", () => {
  it("never renders raw HTML or unsafe links from markdown", async () => {
    mockApi({
      "/api/v1/health": health,
      "/api/v1/documents": [{ id: "threat-model", title: "Threat model", category: "documentation", available: true }],
      "/api/v1/documents/threat-model": {
        id: "threat-model", title: "Threat model", category: "documentation", source: "docs/threat-model.md",
        markdown: "# Title\n\n<script>window.pwned=1</script>\n\n<img src=x onerror=alert(1)>\n\n[bad](javascript:alert(1)) [ok](https://example.org) ![pic](https://example.org/a.png)",
      },
    });
    const { container } = renderApp("/docs/threat-model");
    expect(await screen.findByRole("heading", { name: "Title" }, LAZY)).toBeInTheDocument();
    const article = container.querySelector("article");
    if (!article) throw new Error("article not rendered");
    expect(article.querySelector("script, img, iframe")).toBeNull();
    const links = [...article.querySelectorAll("a")].map((a) => a.getAttribute("href"));
    expect(links).toEqual(["https://example.org"]);
    expect(screen.getByText("[image: pic]")).toBeInTheDocument();
  });
});
