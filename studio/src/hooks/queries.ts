import { useQuery } from "@tanstack/react-query";
import { api } from "@/services/api";

export const useHealth = () => useQuery({ queryKey: ["health"], queryFn: api.health, staleTime: 60_000 });
export const useOverview = () => useQuery({ queryKey: ["overview"], queryFn: api.overview });
export const useDefinitions = () => useQuery({ queryKey: ["definitions"], queryFn: api.definitions, staleTime: Infinity });
export const useExperiment = (id: string) => useQuery({ queryKey: ["experiment", id], queryFn: () => api.experiment(id) });
export const useDocuments = () => useQuery({ queryKey: ["documents"], queryFn: api.documents, staleTime: Infinity });
