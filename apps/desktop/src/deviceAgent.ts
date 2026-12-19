import { invoke } from "@tauri-apps/api/core";
import { listen } from "@tauri-apps/api/event";
import { tempDir, join } from "@tauri-apps/api/path";

export interface DeviceAgentConfig {
  baseUrl: string;
  deviceName: string;
  fingerprint: string;
  platform?: string;
  ffmpegPath?: string;
}

export interface DeviceLicenseLease {
  valid: boolean;
  plan: string;
  status: string;
  expiresAt: string | null;
  trialEndsAt: string | null;
  offlineGraceHours: number;
  offlineValidUntil: string | null;
  source: "server" | "cache";
}

export interface DeviceAgentState {
  deviceId: string | null;
  status: "idle" | "registering" | "online" | "error";
  lastError: string | null;
  lastHeartbeatAt: string | null;
  license: DeviceLicenseLease | null;
  licenseError: string | null;
}

type StateListener = (state: DeviceAgentState) => void;

const TOKEN_KEY = "satset.deviceToken";
const ID_KEY = "satset.deviceId";
const LICENSE_KEY = "satset.licenseLease";

function loadCachedLease(): DeviceLicenseLease | null {
  try {
    const raw = localStorage.getItem(LICENSE_KEY);
    if (!raw) {
      return null;
    }
    const parsed = JSON.parse(raw) as DeviceLicenseLease;
    if (!parsed || typeof parsed.valid !== "boolean" || typeof parsed.plan !== "string") {
      return null;
    }
    return { ...parsed, source: "cache" };
  } catch {
    return null;
  }
}
const IS_TAURI =
  typeof window !== "undefined" && "__TAURI_INTERNALS__" in (window as unknown as Record<string, unknown>);

export class DeviceAgent {
  private readonly config: DeviceAgentConfig;
  private readonly listeners = new Set<StateListener>();
  private state: DeviceAgentState = {
    deviceId: null,
    status: "idle",
    lastError: null,
    lastHeartbeatAt: null,
    license: null,
    licenseError: null,
  };
  private token: string | null = null;
  private stopped = false;
  private heartbeatTimer: number | null = null;
  private pollTimer: number | null = null;
  private readonly runningRenderCommands = new Set<string>();

  constructor(config: DeviceAgentConfig) {
    this.config = config;
    this.state.deviceId = localStorage.getItem(ID_KEY);
    this.token = localStorage.getItem(TOKEN_KEY);
    const cached = loadCachedLease();
    if (cached) {
      this.state.license = cached.valid && this.withinGrace(cached) ? cached : null;
    }
  }

  private withinGrace(lease: DeviceLicenseLease): boolean {
    if (!lease.offlineValidUntil) {
      return false;
    }
    const until = new Date(lease.offlineValidUntil).getTime();
    return Number.isFinite(until) && until > Date.now();
  }

  getState(): DeviceAgentState {
    return this.state;
  }

  subscribe(listener: StateListener): () => void {
    this.listeners.add(listener);
    listener(this.state);
    return () => this.listeners.delete(listener);
  }

  private setState(patch: Partial<DeviceAgentState>): void {
    this.state = { ...this.state, ...patch };
    for (const listener of this.listeners) {
      listener(this.state);
    }
  }

  async start(): Promise<void> {
    if (this.stopped) {
      return;
    }
    if (!this.state.deviceId || !this.token) {
      await this.register();
    }
    if (this.state.deviceId && this.token) {
      this.setState({ status: "online", lastError: null });
      void this.heartbeat();
      void this.validateLicense();
      this.heartbeatTimer = window.setInterval(() => {
        void this.heartbeat();
        void this.validateLicense();
      }, 15_000);
      this.pollTimer = window.setInterval(() => void this.pollCommands(), 5_000);
      void this.pollCommands();
    }
  }

  stop(): void {
    this.stopped = true;
    if (this.heartbeatTimer !== null) {
      window.clearInterval(this.heartbeatTimer);
    }
    if (this.pollTimer !== null) {
      window.clearInterval(this.pollTimer);
    }
  }

