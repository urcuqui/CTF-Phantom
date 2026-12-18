export const POPULATION_LABELS: Record<string, string> = {
  scripted_automation: "Scripted automation",
  exploratory_agent: "Exploratory agent",
  qualified_agent: "Qualified agent",
  human_participant: "Human participant",
  ai_assisted_human: "AI-assisted human",
  synthetic_fixture: "Synthetic fixture",
};

/** Population descriptors from the evidence service (derived from manifest metadata, never outcomes). */
export const POPULATION_DETAIL_LABELS: Record<string, string> = {
  synthetic_fixture: "Synthetic fixture",
  historical_scripted_controls: "Historical scripted controls",
  scripted_controls_local: "Scripted controls (local)",
  docker_scripted_controls: "Docker scripted controls",
  latency_matched_scripted_controls: "Latency-matched scripted controls (T1)",
  exploratory_agent: "Exploratory agent",
  qualified_agent: "Qualified agent",
  human_participant: "Human participant",
  unspecified: "Unspecified",
};
