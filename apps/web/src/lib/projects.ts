import { StudioApiClient, type ProjectStatus } from "@satset/api-client";
import { useQuery } from "@tanstack/react-query";
import { useEffect, useMemo, useState } from "react";

import { useSettingsStore } from "../stores/settings";

/** One API client per base URL. All project queries use it so Settings changes apply everywhere. */
export function useStudioApi(): StudioApiClient {
  const apiBaseUrl = useSettingsStore((state) => state.apiBaseUrl);
  const authToken = useSettingsStore((state) => state.authToken);
  return useMemo(() => {
    const client = new StudioApiClient({ baseUrl: apiBaseUrl });
    client.setAccessToken(authToken);
    return client;
  }, [apiBaseUrl, authToken]);
}

export const projectKeys = {
  all: "projects",
  presets: "presets",
  list: (baseUrl: string, query: string, status: ProjectStatus | "all") =>
    ["projects", baseUrl, "list", query, status] as const,
  detail: (baseUrl: string, projectId: string) => ["projects", baseUrl, "detail", projectId] as const,
  configs: (baseUrl: string, projectId: string) =>
    ["projects", baseUrl, "configs", projectId] as const,
  assets: (baseUrl: string, projectId: string) => ["projects", baseUrl, "assets", projectId] as const,
  presetList: (baseUrl: string) => ["presets", baseUrl] as const,
};

/** Delay a fast-changing value (search text) so the API is not called on every key press. */
export function useDebouncedValue<T>(value: T, delayMs: number): T {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const timer = setTimeout(() => setDebounced(value), delayMs);
    return () => clearTimeout(timer);
  }, [value, delayMs]);
  return debounced;
}

export function useProjectListQuery(query: string, status: ProjectStatus | "all") {
  const api = useStudioApi();
  const baseUrl = api.getBaseUrl();
  return useQuery({
    queryKey: projectKeys.list(baseUrl, query.trim(), status),
    queryFn: ({ signal }) =>
      api.listProjects({ q: query.trim() || undefined, status: status === "all" ? undefined : status }, signal),
  });
}

export function useProjectDetailQuery(projectId: string | null) {
  const api = useStudioApi();
  const baseUrl = api.getBaseUrl();
  return useQuery({
    queryKey: projectKeys.detail(baseUrl, projectId ?? ""),
    queryFn: ({ signal }) => {
      if (!projectId) {
        throw new Error("ID proyek belum dipilih.");
      }
      return api.getProject(projectId, signal);
    },
    enabled: Boolean(projectId),
  });
}

export function useConfigHistoryQuery(projectId: string | null) {
  const api = useStudioApi();
  const baseUrl = api.getBaseUrl();
  return useQuery({
    queryKey: projectKeys.configs(baseUrl, projectId ?? ""),
    queryFn: ({ signal }) => {
      if (!projectId) {
        throw new Error("ID proyek belum dipilih.");
      }
      return api.listConfigVersions(projectId, signal);
    },
    enabled: Boolean(projectId),
  });
}

export function useProjectAssetsQuery(projectId: string | null) {
  const api = useStudioApi();
  const baseUrl = api.getBaseUrl();
  return useQuery({
    queryKey: projectKeys.assets(baseUrl, projectId ?? ""),
    queryFn: ({ signal }) => {
      if (!projectId) {
        throw new Error("ID proyek belum dipilih.");
      }
      return api.listAssets(projectId, signal);
    },
    enabled: Boolean(projectId),
  });
}

export function usePresetsQuery() {
  const api = useStudioApi();
  const baseUrl = api.getBaseUrl();
  return useQuery({
    queryKey: projectKeys.presetList(baseUrl),
    queryFn: ({ signal }) => api.listPresets(signal),
  });
}
