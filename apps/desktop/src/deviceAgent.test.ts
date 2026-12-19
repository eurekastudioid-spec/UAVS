import { describe, expect, it } from "vitest";
import { arePathsEqual, rewriteServerPath } from "./deviceAgent";

describe("path helpers", () => {
  it("compares paths without slash sensitivity", () => {
    expect(arePathsEqual("C:/out.mp4", "C:\\out.mp4")).toBe(true);
    expect(arePathsEqual("a/b", "a\\b")).toBe(true);
    expect(arePathsEqual("a/b", "a/c")).toBe(false);
  });

  it("rewrites server paths with mixed slashes", () => {
    const value = "input=C:/assets/foo.png";
    expect(rewriteServerPath(value, "C:\\assets\\foo.png", "C:\\temp\\123")).toBe(
      "input=C:\\temp\\123",
    );
  });

  it("returns the value when the server path is empty", () => {
    expect(rewriteServerPath("input=x", "", "C:\\temp\\123")).toBe("input=x");
  });

  it("does not replace when there is no match", () => {
    expect(rewriteServerPath("input=x", "C:/missing.png", "C:\\temp\\123")).toBe(
      "input=x",
    );
  });
});