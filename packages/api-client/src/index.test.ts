import { describe, expect, it, vi } from "vitest";

import type { HealthResponse } from "@satset/shared-types";

import { ApiError, StudioApiClient, normalizeBaseUrl } from "./index";

const healthyBody: HealthResponse = {
  status: "ok",
  service: "ULTIMATE AUTO VIDEO STUDIO",
  version: "0.1.0",
  environment: "development",
  database: {
    connected: true,
    dialect: "sqlite",
    schema_revision: "0001_initial",
    message: null,
  },
  timestamp: "2026-12-16T10:00:00Z",
};

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("normalizeBaseUrl", () => {
  it("returns the relative default for empty values", () => {
    expect(normalizeBaseUrl(undefined)).toBe("/api/v1");
    expect(normalizeBaseUrl("   ")).toBe("/api/v1");
  });

  it("removes trailing slashes and whitespace", () => {
    expect(normalizeBaseUrl(" http://127.0.0.1:8000/api/v1/// ")).toBe("http://127.0.0.1:8000/api/v1");
    expect(normalizeBaseUrl("/api/v1/")).toBe("/api/v1");
  });
});

describe("StudioApiClient", () => {
  it("fetches and validates the health payload", async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse(healthyBody));
    const client = new StudioApiClient({
      baseUrl: "http://127.0.0.1:8000/api/v1/",
      fetchImpl: fetchMock as unknown as typeof fetch,
    });

    const health = await client.getHealth();

    expect(health.status).toBe("ok");
    expect(health.database.schema_revision).toBe("0001_initial");
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("http://127.0.0.1:8000/api/v1/health");
    expect(init.method).toBe("GET");
    expect(init.signal).toBeInstanceOf(AbortSignal);
  });

  it("uses a relative URL for the default base", async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse(healthyBody));
    const client = new StudioApiClient({ fetchImpl: fetchMock as unknown as typeof fetch });
    await client.getHealth();
    expect(fetchMock.mock.calls[0]?.[0]).toBe("/api/v1/health");
  });

  it("turns a non-JSON error body into an HTTP ApiError", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValue(new Response("upstream down", { status: 503, statusText: "Unavailable" }));
    const client = new StudioApiClient({ fetchImpl: fetchMock as unknown as typeof fetch });

    await expect(client.getHealth()).rejects.toMatchObject({
      name: "ApiError",
      status: 503,
      code: "http_error",
      message: "Server membalas dengan status HTTP 503.",
    });
  });

  it("surfaces a JSON error detail from the backend", async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse({ detail: "Akses ditolak." }, 403));
    const client = new StudioApiClient({ fetchImpl: fetchMock as unknown as typeof fetch });

    await expect(client.getHealth()).rejects.toMatchObject({
      status: 403,
      code: "http_error",
      message: "Akses ditolak.",
    });
  });

  it("rejects a payload that does not match the health contract", async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse({ status: "ok" }));
    const client = new StudioApiClient({ fetchImpl: fetchMock as unknown as typeof fetch });

    await expect(client.getHealth()).rejects.toMatchObject({
      code: "invalid_response",
      status: 0,
    });
  });

  it("reports a network failure with a clear message", async () => {
    const fetchMock = vi.fn().mockRejectedValue(new TypeError("fetch failed"));
    const client = new StudioApiClient({ fetchImpl: fetchMock as unknown as typeof fetch });

    await expect(client.getHealth()).rejects.toBeInstanceOf(ApiError);
    await expect(client.getHealth()).rejects.toMatchObject({ code: "network_error", status: 0 });
  });

  it("aborts a request that exceeds the timeout", async () => {
    const hangingFetch = ((_input: RequestInfo | URL, init?: RequestInit) =>
      new Promise<Response>((_resolve, reject) => {
        init?.signal?.addEventListener("abort", () =>
          reject(new DOMException("The operation was aborted.", "AbortError")),
        );
      })) as typeof fetch;
    const client = new StudioApiClient({ fetchImpl: hangingFetch, timeoutMs: 10 });

    await expect(client.getHealth()).rejects.toMatchObject({ code: "timeout", status: 0 });
  });
});