  private async register(): Promise<void> {
    this.setState({ status: "registering", lastError: null });
    try {
      const response = await fetch(`${this.config.baseUrl}/devices/register`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: JSON.stringify({
          name: this.config.deviceName,
          fingerprint: this.config.fingerprint,
          platform: this.config.platform ?? "windows",
        }),
      });
      if (!response.ok) {
        throw new Error(`Registrasi perangkat gagal: HTTP ${response.status}`);
      }
      const payload = (await response.json()) as { device: { id: string }; deviceToken: string };
      this.state.deviceId = payload.device.id;
      this.token = payload.deviceToken;
      localStorage.setItem(ID_KEY, payload.device.id);
      localStorage.setItem(TOKEN_KEY, payload.deviceToken);
      this.setState({ deviceId: payload.device.id, status: "online", lastError: null });
    } catch (error) {
      this.setState({
        status: "error",
        lastError: error instanceof Error ? error.message : "Registrasi perangkat gagal.",
      });
    }
  }

  private async heartbeat(): Promise<void> {
    if (!this.state.deviceId || !this.token || this.stopped) {
      return;
    }
    try {
      const response = await fetch(`${this.config.baseUrl}/devices/${this.state.deviceId}/heartbeat`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Accept: "application/json",
          "X-Device-Token": this.token,
        },
        body: JSON.stringify({}),
      });
      if (!response.ok) {
        throw new Error(`Heartbeat gagal: HTTP ${response.status}`);
      }
      this.setState({ status: "online", lastError: null, lastHeartbeatAt: new Date().toISOString() });
    } catch (error) {
      this.setState({
        status: "error",
        lastError: error instanceof Error ? error.message : "Heartbeat gagal.",
      });
    }
  }

  private async validateLicense(): Promise<void> {
    if (!this.state.deviceId || !this.token || this.stopped) {
      return;
    }
    try {
      const response = await fetch(
        `${this.config.baseUrl}/devices/${this.state.deviceId}/license/validate`,
        {
          method: "POST",
          headers: { Accept: "application/json", "X-Device-Token": this.token },
        },
      );
      if (!response.ok) {
        throw new Error(`Validasi lisensi gagal: HTTP ${response.status}`);
      }
      const payload = (await response.json()) as Omit<DeviceLicenseLease, "source">;
      const lease: DeviceLicenseLease = {
        valid: Boolean(payload.valid),
        plan: String(payload.plan ?? "free"),
        status: String(payload.status ?? "unknown"),
        expiresAt: payload.expiresAt ?? null,
        trialEndsAt: payload.trialEndsAt ?? null,
        offlineGraceHours: Number(payload.offlineGraceHours ?? 0),
        offlineValidUntil: payload.offlineValidUntil ?? null,
        source: "server",
      };
      localStorage.setItem(LICENSE_KEY, JSON.stringify(lease));
      this.setState({ license: lease, licenseError: lease.valid ? null : "Lisensi tidak aktif." });
    } catch (error) {
      const cached = loadCachedLease();
      if (cached && cached.valid && this.withinGrace(cached)) {
        this.setState({
          license: cached,
          licenseError: "Server lisensi tidak dapat dihubungi. Masa tenggang offline dipakai.",
        });
        return;
      }
      this.setState({
        license: null,
        licenseError:
          error instanceof Error ? error.message : "Validasi lisensi gagal.",
      });
    }
  }

  private async pollCommands(): Promise<void> {
    if (!this.state.deviceId || !this.token || this.stopped) {
      return;
    }
    try {
      const response = await fetch(
        `${this.config.baseUrl}/devices/${this.state.deviceId}/commands?status=pending`,
        {
          method: "GET",
          headers: { Accept: "application/json", "X-Device-Token": this.token },
        },
      );
      if (!response.ok) {
        throw new Error(`Polling perintah gagal: HTTP ${response.status}`);
      }
      const commands = (await response.json()) as Array<{ id: string; commandType: string }>;
      for (const command of commands) {
        if (command.commandType === "render") {
          void this.executeRenderCommand(command.id);
          continue;
        }
        await this.handleCommand(command.id, command.commandType);
      }
    } catch (error) {
      this.setState({
        status: "error",
        lastError: error instanceof Error ? error.message : "Polling perintah gagal.",
      });
    }
  }

  private async handleCommand(commandId: string, commandType: string): Promise<void> {
    if (!this.state.deviceId || !this.token) {
      return;
    }
    // Only commands without a real implementation are reported as failed.
    const error = `Perintah ${commandType} belum didukung oleh agen desktop ini.`;
    await this.reportResult(commandId, "failed", 0, null, null, error);
  }

  private async reportResult(
    commandId: string,
    status: string,
    progress: number,
    log: string | null,
    result: Record<string, unknown> | null,
    error: string | null = null,
  ): Promise<void> {
    if (!this.state.deviceId || !this.token) {
      return;
    }
    try {
      await fetch(`${this.config.baseUrl}/devices/${this.state.deviceId}/commands/${commandId}/result`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Accept: "application/json",
          "X-Device-Token": this.token,
        },
        body: JSON.stringify({ status, progress, log, result, error }),
      });
    } catch {
      // Ignore reporting failures; next poll will retry.
    }
  }

  private async executeRenderCommand(commandId: string): Promise<void> {
    if (this.runningRenderCommands.has(commandId)) {
      return;
    }
    this.runningRenderCommands.add(commandId);
    try {
      if (!this.state.deviceId || !this.token) {
        return;
      }
      if (!this.state.license?.valid) {
        await this.reportResult(
          commandId,
          "failed",
          0,
          null,
          null,
          this.state.licenseError ?? "Lisensi tidak aktif. Render ditolak.",
        );
        return;
      }
      if (!IS_TAURI) {
        await this.reportResult(
          commandId,
          "failed",
          0,
          null,
          null,
          "Eksekusi FFmpeg lokal hanya tersedia saat aplikasi dijalankan melalui Tauri.",
        );
        return;
      }
      const specResponse = await fetch(
        `${this.config.baseUrl}/devices/${this.state.deviceId}/commands/${commandId}/render-spec`,
        { headers: { Accept: "application/json", "X-Device-Token": this.token ?? "" } },
      );
      if (!specResponse.ok) {
        throw new Error(`Spesifikasi render gagal dimuat: HTTP ${specResponse.status}`);
      }
      const spec = (await specResponse.json()) as {
        command: string[];
        totalDuration: number;
        outputPath: string;
        projectId: string;
        maxOutputBytes?: number;
        assets?: Array<{ assetId: string; serverPath: string }>;
      };
      const baseDir = await tempDir();
      const jobDir = await join(baseDir, `satset-render-${commandId}`);
      await invoke("create_dir", { path: jobDir });
      const pathMap = new Map<string, string>();
      for (const asset of spec.assets ?? []) {
        const url = `${this.config.baseUrl}/devices/${this.state.deviceId}/assets/${asset.assetId}/file?projectId=${spec.projectId ?? ""}`;
        const localPath = await join(jobDir, asset.assetId);
        await invoke("download_file", { url, token: this.token, path: localPath, maxBytes: null });
        pathMap.set(asset.serverPath, localPath);
      }
      const rewrite = (value: string): string => {
        let result = value;
        for (const [serverPath, localPath] of pathMap) {
          result = rewriteServerPath(result, serverPath, localPath);
        }
        return result;
      };
      const localCommand = spec.command.map(rewrite);
      const localOutput = await join(jobDir, "output.mp4");
      const localArgs = localCommand.map((arg) =>
        arePathsEqual(arg, spec.outputPath) ? localOutput : arg,
      );
      await this.reportResult(commandId, "running", 0, null, null);
      let unlisten: (() => void) | undefined;
      try {
        unlisten = await listen<{ commandId: string; progress: number; line: string }>("ffmpeg-progress", (event) => {
          if (event.payload?.commandId !== commandId) {
            return;
          }
          const progress = Number(event.payload?.progress ?? 0);
          void this.reportResult(commandId, "running", Math.round(progress), event.payload?.line ?? null, null);
        });
        await invoke<string>("run_ffmpeg", {
          commandId,
          ffmpeg: this.config.ffmpegPath ?? "ffmpeg",
          args: localArgs.slice(1),
          totalDuration: spec.totalDuration,
          stallTimeoutSeconds: 120,
        });
        const upload = await invoke<{ status: number; body: string }>("upload_file", {
          url: `${this.config.baseUrl}/devices/${this.state.deviceId}/commands/${commandId}/output`,
          token: this.token,
          path: localOutput,
          maxBytes: spec.maxOutputBytes ?? null,
        });
        let uploaded: { outputPath?: string; detail?: string; size?: number } = {};
        try {
          uploaded = JSON.parse(upload.body || "{}");
        } catch {
          uploaded = {};
        }
        if (upload.status < 200 || upload.status >= 300) {
          const detail = uploaded.detail ?? upload.body?.slice(0, 300) ?? "";
          throw new Error(`Upload output gagal: HTTP ${upload.status}${detail ? `: ${detail}` : ""}`);
        }
        if (!uploaded.outputPath) {
          throw new Error("Upload output gagal: path server tidak dikembalikan.");
        }
        await this.reportResult(
          commandId,
          "succeeded",
          100,
          null,
          { outputPath: uploaded.outputPath, localOutputPath: localOutput },
          null,
        );
      } finally {
        if (unlisten) {
          unlisten();
        }
      }
    } catch (error) {
      await this.reportResult(
        commandId,
        "failed",
        0,
        null,
        null,
        error instanceof Error ? error.message : "Eksekusi FFmpeg lokal gagal.",
      );
    } finally {
      this.runningRenderCommands.delete(commandId);
    }
  }
}

export function createFingerprint(): string {
  const existing = localStorage.getItem("satset.deviceFingerprint");
  if (existing) {
    return existing;
  }
  const value = (typeof crypto !== "undefined" && "randomUUID" in crypto)
    ? crypto.randomUUID()
    : `fp-${Math.random().toString(36).slice(2)}`;
  localStorage.setItem("satset.deviceFingerprint", value);
  return value;
}

export function normalizePathSeparators(value: string): string {
  return value.replace(/[\\/]/g, "/");
}

export function arePathsEqual(a: string, b: string): boolean {
  return normalizePathSeparators(a) === normalizePathSeparators(b);
}

export function rewriteServerPath(value: string, serverPath: string, localPath: string): string {
  if (!serverPath) {
    return value;
  }
  const pattern = new RegExp(
    serverPath
      .replace(/[\\/]/g, "\u0001")
      .replace(/[.*+?^${}()|[\]\\]/g, "\\$&")
      .split("\u0001")
      .join("[\\\\/]"),
    "g",
  );
  return value.replace(pattern, () => localPath);
}
