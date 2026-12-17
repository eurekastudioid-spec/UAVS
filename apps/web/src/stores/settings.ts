import { create } from "zustand";
import { createJSONStorage, persist } from "zustand/middleware";

const envBaseUrl = (import.meta.env.VITE_API_BASE_URL ?? "").trim();

/** Relative /api/v1 is proxied by Vite in development and by nginx in production. */
export const DEFAULT_WEB_API_BASE_URL = envBaseUrl || "/api/v1";

interface SettingsState {
  apiBaseUrl: string;
  setApiBaseUrl: (url: string) => void;
  resetApiBaseUrl: () => void;
}

export const useSettingsStore = create<SettingsState>()(
  persist(
    (set) => ({
      apiBaseUrl: DEFAULT_WEB_API_BASE_URL,
      setApiBaseUrl: (url) => set({ apiBaseUrl: url.trim().replace(/\/+$/, "") }),
      resetApiBaseUrl: () => set({ apiBaseUrl: DEFAULT_WEB_API_BASE_URL }),
    }),
    {
      name: "satset-studio-settings",
      version: 1,
      storage: createJSONStorage(() => localStorage),
      partialize: (state) => ({ apiBaseUrl: state.apiBaseUrl }),
    },
  ),
);

/** Accept a relative path or an absolute http(s) URL, without whitespace. */
export function isValidApiBaseUrl(value: string): boolean {
  const trimmed = value.trim();
  if (!trimmed || /\s/.test(trimmed)) {
    return false;
  }
  return trimmed.startsWith("/") || /^https?:\/\/[^/]+/.test(trimmed);
}