describe("Project Manager methods", () => {
  const projectSummary = {
    id: "p-1",
    name: "Lagu A",
    description: null,
    status: "draft",
    schemaVersion: 1,
    currentConfigVersion: 2,
    counts: { audioAssetCount: 1, visualAssetCount: 2, invalidAssetCount: 1 },
    createdAt: "2026-12-16T10:00:00Z",
    updatedAt: "2026-12-16T10:05:00Z",
  };
  const config = {
    schemaVersion: 1,
    name: "Lagu A",
    folders: { visual: "D:/visual", audio: "D:/audio", output: "" },
    render: {
      resolution: "1080p",
      fps: 30,
      videoCodec: "h264",
      audioCodec: "aac",
      encoder: "auto",
      rateControl: "vbr",
      bitrateKbps: 10000,
      audioBitrateKbps: 192,
    },
    playlist: {
      mode: "L1",
      shuffle: false,
      pinTopThree: false,
      allowDuplicates: true,
      targetDurationSeconds: null,
      randomSeed: null,
    },
  };
  const projectDetail = { ...projectSummary, config, configUpdatedAt: "2026-12-16T10:05:00Z" };

  it("lists projects with search and status query parameters", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValue(jsonResponse({ items: [projectSummary], total: 1 }));
    const client = new StudioApiClient({ fetchImpl: fetchMock as unknown as typeof fetch });

    const result = await client.listProjects({ q: "lagu satu", status: "active" });

    expect(result.total).toBe(1);
    expect(result.items[0]?.counts.invalidAssetCount).toBe(1);
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("/api/v1/projects?q=lagu+satu&status=active");
    expect(init.method).toBe("GET");
  });

  it("creates a project and validates the returned configuration", async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse(projectDetail, 201));
    const client = new StudioApiClient({ fetchImpl: fetchMock as unknown as typeof fetch });

    const created = await client.createProject({ name: "Lagu A" });

    expect(created.currentConfigVersion).toBe(2);
    expect(created.config.playlist.allowDuplicates).toBe(true);
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("/api/v1/projects");
    expect(init.method).toBe("POST");
    expect((init.headers as Record<string, string>)["Content-Type"]).toBe("application/json");
    expect(JSON.parse(String(init.body))).toEqual({ name: "Lagu A" });
  });

  it("saves a configuration with PUT", async () => {
    const saved = { ...projectDetail, currentConfigVersion: 3 };
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse(saved));
    const client = new StudioApiClient({ fetchImpl: fetchMock as unknown as typeof fetch });

    const result = await client.saveProjectConfig("p-1", config as never);

    expect(result.currentConfigVersion).toBe(3);
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("/api/v1/projects/p-1/config");
    expect(init.method).toBe("PUT");
  });

  it("rejects a project payload whose configuration is invalid", async () => {
    const broken = { ...projectDetail, config: { ...config, schemaVersion: 99 } };
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse(broken));
    const client = new StudioApiClient({ fetchImpl: fetchMock as unknown as typeof fetch });

    await expect(client.getProject("p-1")).rejects.toMatchObject({
      code: "invalid_response",
      status: 0,
    });
  });

  it("turns FastAPI validation lists into a readable message", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      jsonResponse(
        {
          detail: [
            {
              type: "literal_error",
              loc: ["body", "config", "render", "fps"],
              msg: "Input should be 24, 25, 30, 50 or 60",
            },
          ],
        },
        422,
      ),
    );
    const client = new StudioApiClient({ fetchImpl: fetchMock as unknown as typeof fetch });

    await expect(client.saveProjectConfig("p-1", config as never)).rejects.toMatchObject({
      status: 422,
      code: "http_error",
      message: "config.render.fps: Input should be 24, 25, 30, 50 or 60",
    });
  });

  it("handles a 204 response without a JSON body", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(null, { status: 204 }));
    const client = new StudioApiClient({ fetchImpl: fetchMock as unknown as typeof fetch });

    await expect(client.deleteProject("p-1")).resolves.toBeUndefined();
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("/api/v1/projects/p-1");
    expect(init.method).toBe("DELETE");
  });

  it("builds thumbnail URLs with the asset version", () => {
    const client = new StudioApiClient({ baseUrl: "http://127.0.0.1:8000/api/v1/" });
    expect(client.assetThumbnailUrl("p 1", "a/2", "2026-12-16T10:00:00Z")).toBe(
      "http://127.0.0.1:8000/api/v1/projects/p%201/assets/a%2F2/thumbnail?v=2026-12-16T10%3A00%3A00Z",
    );
  });

  it("scans assets and parses the returned asset list", async () => {
    const asset = {
      id: "a-1",
      projectId: "p-1",
      kind: "visual",
      filename: "clip.mp4",
      relativePath: "visual/clip.mp4",
      sizeBytes: 1024,
      durationSeconds: 2,
      sha256: "abc",
      metadata: { width: 640, height: 360, thumbnail_file: "x.jpg" },
      isValid: true,
      validationError: null,
      hasThumbnail: true,
      createdAt: "2026-12-16T10:00:00Z",
      updatedAt: "2026-12-16T10:00:00Z",
    };
    const fetchMock = vi.fn().mockResolvedValue(
      jsonResponse({
        folder: "D:/visual",
        kind: "visual",
        scanned: 1,
        added: 1,
        updated: 0,
        removed: 0,
        invalid: 0,
        skippedFiles: 0,
        assets: [asset],
      }),
    );
    const client = new StudioApiClient({ fetchImpl: fetchMock as unknown as typeof fetch });

    const result = await client.scanProjectAssets("p-1", { folder: "D:/visual", kind: "visual" });

    expect(result.assets[0]?.hasThumbnail).toBe(true);
    expect(result.assets[0]?.metadata.width).toBe(640);
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("/api/v1/projects/p-1/scan");
    expect(init.method).toBe("POST");
  });

  it("accepts a valid export document and rejects an unknown format", async () => {
    const document = {
      format: "satset-studio.project",
      formatVersion: 1,
      exportedAt: "2026-12-16T10:00:00Z",
      generator: "ULTIMATE AUTO VIDEO STUDIO 0.1.0",
      project: { name: "Lagu A", description: null, status: "draft", config },
    };
    const okFetch = vi.fn().mockResolvedValue(jsonResponse(document));
    const okClient = new StudioApiClient({ fetchImpl: okFetch as unknown as typeof fetch });
    expect((await okClient.exportProject("p-1")).project.config.name).toBe("Lagu A");

    const badFetch = vi.fn().mockResolvedValue(jsonResponse({ ...document, format: "lain" }));
    const badClient = new StudioApiClient({ fetchImpl: badFetch as unknown as typeof fetch });
    await expect(badClient.exportProject("p-1")).rejects.toMatchObject({
      code: "invalid_response",
    });
  });

  it("parses presets and config history", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        jsonResponse({
          items: [
            {
              id: "preset-1",
              name: "Gaya Saya",
              kind: "project_config",
              schemaVersion: 1,
              isBuiltin: false,
              config: { render: config.render, playlist: config.playlist },
              createdAt: "2026-12-16T10:00:00Z",
              updatedAt: "2026-12-16T10:00:00Z",
            },
          ],
          total: 1,
        }),
      )
      .mockResolvedValueOnce(
        jsonResponse({
          items: [
            {
              version: 2,
              schemaVersion: 1,
              name: "Lagu A",
              mode: "L1",
              resolution: "1080p",
              fps: 30,
              videoCodec: "h264",
              createdAt: "2026-12-16T10:05:00Z",
              isCurrent: true,
            },
          ],
          total: 1,
        }),
      );
    const client = new StudioApiClient({ fetchImpl: fetchMock as unknown as typeof fetch });

    const presets = await client.listPresets();
    expect(presets.items[0]?.config.render.fps).toBe(30);
    const history = await client.listConfigVersions("p-1");
    expect(history.items[0]?.isCurrent).toBe(true);
    expect(fetchMock.mock.calls[1]?.[0]).toBe("/api/v1/projects/p-1/configs");
  });
});

