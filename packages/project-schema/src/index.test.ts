import { describe, expect, it } from "vitest";

import {
  CURRENT_PROJECT_SCHEMA_VERSION,
  createDefaultProjectConfig,
  isSupportedProjectSchemaVersion,
  parseProjectConfig,
} from "./index";

describe("project schema", () => {
  it("creates a valid default config with a schema version", () => {
    const config = createDefaultProjectConfig("  Lagu Kenangan  ");
    expect(config.name).toBe("Lagu Kenangan");
    expect(config.schemaVersion).toBe(CURRENT_PROJECT_SCHEMA_VERSION);
    expect(config.playlist.mode).toBe("L1");
    expect(config.render.resolution).toBe("1080p");
    expect(config.render.videoCodec).toBe("h264");
    expect(config.folders).toEqual({ visual: "", audio: "", output: "" });
  });

  it("fills nested defaults from a minimal input", () => {
    const result = parseProjectConfig({
      schemaVersion: CURRENT_PROJECT_SCHEMA_VERSION,
      name: "Minimal",
      render: { resolution: "2160p", fps: 60 },
    });
    expect(result.success).toBe(true);
    if (result.success) {
      expect(result.data.render.fps).toBe(60);
      expect(result.data.render.bitrateKbps).toBe(10_000);
    }
  });

  it("rejects an unknown schema version", () => {
    const result = parseProjectConfig({ schemaVersion: 99, name: "Future" });
    expect(result.success).toBe(false);
    expect(isSupportedProjectSchemaVersion(99)).toBe(false);
  });

  it("rejects an unsupported frame rate", () => {
    const result = parseProjectConfig({
      schemaVersion: CURRENT_PROJECT_SCHEMA_VERSION,
      name: "Bad FPS",
      render: { fps: 120 },
    });
    expect(result.success).toBe(false);
  });

  it("rejects unknown fields so typos do not get saved silently", () => {
    const result = parseProjectConfig({
      schemaVersion: CURRENT_PROJECT_SCHEMA_VERSION,
      name: "Typo",
      unknownField: true,
    });
    expect(result.success).toBe(false);
  });

  it("rejects an empty name", () => {
    const result = parseProjectConfig({ schemaVersion: CURRENT_PROJECT_SCHEMA_VERSION, name: "   " });
    expect(result.success).toBe(false);
  });
});
