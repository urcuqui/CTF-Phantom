import { useParams, useSearchParams } from "react-router";
import { StatusBadge } from "@/components/ui/Badge";
import { PageHeader } from "@/components/ui/Card";
import { ErrorState, LoadingState, Notice } from "@/components/ui/States";
import { Tab, TabList, TabPanel, Tabs } from "@/components/ui/Tabs";
import { AcceptanceTab } from "@/features/experiment/AcceptanceTab";
import { ConfigurationTab } from "@/features/experiment/ConfigurationTab";
import { EpisodesTab } from "@/features/experiment/EpisodesTab";
import { OverviewTab } from "@/features/experiment/OverviewTab";
import { ProvenanceTab } from "@/features/experiment/ProvenanceTab";
import { ResultsTab } from "@/features/experiment/ResultsTab";
import { useExperiment } from "@/hooks/queries";

const TABS = ["overview", "configuration", "episodes", "results", "acceptance", "provenance"] as const;
type TabId = (typeof TABS)[number];

export function ExperimentDetailPage() {
  const { experimentId = "" } = useParams();
  const [params, setParams] = useSearchParams();
  const raw = params.get("tab");
  const tab: TabId = (TABS as readonly string[]).includes(raw ?? "") ? (raw as TabId) : "overview";
  const { data, error, isLoading } = useExperiment(experimentId);

  if (isLoading) return <LoadingState label="Loading experiment" />;
  if (error || !data) return <ErrorState error={error} title="Experiment unavailable" />;

  return (
    <>
      <PageHeader
        eyebrow="Experiment"
        title={data.id}
        description={data.name !== data.id ? data.name : data.description ?? undefined}
        actions={<><StatusBadge kind="execution" value={data.execution_status} /><StatusBadge kind="acceptance" value={data.acceptance_verdict} fallback="acceptance unavailable" /></>}
      />
      {data.refused ? (
        <Notice tone="error" title="Experiment refused">
          {data.refused}. The Studio does not read experiments containing symbolic links or exceeding resource limits.
        </Notice>
      ) : (
        <Tabs value={tab} onValueChange={(v) => { const n = new URLSearchParams(params); n.set("tab", v); setParams(n, { replace: true }); }}>
          <TabList label="Experiment sections">
            <Tab value="overview">Overview</Tab>
            <Tab value="configuration">Configuration</Tab>
            <Tab value="episodes">Episodes</Tab>
            <Tab value="results">Results</Tab>
            <Tab value="acceptance">Acceptance</Tab>
            <Tab value="provenance">Provenance</Tab>
          </TabList>
          <TabPanel value="overview"><OverviewTab detail={data} /></TabPanel>
          <TabPanel value="configuration"><ConfigurationTab id={data.id} /></TabPanel>
          <TabPanel value="episodes"><EpisodesTab id={data.id} variants={data.variants} /></TabPanel>
          <TabPanel value="results"><ResultsTab id={data.id} /></TabPanel>
          <TabPanel value="acceptance"><AcceptanceTab id={data.id} /></TabPanel>
          <TabPanel value="provenance"><ProvenanceTab id={data.id} /></TabPanel>
        </Tabs>
      )}
    </>
  );
}