describe("StudioApiClient auth", () => {
  it("sends the bearer token and parses login and license responses", async () => {
    const license = {
      plan: "pro",
      planLabel: "Pro",
      status: "trialing",
      valid: true,
      isLocal: false,
      licenseId: "lic-1",
      trialEndsAt: "2027-01-01T00:00:00Z",
      expiresAt: null,
      offlineGraceHours: 72,
      maxDevices: 3,
      maxProjects: 50,
      maxRendersPerMonth: 500,
      features: { hybridWorker: true },
      usage: { projects: 1, devices: 0, rendersThisMonth: 0 },
    };
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        jsonResponse({
          token: "tok-123",
          tokenType: "bearer",
          expiresInSeconds: 3600,
          user: {
            id: "u-1",
            email: "a@studio.test",
            displayName: "A",
            isActive: true,
            isSuperadmin: false,
            createdAt: "2026-12-18T00:00:00Z",
          },
          organization: {
            id: "o-1",
            name: "Studio A",
            slug: "studio-a",
            plan: "pro",
            role: "owner",
          },
          organizations: [
            { id: "o-1", name: "Studio A", slug: "studio-a", plan: "pro", role: "owner" },
          ],
          license,
        }),
      )
      .mockResolvedValueOnce(jsonResponse(license));
    const client = new StudioApiClient({ fetchImpl: fetchMock as unknown as typeof fetch });

    const login = await client.login({ email: "a@studio.test", password: "rahasia123" });
    expect(login.token).toBe("tok-123");
    expect(login.license.maxDevices).toBe(3);

    client.setAccessToken(login.token);
    const activated = await client.activateLicense("SATSET-AAAA-BBBB-CCCC-DDDD");
    expect(activated.plan).toBe("pro");
    const [url, init] = fetchMock.mock.calls[1] as [string, RequestInit];
    expect(url).toBe("/api/v1/licenses/activate");
    const headers = init.headers as Record<string, string>;
    expect(headers.Authorization).toBe("Bearer tok-123");

    client.setAccessToken(null);
  });

  it("calls the logout endpoint with the bearer token and accepts 204", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValue(new Response(null, { status: 204 }));
    const client = new StudioApiClient({ fetchImpl: fetchMock as unknown as typeof fetch });
    client.setAccessToken("tok-logout");

    await expect(client.logout()).resolves.toBeUndefined();

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("/api/v1/auth/logout");
    expect(init.method).toBe("POST");
    const headers = init.headers as Record<string, string>;
    expect(headers.Authorization).toBe("Bearer tok-logout");
    client.setAccessToken(null);
  });
});
