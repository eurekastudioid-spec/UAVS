/** Shared contracts between the backend API, web shell, and desktop shell. */

export type HealthStatus = "ok" | "degraded";

export interface DatabaseHealth {
  connected: boolean;
  dialect: string | null;
  schema_revision: string | null;
  message: string | null;
}

export interface HealthResponse {
  status: HealthStatus;
  service: string;
  version: string;
  environment: string;
  database: DatabaseHealth;
  timestamp: string;
}

export const APP_NAME = "ULTIMATE AUTO VIDEO STUDIO";
export const RELEASE_STAGE = "PHASE 11";

export type StudioModuleId =
  | "dashboard"
  | "projects"
  | "video-studio"
  | "looper-studio"
  | "audio-studio"
  | "visualizer"
  | "lyrics"
  | "timeline"
  | "playlists"
  | "youtube"
  | "render-queue"
  | "settings";

export const STUDIO_MODULE_IDS: readonly StudioModuleId[] = [
  "dashboard",
  "projects",
  "video-studio",
  "looper-studio",
  "audio-studio",
  "visualizer",
  "lyrics",
  "timeline",
  "playlists",
  "youtube",
  "render-queue",
  "settings",
];
