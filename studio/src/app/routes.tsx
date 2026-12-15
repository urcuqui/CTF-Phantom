import { lazy, Suspense, type ReactNode } from "react";
import { Route } from "react-router";
import { LoadingState } from "@/components/ui/States";
import { ExperimentsPage } from "@/pages/ExperimentsPage";
import { NotFoundPage } from "@/pages/NotFoundPage";
import { OverviewPage } from "@/pages/OverviewPage";

// Heavier views (charts, markdown) load on demand.
const ExperimentDetailPage = lazy(() => import("@/pages/ExperimentDetailPage").then((m) => ({ default: m.ExperimentDetailPage })));
const TracePage = lazy(() => import("@/pages/TracePage").then((m) => ({ default: m.TracePage })));
const TraceLandingPage = lazy(() => import("@/pages/TraceLandingPage").then((m) => ({ default: m.TraceLandingPage })));
const DocsIndexPage = lazy(() => import("@/pages/DocsPage").then((m) => ({ default: m.DocsIndexPage })));
const DocPage = lazy(() => import("@/pages/DocsPage").then((m) => ({ default: m.DocPage })));
const SettingsPage = lazy(() => import("@/pages/SettingsPage").then((m) => ({ default: m.SettingsPage })));

const lazyPage = (node: ReactNode) => <Suspense fallback={<LoadingState />}>{node}</Suspense>;

/** Route table, shared by the application and the component tests. */
export function AppRoutes() {
  return (
    <>
      <Route index element={<OverviewPage />} />
      <Route path="experiments" element={<ExperimentsPage />} />
      <Route path="experiments/:experimentId" element={lazyPage(<ExperimentDetailPage />)} />
      <Route path="experiments/:experimentId/episodes/:runId" element={lazyPage(<TracePage />)} />
      <Route path="traces" element={lazyPage(<TraceLandingPage />)} />
      <Route path="docs" element={lazyPage(<DocsIndexPage />)} />
      <Route path="docs/:docId" element={lazyPage(<DocPage />)} />
      <Route path="settings" element={lazyPage(<SettingsPage />)} />
      <Route path="*" element={<NotFoundPage />} />
    </>
  );
}
