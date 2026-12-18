/** Typed HTTP client for the ULTIMATE AUTO VIDEO STUDIO backend. */
import {
  parseProjectConfig,
  type ProjectConfig,
  type ProjectPlaylist,
  type ProjectRender,
} from "@satset/project-schema";
import type { HealthResponse } from "@satset/shared-types";

export const DEFAULT_API_BASE_URL = "/api/v1";

export type ApiErrorCode = "network_error" | "timeout" | "http_error" | "invalid_response";

export class ApiError extends Error {
  readonly status: number;
  readonly code: ApiErrorCode;

  constructor(message: string, status = 0, code: ApiErrorCode = "network_error") {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

export interface ApiClientOptions {
  baseUrl?: string;
  fetchImpl?: typeof fetch;
  timeoutMs?: number;
}

/* -------------------------------------------------------------------------- */
/* Project Manager contracts (mirror backend/app/schemas/projects.py)          */
/* -------------------------------------------------------------------------- */

export type ProjectStatus = "draft" | "active" | "archived";
export type AssetKind = "visual" | "audio";
export type PresetPayload = Pick<ProjectConfig, "render" | "playlist">;

export interface AssetCounts {
  audioAssetCount: number;
  visualAssetCount: number;
  invalidAssetCount: number;
}

export interface ProjectSummary {
  id: string;
  name: string;
  description: string | null;
  status: ProjectStatus;
  schemaVersion: number;
  currentConfigVersion: number;
  counts: AssetCounts;
  createdAt: string;
  updatedAt: string;
}

export interface ProjectDetail extends ProjectSummary {
  config: ProjectConfig;
  configUpdatedAt: string | null;
}

export interface ProjectListResponse {
  items: ProjectSummary[];
  total: number;
}

export interface ProjectCreateInput {
  name: string;
  description?: string | null;
  status?: ProjectStatus;
  config?: ProjectConfig;
}

export interface ProjectUpdateInput {
  name?: string;
  description?: string | null;
  status?: ProjectStatus;
}

export interface ConfigVersionSummary {
  version: number;
  schemaVersion: number;
  name: string;
  mode: ProjectPlaylist["mode"];
  resolution: ProjectRender["resolution"];
  fps: number;
  videoCodec: string;
  createdAt: string;
  isCurrent: boolean;
}

export interface ConfigVersionDetail {
  version: number;
  schemaVersion: number;
  config: ProjectConfig;
  createdAt: string;
  isCurrent: boolean;
}

export interface ConfigHistoryResponse {
  items: ConfigVersionSummary[];
  total: number;
}

export interface ProjectExportDocument {
  format: "satset-studio.project";
  formatVersion: 1;
  exportedAt: string;
  generator: string;
  project: {
    name: string;
    description: string | null;
    status: ProjectStatus;
    config: ProjectConfig;
  };
}

export interface PresetResponse {
  id: string;
  name: string;
  kind: string;
  schemaVersion: number;
  isBuiltin: boolean;
  config: PresetPayload;
  createdAt: string;
  updatedAt: string;
}

export interface PresetListResponse {
  items: PresetResponse[];
  total: number;
}

export interface PresetCreateInput {
  name: string;
  config: PresetPayload;
}

export interface AssetResponse {
  id: string;
  projectId: string;
  kind: AssetKind;
  filename: string;
  relativePath: string;
  sizeBytes: number;
  durationSeconds: number | null;
  sha256: string | null;
  metadata: Record<string, unknown>;
  isValid: boolean;
  validationError: string | null;
  hasThumbnail: boolean;
  createdAt: string;
  updatedAt: string;
}

export interface AssetListResponse {
  items: AssetResponse[];
  total: number;
}

export interface AssetScanRequest {
  folder: string;
  kind: AssetKind;
}

export interface AssetScanResponse {
  folder: string;
  kind: AssetKind;
  scanned: number;
  added: number;
  updated: number;
  removed: number;
  invalid: number;
  skippedFiles: number;
  assets: AssetResponse[];
}

/* ------------------------ Auth and licenses (PHASE 9) ---------------------- */

export interface AuthUser {
  id: string;
  email: string;
  displayName: string;
  isActive: boolean;
  isSuperadmin: boolean;
  createdAt: string;
}

export interface AuthOrganization {
  id: string;
  name: string;
  slug: string;
  plan: string;
  role: string;
}

export interface LicenseUsage {
  projects: number;
  devices: number;
  rendersThisMonth: number;
}

export interface LicenseSummary {
  plan: string;
  planLabel: string;
  status: string;
  valid: boolean;
  isLocal: boolean;
  licenseId: string | null;
  trialEndsAt: string | null;
  expiresAt: string | null;
  offlineGraceHours: number;
  maxDevices: number | null;
  maxProjects: number | null;
  maxRendersPerMonth: number | null;
  features: Record<string, unknown>;
  usage: LicenseUsage;
}

export interface AuthResponse {
  token: string;
  tokenType: string;
  expiresInSeconds: number;
  user: AuthUser;
  organization: AuthOrganization;
  organizations: AuthOrganization[];
  license: LicenseSummary;
}

export interface AuthMeResponse {
  user: AuthUser;
  organization: AuthOrganization;
  organizations: AuthOrganization[];
  license: LicenseSummary;
}

export interface AuthRegisterInput {
  email: string;
  password: string;
  displayName: string;
  organizationName: string;
}

export interface AuthLoginInput {
  email: string;
  password: string;
}

/** Remove trailing slashes. Empty input falls back to the relative default. */
export function normalizeBaseUrl(baseUrl: string | undefined): string {
  const trimmed = (baseUrl ?? "").trim();
  if (!trimmed) {
    return DEFAULT_API_BASE_URL;
  }
  return trimmed.replace(/\/+$/, "");
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function invalidResponse(what: string): ApiError {
  return new ApiError(`Respons ${what} dari server tidak sesuai kontrak.`, 0, "invalid_response");
}

/** Runtime guard: the UI never renders fields from an unexpected payload. */
export function isHealthResponse(value: unknown): value is HealthResponse {
  if (!isRecord(value) || !isRecord(value.database)) {
    return false;
  }
  const database = value.database;
  return (
    (value.status === "ok" || value.status === "degraded") &&
    typeof value.service === "string" &&
    typeof value.version === "string" &&
    typeof value.environment === "string" &&
    typeof value.timestamp === "string" &&
    typeof database.connected === "boolean" &&
    (database.dialect === null || typeof database.dialect === "string") &&
    (database.schema_revision === null || typeof database.schema_revision === "string") &&
    (database.message === null || typeof database.message === "string")
  );
}

function isProjectStatus(value: unknown): value is ProjectStatus {
  return value === "draft" || value === "active" || value === "archived";
}

function isAssetKind(value: unknown): value is AssetKind {
  return value === "visual" || value === "audio";
}

function parseConfig(value: unknown): ProjectConfig {
  const parsed = parseProjectConfig(value);
  if (!parsed.success) {
    throw invalidResponse("konfigurasi proyek");
  }
  return parsed.data;
}

function parseCounts(value: unknown): AssetCounts {
  if (!isRecord(value)) {
    throw invalidResponse("jumlah aset");
  }
  const { audioAssetCount, visualAssetCount, invalidAssetCount } = value;
  if (
    typeof audioAssetCount !== "number" ||
    typeof visualAssetCount !== "number" ||
    typeof invalidAssetCount !== "number"
  ) {
    throw invalidResponse("jumlah aset");
  }
  return { audioAssetCount, visualAssetCount, invalidAssetCount };
}

function parseProjectSummary(value: unknown): ProjectSummary {
  if (!isRecord(value)) {
    throw invalidResponse("daftar proyek");
  }
  const {
    id,
    name,
    description,
    status,
    schemaVersion,
    currentConfigVersion,
    counts,
    createdAt,
    updatedAt,
  } = value;
  if (
    typeof id !== "string" ||
    typeof name !== "string" ||
    (description !== null && typeof description !== "string") ||
    !isProjectStatus(status) ||
    typeof schemaVersion !== "number" ||
    typeof currentConfigVersion !== "number" ||
    typeof createdAt !== "string" ||
    typeof updatedAt !== "string"
  ) {
    throw invalidResponse("proyek");
  }
  return {
    id,
    name,
    description,
    status,
    schemaVersion,
    currentConfigVersion,
    counts: parseCounts(counts),
    createdAt,
    updatedAt,
  };
}

function parseProjectDetail(value: unknown): ProjectDetail {
  const summary = parseProjectSummary(value);
  if (!isRecord(value)) {
    throw invalidResponse("proyek");
  }
  if (value.configUpdatedAt !== null && typeof value.configUpdatedAt !== "string") {
    throw invalidResponse("proyek");
  }
  return {
    ...summary,
    config: parseConfig(value.config),
    configUpdatedAt: value.configUpdatedAt,
  };
}

function parseProjectList(value: unknown): ProjectListResponse {
  if (!isRecord(value) || !Array.isArray(value.items)) {
    throw invalidResponse("daftar proyek");
  }
  return { items: value.items.map(parseProjectSummary), total: Number(value.total ?? 0) };
}

function parseConfigVersionSummary(value: unknown): ConfigVersionSummary {
  if (!isRecord(value)) {
    throw invalidResponse("riwayat konfigurasi");
  }
  const { version, schemaVersion, name, mode, resolution, fps, videoCodec, createdAt, isCurrent } =
    value;
  if (
    typeof version !== "number" ||
    typeof schemaVersion !== "number" ||
    typeof name !== "string" ||
    !["L1", "L2", "L3", "L4"].includes(String(mode)) ||
    !["720p", "1080p", "1440p", "2160p"].includes(String(resolution)) ||
    typeof fps !== "number" ||
    typeof videoCodec !== "string" ||
    typeof createdAt !== "string" ||
    typeof isCurrent !== "boolean"
  ) {
    throw invalidResponse("riwayat konfigurasi");
  }
  return {
    version,
    schemaVersion,
    name,
    mode: mode as ProjectPlaylist["mode"],
    resolution: resolution as ProjectRender["resolution"],
    fps,
    videoCodec,
    createdAt,
    isCurrent,
  };
}

function parseConfigHistory(value: unknown): ConfigHistoryResponse {
  if (!isRecord(value) || !Array.isArray(value.items)) {
    throw invalidResponse("riwayat konfigurasi");
  }
  return {
    items: value.items.map(parseConfigVersionSummary),
    total: Number(value.total ?? 0),
  };
}

function parseConfigVersionDetail(value: unknown): ConfigVersionDetail {
  if (!isRecord(value)) {
    throw invalidResponse("versi konfigurasi");
  }
  const { version, schemaVersion, createdAt, isCurrent } = value;
  if (
    typeof version !== "number" ||
    typeof schemaVersion !== "number" ||
    typeof createdAt !== "string" ||
    typeof isCurrent !== "boolean"
  ) {
    throw invalidResponse("versi konfigurasi");
  }
  return {
    version,
    schemaVersion,
    config: parseConfig(value.config),
    createdAt,
    isCurrent,
  };
}

function parsePresetPayload(value: unknown): PresetPayload {
  const config = parseConfig({ schemaVersion: 1, name: "preset", ...(isRecord(value) ? value : {}) });
  return { render: config.render, playlist: config.playlist };
}

function parsePreset(value: unknown): PresetResponse {
  if (!isRecord(value)) {
    throw invalidResponse("preset");
  }
  const { id, name, kind, schemaVersion, isBuiltin, createdAt, updatedAt } = value;
  if (
    typeof id !== "string" ||
    typeof name !== "string" ||
    typeof kind !== "string" ||
    typeof schemaVersion !== "number" ||
    typeof isBuiltin !== "boolean" ||
    typeof createdAt !== "string" ||
    typeof updatedAt !== "string"
  ) {
    throw invalidResponse("preset");
  }
  return {
    id,
    name,
    kind,
    schemaVersion,
    isBuiltin,
    config: parsePresetPayload(value.config),
    createdAt,
    updatedAt,
  };
}

function parsePresetList(value: unknown): PresetListResponse {
  if (!isRecord(value) || !Array.isArray(value.items)) {
    throw invalidResponse("daftar preset");
  }
  return { items: value.items.map(parsePreset), total: Number(value.total ?? 0) };
}

function parseAsset(value: unknown): AssetResponse {
  if (!isRecord(value)) {
    throw invalidResponse("aset");
  }
  const {
    id,
    projectId,
    kind,
    filename,
    relativePath,
    sizeBytes,
    durationSeconds,
    sha256,
    metadata,
    isValid,
    validationError,
    hasThumbnail,
    createdAt,
    updatedAt,
  } = value;
  if (
    typeof id !== "string" ||
    typeof projectId !== "string" ||
    !isAssetKind(kind) ||
    typeof filename !== "string" ||
    typeof relativePath !== "string" ||
    typeof sizeBytes !== "number" ||
    (durationSeconds !== null && typeof durationSeconds !== "number") ||
    (sha256 !== null && typeof sha256 !== "string") ||
    !isRecord(metadata) ||
    typeof isValid !== "boolean" ||
    (validationError !== null && typeof validationError !== "string") ||
    typeof hasThumbnail !== "boolean" ||
    typeof createdAt !== "string" ||
    typeof updatedAt !== "string"
  ) {
    throw invalidResponse("aset");
  }
  return {
    id,
    projectId,
    kind,
    filename,
    relativePath,
    sizeBytes,
    durationSeconds,
    sha256,
    metadata,
    isValid,
    validationError,
    hasThumbnail,
    createdAt,
    updatedAt,
  };
}

function parseAssetList(value: unknown): AssetListResponse {
  if (!isRecord(value) || !Array.isArray(value.items)) {
    throw invalidResponse("daftar aset");
  }
  return { items: value.items.map(parseAsset), total: Number(value.total ?? 0) };
}

function parseAssetScan(value: unknown): AssetScanResponse {
  if (!isRecord(value) || !Array.isArray(value.assets)) {
    throw invalidResponse("hasil scan aset");
  }
  const { folder, kind, scanned, added, updated, removed, invalid, skippedFiles } = value;
  if (
    typeof folder !== "string" ||
    !isAssetKind(kind) ||
    typeof scanned !== "number" ||
    typeof added !== "number" ||
    typeof updated !== "number" ||
    typeof removed !== "number" ||
    typeof invalid !== "number" ||
    typeof skippedFiles !== "number"
  ) {
    throw invalidResponse("hasil scan aset");
  }
  return {
    folder,
    kind,
    scanned,
    added,
    updated,
    removed,
    invalid,
    skippedFiles,
    assets: value.assets.map(parseAsset),
  };
}

function parseExportDocument(value: unknown): ProjectExportDocument {
  if (!isRecord(value) || !isRecord(value.project)) {
    throw invalidResponse("ekspor proyek");
  }
  const { format, formatVersion, exportedAt, generator, project } = value;
  if (
    format !== "satset-studio.project" ||
    formatVersion !== 1 ||
    typeof exportedAt !== "string" ||
    typeof generator !== "string" ||
    typeof project.name !== "string" ||
    (project.description !== null && typeof project.description !== "string") ||
    !isProjectStatus(project.status)
  ) {
    throw invalidResponse("ekspor proyek");
  }
  return {
    format,
    formatVersion,
    exportedAt,
    generator,
    project: {
      name: project.name,
      description: project.description,
      status: project.status,
      config: parseConfig(project.config),
    },
  };
}

/** Turn FastAPI error bodies (string detail or validation list) into one message. */
function extractErrorDetail(body: unknown): string {
  if (!isRecord(body)) {
    return "";
  }
  if (typeof body.detail === "string") {
    return body.detail;
  }
  if (Array.isArray(body.detail)) {
    const first = body.detail[0];
    if (isRecord(first) && typeof first.msg === "string") {
      const location = Array.isArray(first.loc)
        ? first.loc.filter((part) => typeof part === "string" && part !== "body").join(".")
        : "";
      return location ? `${location}: ${first.msg}` : first.msg;
    }
  }
  return "";
}

function parseAuthUser(value: unknown): AuthUser {
  if (!isRecord(value)) {
    throw invalidResponse("pengguna");
  }
  const { id, email, displayName, isActive, isSuperadmin, createdAt } = value;
  if (
    typeof id !== "string" ||
    typeof email !== "string" ||
    typeof displayName !== "string" ||
    typeof isActive !== "boolean" ||
    typeof isSuperadmin !== "boolean" ||
    typeof createdAt !== "string"
  ) {
    throw invalidResponse("pengguna");
  }
  return { id, email, displayName, isActive, isSuperadmin, createdAt };
}

function parseAuthOrganization(value: unknown): AuthOrganization {
  if (!isRecord(value)) {
    throw invalidResponse("organisasi");
  }
  const { id, name, slug, plan, role } = value;
  if (
    typeof id !== "string" ||
    typeof name !== "string" ||
    typeof slug !== "string" ||
    typeof plan !== "string" ||
    typeof role !== "string"
  ) {
    throw invalidResponse("organisasi");
  }
  return { id, name, slug, plan, role };
}

function parseLicenseSummary(value: unknown): LicenseSummary {
  if (!isRecord(value) || !isRecord(value.usage)) {
    throw invalidResponse("lisensi");
  }
  const { plan, planLabel, status, valid, isLocal, licenseId, trialEndsAt, expiresAt } = value;
  const { offlineGraceHours, maxDevices, maxProjects, maxRendersPerMonth, features, usage } =
    value;
  const { projects, devices, rendersThisMonth } = usage;
  if (
    typeof plan !== "string" ||
    typeof planLabel !== "string" ||
    typeof status !== "string" ||
    typeof valid !== "boolean" ||
    typeof isLocal !== "boolean" ||
    (licenseId !== null && typeof licenseId !== "string") ||
    (trialEndsAt !== null && typeof trialEndsAt !== "string") ||
    (expiresAt !== null && typeof expiresAt !== "string") ||
    typeof offlineGraceHours !== "number" ||
    (maxDevices !== null && typeof maxDevices !== "number") ||
    (maxProjects !== null && typeof maxProjects !== "number") ||
    (maxRendersPerMonth !== null && typeof maxRendersPerMonth !== "number") ||
    !isRecord(features) ||
    typeof projects !== "number" ||
    typeof devices !== "number" ||
    typeof rendersThisMonth !== "number"
  ) {
    throw invalidResponse("lisensi");
  }
  return {
    plan,
    planLabel,
    status,
    valid,
    isLocal,
    licenseId,
    trialEndsAt,
    expiresAt,
    offlineGraceHours,
    maxDevices,
    maxProjects,
    maxRendersPerMonth,
    features,
    usage: { projects, devices, rendersThisMonth },
  };
}

function parseAuthResponse(value: unknown): AuthResponse {
  if (!isRecord(value)) {
    throw invalidResponse("login");
  }
  if (typeof value.token !== "string" || typeof value.tokenType !== "string") {
    throw invalidResponse("login");
  }
  if (typeof value.expiresInSeconds !== "number" || !Array.isArray(value.organizations)) {
    throw invalidResponse("login");
  }
  return {
    token: value.token,
    tokenType: value.tokenType,
    expiresInSeconds: value.expiresInSeconds,
    user: parseAuthUser(value.user),
    organization: parseAuthOrganization(value.organization),
    organizations: value.organizations.map(parseAuthOrganization),
    license: parseLicenseSummary(value.license),
  };
}

function parseAuthMe(value: unknown): AuthMeResponse {
  if (!isRecord(value) || !Array.isArray(value.organizations)) {
    throw invalidResponse("akun");
  }
  return {
    user: parseAuthUser(value.user),
    organization: parseAuthOrganization(value.organization),
    organizations: value.organizations.map(parseAuthOrganization),
    license: parseLicenseSummary(value.license),
  };
}

export class StudioApiClient {
  private readonly baseUrl: string;
  private readonly fetchImpl: typeof fetch;
  private readonly timeoutMs: number;
  private accessToken: string | null = null;

  constructor(options: ApiClientOptions = {}) {
    this.baseUrl = normalizeBaseUrl(options.baseUrl);
    this.fetchImpl = options.fetchImpl ?? ((input, init) => fetch(input, init));
    this.timeoutMs = options.timeoutMs ?? 8000;
  }

  getBaseUrl(): string {
    return this.baseUrl;
  }

  setAccessToken(token: string | null): void {
    this.accessToken = token?.trim() || null;
  }

  private url(path: string): string {
    return `${this.baseUrl}${path.startsWith("/") ? path : `/${path}`}`;
  }

  async request<T>(path: string, init: RequestInit = {}, timeoutMs = this.timeoutMs): Promise<T> {
    const controller = new AbortController();
    let timedOut = false;
    const timer = setTimeout(() => {
      timedOut = true;
      controller.abort();
    }, timeoutMs);
    const externalSignal = init.signal;
    const forwardAbort = () => controller.abort();

    if (externalSignal?.aborted) {
      controller.abort();
    } else {
      externalSignal?.addEventListener("abort", forwardAbort, { once: true });
    }

    try {
      const response = await this.fetchImpl(this.url(path), {
        ...init,
        signal: controller.signal,
        headers: {
          Accept: "application/json",
          ...(this.accessToken ? { Authorization: `Bearer ${this.accessToken}` } : {}),
          ...init.headers,
        },
      });

      if (!response.ok) {
        let detail = "";
        try {
          const body: unknown = await response.json();
          detail = extractErrorDetail(body);
        } catch {
          // Body is not JSON. The status code is enough to report the failure.
        }
        throw new ApiError(
          detail || `Server membalas dengan status HTTP ${response.status}.`,
          response.status,
          "http_error",
        );
      }

      if (response.status === 204) {
        return undefined as T;
      }

      try {
        return (await response.json()) as T;
      } catch {
        throw new ApiError("Respons server bukan JSON yang valid.", response.status, "invalid_response");
      }
    } catch (error) {
      if (error instanceof ApiError) {
        throw error;
      }
      if (timedOut) {
        throw new ApiError(
          `Waktu koneksi habis setelah ${timeoutMs} ms. Pastikan backend berjalan.`,
          0,
          "timeout",
        );
      }
      if (externalSignal?.aborted) {
        throw new ApiError("Permintaan dibatalkan.", 0, "network_error");
      }
      throw new ApiError(
        "Tidak dapat terhubung ke backend. Periksa alamat API dan pastikan server berjalan.",
        0,
        "network_error",
      );
    } finally {
      clearTimeout(timer);
      externalSignal?.removeEventListener("abort", forwardAbort);
    }
  }

  private postJson<T>(
    path: string,
    body: unknown,
    method = "POST",
    timeoutMs = this.timeoutMs,
  ): Promise<T> {
    return this.request<T>(
      path,
      {
        method,
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      },
      timeoutMs,
    );
  }

  async getHealth(signal?: AbortSignal): Promise<HealthResponse> {
    const payload = await this.request<unknown>("/health", { method: "GET", signal });
    if (!isHealthResponse(payload)) {
      throw new ApiError("Respons health dari server tidak sesuai kontrak.", 0, "invalid_response");
    }
    return payload;
  }

  /* ------------------------------ Projects ------------------------------ */

  async listProjects(
    params: { q?: string; status?: ProjectStatus } = {},
    signal?: AbortSignal,
  ): Promise<ProjectListResponse> {
    const search = new URLSearchParams();
    if (params.q?.trim()) {
      search.set("q", params.q.trim());
    }
    if (params.status) {
      search.set("status", params.status);
    }
    const suffix = search.toString() ? `?${search.toString()}` : "";
    const payload = await this.request<unknown>(`/projects${suffix}`, { method: "GET", signal });
    return parseProjectList(payload);
  }

  async createProject(input: ProjectCreateInput): Promise<ProjectDetail> {
    return parseProjectDetail(await this.postJson<unknown>("/projects", input));
  }

  async getProject(projectId: string, signal?: AbortSignal): Promise<ProjectDetail> {
    const payload = await this.request<unknown>(`/projects/${encodeURIComponent(projectId)}`, {
      method: "GET",
      signal,
    });
    return parseProjectDetail(payload);
  }

  async updateProject(projectId: string, input: ProjectUpdateInput): Promise<ProjectDetail> {
    const payload = await this.postJson<unknown>(
      `/projects/${encodeURIComponent(projectId)}`,
      input,
      "PATCH",
    );
    return parseProjectDetail(payload);
  }

  async deleteProject(projectId: string): Promise<void> {
    await this.request<void>(`/projects/${encodeURIComponent(projectId)}`, { method: "DELETE" });
  }

  async duplicateProject(projectId: string): Promise<ProjectDetail> {
    const payload = await this.request<unknown>(
      `/projects/${encodeURIComponent(projectId)}/duplicate`,
      { method: "POST" },
    );
    return parseProjectDetail(payload);
  }

  async saveProjectConfig(projectId: string, config: ProjectConfig): Promise<ProjectDetail> {
    const payload = await this.postJson<unknown>(
      `/projects/${encodeURIComponent(projectId)}/config`,
      config,
      "PUT",
    );
    return parseProjectDetail(payload);
  }

  async listConfigVersions(projectId: string, signal?: AbortSignal): Promise<ConfigHistoryResponse> {
    const payload = await this.request<unknown>(
      `/projects/${encodeURIComponent(projectId)}/configs`,
      { method: "GET", signal },
    );
    return parseConfigHistory(payload);
  }

  async getConfigVersion(projectId: string, version: number): Promise<ConfigVersionDetail> {
    const payload = await this.request<unknown>(
      `/projects/${encodeURIComponent(projectId)}/configs/${version}`,
      { method: "GET" },
    );
    return parseConfigVersionDetail(payload);
  }

  async restoreConfigVersion(projectId: string, version: number): Promise<ProjectDetail> {
    const payload = await this.request<unknown>(
      `/projects/${encodeURIComponent(projectId)}/configs/${version}/restore`,
      { method: "POST" },
    );
    return parseProjectDetail(payload);
  }

  async exportProject(projectId: string, signal?: AbortSignal): Promise<ProjectExportDocument> {
    const payload = await this.request<unknown>(
      `/projects/${encodeURIComponent(projectId)}/export`,
      { method: "GET", signal },
    );
    return parseExportDocument(payload);
  }

  async importProject(document: unknown): Promise<ProjectDetail> {
    return parseProjectDetail(await this.postJson<unknown>("/projects/import", document));
  }

  /* ------------------------------- Presets ------------------------------ */

  async listPresets(signal?: AbortSignal): Promise<PresetListResponse> {
    const payload = await this.request<unknown>("/presets", { method: "GET", signal });
    return parsePresetList(payload);
  }

  async createPreset(input: PresetCreateInput): Promise<PresetResponse> {
    return parsePreset(await this.postJson<unknown>("/presets", input));
  }

  async deletePreset(presetId: string): Promise<void> {
    await this.request<void>(`/presets/${encodeURIComponent(presetId)}`, { method: "DELETE" });
  }

  /* -------------------------------- Assets ------------------------------ */

  async listAssets(projectId: string, signal?: AbortSignal): Promise<AssetListResponse> {
    const payload = await this.request<unknown>(
      `/projects/${encodeURIComponent(projectId)}/assets`,
      { method: "GET", signal },
    );
    return parseAssetList(payload);
  }

  async scanProjectAssets(projectId: string, input: AssetScanRequest): Promise<AssetScanResponse> {
    return parseAssetScan(
      await this.postJson<unknown>(
        `/projects/${encodeURIComponent(projectId)}/scan`,
        input,
        "POST",
        180_000,
      ),
    );
  }

  /* --------------------------- Auth & licenses --------------------------- */

  async register(input: AuthRegisterInput): Promise<AuthResponse> {
    return parseAuthResponse(await this.postJson<unknown>("/auth/register", input));
  }

  async login(input: AuthLoginInput): Promise<AuthResponse> {
    return parseAuthResponse(await this.postJson<unknown>("/auth/login", input));
  }

  async getMe(signal?: AbortSignal): Promise<AuthMeResponse> {
    return parseAuthMe(await this.request<unknown>("/auth/me", { method: "GET", signal }));
  }

  async logout(signal?: AbortSignal): Promise<void> {
    await this.request<void>("/auth/logout", { method: "POST", signal });
  }

  async getCurrentLicense(signal?: AbortSignal): Promise<LicenseSummary> {
    const payload = await this.request<unknown>("/licenses/current", { method: "GET", signal });
    return parseLicenseSummary(payload);
  }

  async activateLicense(licenseKey: string): Promise<LicenseSummary> {
    const payload = await this.postJson<unknown>("/licenses/activate", { licenseKey });
    return parseLicenseSummary(payload);
  }

  /** Direct URL for an asset thumbnail. `version` busts the cache after a rescan. */
  assetThumbnailUrl(projectId: string, assetId: string, version?: string): string {
    const base = this.url(
      `/projects/${encodeURIComponent(projectId)}/assets/${encodeURIComponent(assetId)}/thumbnail`,
    );
    return version ? `${base}?v=${encodeURIComponent(version)}` : base;
  }
}

export function createApiClient(baseUrl?: string): StudioApiClient {
  return new StudioApiClient({ baseUrl });
}
