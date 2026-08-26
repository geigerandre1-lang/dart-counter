export const GITHUB_OWNER = "geigerandre1-lang";
export const GITHUB_REPO = "dart-counter";
export const GITHUB_RELEASES_API = `https://api.github.com/repos/${GITHUB_OWNER}/${GITHUB_REPO}/releases`;

export type UpdatePlatform = "win-x64" | "linux-arm64" | "linux-armv7l";

export type UpdatePhase =
  | "idle"
  | "checking"
  | "available"
  | "none"
  | "downloading"
  | "ready"
  | "applying"
  | "error";

export interface GithubReleaseAsset {
  id?: number;
  name: string;
  size?: number;
  url?: string;
  browser_download_url?: string;
}

export interface GithubRelease {
  tag_name?: string;
  name?: string;
  draft?: boolean;
  prerelease?: boolean;
  published_at?: string | null;
  assets?: GithubReleaseAsset[];
}

export interface UpdateReleaseInfo {
  version: string;
  tag: string;
  name: string;
  publishedAt: string | null;
  assetName: string;
  assetId: number | null;
  assetApiUrl: string | null;
  downloadUrl: string | null;
  size: number;
  newer: boolean;
}

export interface UpdateStatus {
  phase: UpdatePhase;
  current: string;
  platform: UpdatePlatform | null;
  latest: UpdateReleaseInfo | null;
  releases: UpdateReleaseInfo[];
  selected?: string | null;
  downloadedVersion?: string | null;
  received?: number;
  total?: number;
  error?: string | null;
  needToken?: boolean;
  tokenSet?: boolean;
  packaged?: boolean;
}

export function normalizeVersion(input: string): string {
  return input.trim().replace(/^v/i, "");
}

/** `latest` and empty tags are not comparable versions. */
export function parseReleaseVersion(tag: string | undefined | null): string | null {
  const raw = String(tag ?? "").trim();
  if (!raw || raw.toLowerCase() === "latest") return null;
  const version = normalizeVersion(raw);
  if (!/^\d+(\.\d+)*$/.test(version.split("-")[0] ?? "")) return null;
  return version;
}

export function versionParts(version: string): number[] {
  const core = normalizeVersion(version).split("-")[0] ?? "0";
  const parts = core.split(".").map((part) => {
    const n = Number.parseInt(part, 10);
    return Number.isFinite(n) ? n : 0;
  });
  while (parts.length < 3) parts.push(0);
  return parts.slice(0, 3);
}

/** Negative if a < b, 0 if equal, positive if a > b. */
export function compareVersions(a: string, b: string): number {
  const left = versionParts(a);
  const right = versionParts(b);
  for (let i = 0; i < 3; i += 1) {
    const diff = (left[i] ?? 0) - (right[i] ?? 0);
    if (diff) return diff;
  }
  return 0;
}

export function isNewerVersion(candidate: string, current: string): boolean {
  return compareVersions(candidate, current) > 0;
}

export function detectUpdatePlatform(opts: { platform: string; arch: string }): UpdatePlatform | null {
  if (opts.platform === "win32") {
    if (opts.arch === "x64" || opts.arch === "ia32") return "win-x64";
    return null;
  }
  if (opts.platform === "linux") {
    if (opts.arch === "arm64") return "linux-arm64";
    if (opts.arch === "arm") return "linux-armv7l";
  }
  return null;
}

export function platformAssetSuffix(platform: UpdatePlatform): { osArch: string; ext: string } {
  if (platform === "win-x64") return { osArch: "win-x64", ext: "exe" };
  if (platform === "linux-arm64") return { osArch: "linux-arm64", ext: "zip" };
  return { osArch: "linux-armv7l", ext: "zip" };
}

export function pickReleaseAsset(
  assets: GithubReleaseAsset[] | undefined,
  platform: UpdatePlatform,
): GithubReleaseAsset | null {
  if (!assets?.length) return null;
  const { osArch, ext } = platformAssetSuffix(platform);
  const needle = `-${osArch}.${ext}`.toLowerCase();
  const matches = assets.filter((asset) => asset.name.toLowerCase().endsWith(needle));
  return matches[0] ?? null;
}

