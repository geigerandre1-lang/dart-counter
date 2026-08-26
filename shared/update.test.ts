import { describe, expect, it } from "vitest";
import path from "node:path";
import {
  collectUpdateReleases,
  compareVersions,
  detectUpdatePlatform,
  githubErrorMessage,
  isNewerVersion,
  parseReleaseVersion,
  pickReleaseAsset,
  platformAssetSuffix,
  resolvePortableWinExe,
  toUpdateRelease,
  windowsApplyBatch,
  WIN_UPDATE_STAGING_NAME,
  type GithubRelease,
} from "./update.js";

const assets = [
  { id: 1, name: "steeldart-counter-1.1.3-win-x64.exe", browser_download_url: "https://ex/win.exe", url: "https://api/1", size: 10 },
  { id: 2, name: "steeldart-counter-1.1.3-linux-arm64.zip", browser_download_url: "https://ex/arm64.zip", url: "https://api/2", size: 20 },
  { id: 3, name: "steeldart-counter-1.1.3-linux-arm64.tar.gz", browser_download_url: "https://ex/arm64.tgz", url: "https://api/3", size: 21 },
  { id: 4, name: "steeldart-counter-1.1.3-linux-armv7l.zip", browser_download_url: "https://ex/v7.zip", url: "https://api/4", size: 22 },
];

describe("update helpers", () => {
  it("parses version tags and skips rolling latest", () => {
    expect(parseReleaseVersion("v1.1.3")).toBe("1.1.3");
    expect(parseReleaseVersion("1.1.2")).toBe("1.1.2");
    expect(parseReleaseVersion("latest")).toBeNull();
    expect(parseReleaseVersion("")).toBeNull();
  });

  it("compares dotted versions numerically", () => {
    expect(compareVersions("1.1.3", "1.1.2")).toBeGreaterThan(0);
    expect(compareVersions("1.1.10", "1.1.2")).toBeGreaterThan(0);
    expect(compareVersions("1.1.2", "1.1.2")).toBe(0);
    expect(isNewerVersion("1.2.0", "1.1.10")).toBe(true);
    expect(isNewerVersion("1.1.2", "1.1.3")).toBe(false);
  });

  it("detects portable platforms", () => {
    expect(detectUpdatePlatform({ platform: "win32", arch: "x64" })).toBe("win-x64");
    expect(detectUpdatePlatform({ platform: "linux", arch: "arm64" })).toBe("linux-arm64");
    expect(detectUpdatePlatform({ platform: "linux", arch: "arm" })).toBe("linux-armv7l");
    expect(detectUpdatePlatform({ platform: "darwin", arch: "arm64" })).toBeNull();
  });

  it("picks zip over tar.gz and the matching arch", () => {
    expect(pickReleaseAsset(assets, "linux-arm64")?.name).toBe("steeldart-counter-1.1.3-linux-arm64.zip");
    expect(pickReleaseAsset(assets, "linux-armv7l")?.name).toBe("steeldart-counter-1.1.3-linux-armv7l.zip");
    expect(pickReleaseAsset(assets, "win-x64")?.name).toBe("steeldart-counter-1.1.3-win-x64.exe");
    expect(platformAssetSuffix("win-x64")).toEqual({ osArch: "win-x64", ext: "exe" });
  });

  it("filters GitHub releases to versioned assets for this platform", () => {
    const releases: GithubRelease[] = [
      { tag_name: "latest", name: "v1.1.3 (aktuell)", assets },
      { tag_name: "v1.1.3", name: "Steeldart 1.1.3", assets },
      { tag_name: "v1.1.2", name: "Steeldart 1.1.2", assets: [{ name: "steeldart-counter-1.1.2-linux-arm64.zip" }] },
      { tag_name: "v1.0.0", draft: true, assets },
      { tag_name: "v0.9.0", prerelease: true, assets },
    ];
    const list = collectUpdateReleases(releases, "linux-arm64", "1.1.2");
    expect(list.map((r) => r.version)).toEqual(["1.1.3", "1.1.2"]);
    expect(list[0]?.newer).toBe(true);
    expect(list[1]?.newer).toBe(false);
    expect(toUpdateRelease(releases[0]!, "linux-arm64", "1.1.2")).toBeNull();
  });

  it("explains private-repo 404 without a token", () => {
    expect(githubErrorMessage(404, false)).toMatch(/privat/i);
    expect(githubErrorMessage(404, true)).toMatch(/Token/i);
  });

  it("resolves the launched Windows portable exe from electron-builder env", () => {
    const current = "D:\\Games\\steeldart-counter-1.1.5-win-x64.exe";
    expect(
      resolvePortableWinExe({ PORTABLE_EXECUTABLE_FILE: current }, (file) => file === current, path.join),
    ).toBe(current);
    expect(resolvePortableWinExe({}, () => true, path.join)).toBeNull();
    expect(WIN_UPDATE_STAGING_NAME).toBe("steeldart-counter.update.exe");
  });

  it("writes a Windows apply script that replaces the launched exe then starts it", () => {
    const script = windowsApplyBatch({
      pid: 4242,
      newExe: "D:\\Games\\steeldart-counter.update.exe",
      targetExe: "D:\\Games\\steeldart-counter-1.1.5-win-x64.exe",
    });
    expect(script).toContain("WAITPID=4242");
    expect(script).toMatch(/copy \/Y "%NEWEXE%" "%TARGET%"/);
    expect(script).toContain('start "" "%TARGET%"');
    expect(script).toContain("TRIES=0");
  });
});
