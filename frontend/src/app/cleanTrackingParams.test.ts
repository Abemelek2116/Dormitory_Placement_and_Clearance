import { describe, expect, it } from "vitest";
import { pathWithoutChatgptUtm } from "./cleanTrackingParams";

describe("pathWithoutChatgptUtm", () => {
  it("removes only utm_source=chatgpt.com from the local app URL", () => {
    expect(pathWithoutChatgptUtm("http://localhost:5173/?utm_source=chatgpt.com")).toBe("/");
  });

  it("keeps legitimate query parameters and the hash", () => {
    expect(
      pathWithoutChatgptUtm("http://localhost:5173/reports?year=2026&utm_source=chatgpt.com&page=2#summary"),
    ).toBe("/reports?year=2026&page=2#summary");
  });

  it("leaves other utm_source values in place", () => {
    expect(pathWithoutChatgptUtm("http://localhost:5173/?utm_source=newsletter")).toBeNull();
    expect(
      pathWithoutChatgptUtm("http://localhost:5173/?utm_source=chatgpt.com&utm_source=newsletter"),
    ).toBe("/?utm_source=newsletter");
  });

  it("does not rewrite a URL that has no tracking parameter", () => {
    expect(pathWithoutChatgptUtm("http://localhost:5173/")).toBeNull();
    expect(pathWithoutChatgptUtm("http://localhost:5173/workspace?tab=roster#top")).toBeNull();
  });
});
