import { describe, expect, it } from "vitest";

import { APP_NAME, STUDIO_MODULE_IDS } from "./index";

describe("shared studio contracts", () => {
  it("exposes the product name", () => {
    expect(APP_NAME).toBe("ULTIMATE AUTO VIDEO STUDIO");
  });

  it("lists the 12 sidebar modules without duplicates", () => {
    expect(STUDIO_MODULE_IDS).toHaveLength(12);
    expect(new Set(STUDIO_MODULE_IDS).size).toBe(12);
    expect(STUDIO_MODULE_IDS[0]).toBe("dashboard");
    expect(STUDIO_MODULE_IDS.at(-1)).toBe("settings");
  });
});
