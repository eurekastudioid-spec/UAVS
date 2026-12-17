/**
 * Versioned project configuration schema.
 *
 * schemaVersion must be bumped when a change is not backward compatible.
 * Migration functions for older versions belong in this package.
 */
import { z } from "zod";

export const CURRENT_PROJECT_SCHEMA_VERSION = 1;

export const LOGIC_MODES = ["L1", "L2", "L3", "L4"] as const;
export const RESOLUTIONS = ["720p", "1080p", "1440p", "2160p"] as const;
export const FRAME_RATES = [24, 25, 30, 50, 60] as const;
export const VIDEO_CODECS = ["h264", "h265"] as const;
export const ENCODERS = ["auto", "cpu", "nvenc", "qsv", "amf"] as const;
export const RATE_CONTROLS = ["vbr", "cbr"] as const;

export const LogicModeSchema = z.enum(LOGIC_MODES);
export const ResolutionSchema = z.enum(RESOLUTIONS);
export const FrameRateSchema = z.union([
  z.literal(24),
  z.literal(25),
  z.literal(30),
  z.literal(50),
  z.literal(60),
]);

export const ProjectFoldersSchema = z
  .object({
    visual: z.string().default(""),
    audio: z.string().default(""),
    output: z.string().default(""),
  })
  .strict();

export const ProjectRenderSchema = z
  .object({
    resolution: ResolutionSchema.default("1080p"),
    fps: FrameRateSchema.default(30),
    videoCodec: z.enum(VIDEO_CODECS).default("h264"),
    audioCodec: z.literal("aac").default("aac"),
    encoder: z.enum(ENCODERS).default("auto"),
    rateControl: z.enum(RATE_CONTROLS).default("vbr"),
    bitrateKbps: z.number().int().min(500).max(200_000).default(10_000),
    audioBitrateKbps: z.number().int().min(64).max(512).default(192),
  })
  .strict();

export const ProjectPlaylistSchema = z
  .object({
    mode: LogicModeSchema.default("L1"),
    shuffle: z.boolean().default(false),
    pinTopThree: z.boolean().default(false),
    allowDuplicates: z.boolean().default(false),
    targetDurationSeconds: z.number().int().positive().nullable().default(null),
    randomSeed: z.number().int().nullable().default(null),
  })
  .strict();

export const ProjectConfigSchema = z
  .object({
    schemaVersion: z.literal(CURRENT_PROJECT_SCHEMA_VERSION),
    name: z.string().trim().min(1).max(200),
    folders: ProjectFoldersSchema.default({ visual: "", audio: "", output: "" }),
    render: ProjectRenderSchema.default({
      resolution: "1080p",
      fps: 30,
      videoCodec: "h264",
      audioCodec: "aac",
      encoder: "auto",
      rateControl: "vbr",
      bitrateKbps: 10_000,
      audioBitrateKbps: 192,
    }),
    playlist: ProjectPlaylistSchema.default({
      mode: "L1",
      shuffle: false,
      pinTopThree: false,
      allowDuplicates: false,
      targetDurationSeconds: null,
      randomSeed: null,
    }),
  })
  .strict();

export type LogicMode = z.infer<typeof LogicModeSchema>;
export type Resolution = z.infer<typeof ResolutionSchema>;
export type FrameRate = z.infer<typeof FrameRateSchema>;
export type ProjectFolders = z.infer<typeof ProjectFoldersSchema>;
export type ProjectRender = z.infer<typeof ProjectRenderSchema>;
export type ProjectPlaylist = z.infer<typeof ProjectPlaylistSchema>;
export type ProjectConfig = z.infer<typeof ProjectConfigSchema>;
export type ProjectConfigInput = z.input<typeof ProjectConfigSchema>;

/** Build a valid, empty configuration with schemaVersion set. */
export function createDefaultProjectConfig(name: string): ProjectConfig {
  return ProjectConfigSchema.parse({
    schemaVersion: CURRENT_PROJECT_SCHEMA_VERSION,
    name,
  });
}

/** Parse untrusted input (for example an imported JSON file). */
export function parseProjectConfig(input: unknown) {
  return ProjectConfigSchema.safeParse(input);
}

/** Remember which schema versions this build can read. */
export function isSupportedProjectSchemaVersion(version: number): boolean {
  return version === CURRENT_PROJECT_SCHEMA_VERSION;
}