export function toUpdateRelease(
  release: GithubRelease,
  platform: UpdatePlatform,
  currentVersion: string,
): UpdateReleaseInfo | null {
  if (release.draft || release.prerelease) return null;
  const version = parseReleaseVersion(release.tag_name);
  if (!version) return null;
  const asset = pickReleaseAsset(release.assets, platform);
  if (!asset) return null;
  return {
    version,
    tag: String(release.tag_name ?? `v${version}`),
    name: String(release.name || version),
    publishedAt: release.published_at ?? null,
    assetName: asset.name,
    assetId: typeof asset.id === "number" ? asset.id : null,
    assetApiUrl: asset.url ?? null,
    downloadUrl: asset.browser_download_url ?? null,
    size: typeof asset.size === "number" ? asset.size : 0,
    newer: isNewerVersion(version, currentVersion),
  };
}

export function collectUpdateReleases(
  releases: GithubRelease[],
  platform: UpdatePlatform,
  currentVersion: string,
  limit = 12,
): UpdateReleaseInfo[] {
  const mapped = releases
    .map((release) => toUpdateRelease(release, platform, currentVersion))
    .filter((item): item is UpdateReleaseInfo => Boolean(item));
  mapped.sort((a, b) => compareVersions(b.version, a.version));
  const seen = new Set<string>();
  const unique: UpdateReleaseInfo[] = [];
  for (const item of mapped) {
    if (seen.has(item.version)) continue;
    seen.add(item.version);
    unique.push(item);
    if (unique.length >= limit) break;
  }
  return unique;
}

/** Staging name next to the launched Windows portable exe (replaced in place on apply). */
export const WIN_UPDATE_STAGING_NAME = "steeldart-counter.update.exe";

export function resolvePortableWinExe(
  env: Record<string, string | undefined>,
  exists: (file: string) => boolean,
  joinPath: (dir: string, name: string) => string,
): string | null {
  const file = String(env.PORTABLE_EXECUTABLE_FILE ?? "").trim();
  if (file && exists(file)) return file;
  const dir = String(env.PORTABLE_EXECUTABLE_DIR ?? "").trim();
  const base = String(env.PORTABLE_EXECUTABLE_APP_FILENAME ?? "").trim();
  if (dir && base) {
    const candidate = joinPath(dir, `${base}.exe`);
    if (exists(candidate)) return candidate;
  }
  return null;
}

function batEscape(value: string): string {
  return value.replaceAll("%", "%%");
}

/** cmd helper: wait for Electron PID, overwrite the launched portable exe, start that same path. */
export function windowsApplyBatch(opts: { pid: number; newExe: string; targetExe: string }): string {
  const newExe = batEscape(opts.newExe);
  const targetExe = batEscape(opts.targetExe);
  const same =
    opts.newExe.replaceAll("\\", "/").toLowerCase() === opts.targetExe.replaceAll("\\", "/").toLowerCase();
  const launchOnly = `start "" "%NEWEXE%"
goto done`;
  const replaceThenLaunch = `:replace
copy /Y "%NEWEXE%" "%TARGET%" >nul 2>&1
if errorlevel 1 (
  set /a TRIES+=1
  if !TRIES! GEQ 30 (
    start "" "%NEWEXE%"
    goto done
  )
  timeout /t 1 /nobreak >nul
  goto replace
)
start "" "%TARGET%"
del "%NEWEXE%" >nul 2>&1`;
  return `@echo off
setlocal EnableExtensions EnableDelayedExpansion
set "WAITPID=${opts.pid}"
set "NEWEXE=${newExe}"
set "TARGET=${targetExe}"
set "TRIES=0"
:waitpid
tasklist /FI "PID eq %WAITPID%" | findstr /I /C:"INFO:" >nul
if errorlevel 1 (
  timeout /t 1 /nobreak >nul
  goto waitpid
)
timeout /t 2 /nobreak >nul
${same ? launchOnly : replaceThenLaunch}
:done
del "%~f0" >nul 2>&1
`;
}

export function githubErrorMessage(status: number, hasToken: boolean): string {
  if (status === 404 || status === 401) {
    if (!hasToken) {
      return "Das GitHub-Repo ist privat. Bitte unter Admin ein Token speichern (classic PAT mit Recht „repo“).";
    }
    return "GitHub-Token ungültig oder ohne Leserecht für das private Repo (classic PAT, Recht „repo“).";
  }
  if (status === 403) {
    return hasToken
      ? "GitHub hat die Anfrage abgelehnt (403). Token und Rechte prüfen."
      : "GitHub-Anfragelimit erreicht. Token hinterlegen oder später erneut prüfen.";
  }
  return `GitHub antwortet nicht (HTTP ${status}).`;
}
