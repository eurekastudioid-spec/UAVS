import { StudioApiClient } from "@satset/api-client";
import type { HealthResponse } from "@satset/shared-types";
import { useQuery } from "@tanstack/react-query";

import { useSettingsStore } from "../stores/settings";

export interface HealthSnapshot {
  health: HealthResponse;
  latencyMs: number;
  checkedAt: Date;
}

export const HEALTH_QUERY_KEY = "health" as const;

async function fetchHealthSnapshot(baseUrl: string, signal: AbortSignal): Promise<HealthSnapshot> {
  const client = new StudioApiClient({ baseUrl });
  const startedAt = performance.now();
  const health = await client.getHealth(signal);
  const latencyMs = Math.max(0, Math.round(performance.now() - startedAt));
  return { health, latencyMs, checkedAt: new Date() };
}

export function useHealthQuery() {
  const apiBaseUrl = useSettingsStore((state) => state.apiBaseUrl);
  return useQuery({
    queryKey: [HEALTH_QUERY_KEY, apiBaseUrl],
    queryFn: ({ signal }) => fetchHealthSnapshot(apiBaseUrl, signal),
    retry: false,
    refetchInterval: 30_000,
    staleTime: 10_000,
  });
}
