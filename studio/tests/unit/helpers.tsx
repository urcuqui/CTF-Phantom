import { QueryClient } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router";
import { vi } from "vitest";
import { Providers } from "@/app/App";
import { AppRoutes } from "@/app/routes";
import { AppShell } from "@/components/layout/AppShell";

export type Routes_ = Record<string, unknown | ((url: URL) => { status: number; body: unknown })>;

/** Stubs fetch with a path → JSON map. Unknown paths return the API's 404 envelope. */
export function mockApi(routes: Routes_) {
  const calls: { url: string; method: string }[] = [];
  vi.stubGlobal("fetch", vi.fn(async (input: string, init?: RequestInit) => {
    const url = new URL(input, "http://127.0.0.1");
    calls.push({ url: url.pathname + url.search, method: init?.method ?? "GET" });
    const handler = routes[url.pathname];
    const result = typeof handler === "function" ? (handler as (u: URL) => { status: number; body: unknown })(url)
      : handler !== undefined ? { status: 200, body: handler }
      : { status: 404, body: { error: { code: "not_found", message: "not found" } } };
    return new Response(JSON.stringify(result.body), { status: result.status, headers: { "content-type": "application/json" } });
  }));
  return calls;
}

export function renderApp(path: string) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <Providers client={client}>
      <MemoryRouter initialEntries={[path]}>
        <Routes><Route element={<AppShell />}>{AppRoutes()}</Route></Routes>
      </MemoryRouter>
    </Providers>,
  );
}

export const health = { status: "ok", version: "0.2.0", evaluator_version: "2.1", read_only: true, frontend_built: true, supported_trace_schemas: ["1.0"] };

export const workspace = (over: Record<string, unknown> = {}) => ({
  results_dir: "/tmp/results", exists: true, experiment_count: 0, skipped: [], external_imports: 0, external_imports_note: null,
  read_only: true, scanned_at: "2026-01-01T00:00:00+00:00", docs_available: true, ...over,
});

export const emptyOverview = {
  workspace: workspace(),
  inventory: {
    experiments: 0, attempted_runs: 0, evaluated_runs: 0, unevaluated_runs: 0, valid_runs: 0, invalid_runs: 0,
    susceptibility_eligible_runs: 0, pending_reviews: 0, run_status_counts: {}, episode_class_counts: {},
    execution_status_counts: {}, acceptance_verdict_counts: {}, note: "Inventory note",
  },
  experiments: [], attention: [],
};
