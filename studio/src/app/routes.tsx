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
const IntegrityOverviewPage = lazy(() => import("@/pages/integrity/IntegrityOverviewPage").then((m) => ({ default: m.IntegrityOverviewPage })));
const DatasetExplorerPage = lazy(() => import("@/pages/integrity/DatasetExplorerPage").then((m) => ({ default: m.DatasetExplorerPage })));
const SessionExplorerPage = lazy(() => import("@/pages/integrity/SessionExplorerPage").then((m) => ({ default: m.SessionExplorerPage })));
const BehavioralComparisonPage = lazy(() => import("@/pages/integrity/BehavioralComparisonPage").then((m) => ({ default: m.BehavioralComparisonPage })));
const SessionsLandingPage = lazy(() => import("@/pages/integrity/IntegrityLandingPages").then((m) => ({ default: m.SessionsLandingPage })));
const ProtocolsPage = lazy(() => import("@/pages/integrity/IntegrityLandingPages").then((m) => ({ default: m.ProtocolsPage })));
const ObservationDiagnosticsPage = lazy(() => import("@/pages/integrity/ObservationDiagnosticsPage").then((m) => ({ default: m.ObservationDiagnosticsPage })));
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
      <Route path="integrity" element={lazyPage(<IntegrityOverviewPage />)} />
      <Route path="integrity/datasets" element={lazyPage(<DatasetExplorerPage />)} />
      <Route path="integrity/datasets/:datasetId/sessions" element={lazyPage(<SessionExplorerPage />)} />
      <Route path="integrity/sessions" element={lazyPage(<SessionsLandingPage />)} />
      <Route path="integrity/diagnostics" element={lazyPage(<ObservationDiagnosticsPage />)} />
      <Route path="integrity/comparison" element={lazyPage(<BehavioralComparisonPage />)} />
      <Route path="integrity/protocols" element={lazyPage(<ProtocolsPage />)} />
      <Route path="settings" element={lazyPage(<SettingsPage />)} />
      <Route path="*" element={<NotFoundPage />} />
    </>
  );
}
