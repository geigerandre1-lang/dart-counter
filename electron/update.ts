import { spawn } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { pipeline } from "node:stream/promises";
import { Readable } from "node:stream";
import { app, type BrowserWindow } from "electron";
import {
  collectUpdateReleases,
  detectUpdatePlatform,
  GITHUB_OWNER,
  GITHUB_RELEASES_API,
  GITHUB_REPO,
  githubErrorMessage,
  resolvePortableWinExe,
  type GithubRelease,
  type UpdateReleaseInfo,
  type UpdateStatus,
  WIN_UPDATE_STAGING_NAME,
  windowsApplyBatch,
} from "../shared/update.js";
import { APP_VERSION } from "../shared/version.js";
import { configuredGithubToken } from "./prefs.js";

type PendingUpdate =
  | { kind: "win-exe"; version: string; file: string; target: string | null }
  | { kind: "linux-dir"; version: string; stagingDir: string };

let sender: Electron.WebContents | null = null;
let lastStatus: UpdateStatus = emptyStatus();
let pending: PendingUpdate | null = null;
let downloadAbort: AbortController | null = null;
const tmpDirs: string[] = [];

function emptyStatus(): UpdateStatus {
  return {
    phase: "idle",
    current: APP_VERSION,
    platform: detectUpdatePlatform({ platform: process.platform, arch: process.arch }),
    latest: null,
    releases: [],
    selected: null,
    downloadedVersion: null,
    received: 0,
    total: 0,
    error: null,
    needToken: false,
    tokenSet: false,
    packaged: false,
  };
}

function emit(patch: Partial<UpdateStatus> = {}): UpdateStatus {
  lastStatus = {
    ...lastStatus,
    tokenSet: Boolean(configuredGithubToken()),
    packaged: app.isPackaged,
    current: APP_VERSION,
    platform: lastStatus.platform ?? detectUpdatePlatform({ platform: process.platform, arch: process.arch }),
    ...patch,
  };
  const contents = sender;
  if (contents && !contents.isDestroyed()) {
    try {
      contents.send("desktop:updateStatus", lastStatus);
    } catch {
      sender = null;
    }
  }
  return lastStatus;
}

export function attachUpdateWindow(win: BrowserWindow): void {
  if (win.isDestroyed()) return;
  const contents = win.webContents;
  sender = contents;
  const clear = (): void => {
    if (sender === contents) sender = null;
  };
  try {
    contents.once("destroyed", clear);
    win.once("closed", clear);
  } catch {
    sender = null;
  }
}

export function currentUpdateStatus(): UpdateStatus {
  lastStatus = {
    ...lastStatus,
    tokenSet: Boolean(configuredGithubToken()),
    packaged: app.isPackaged,
    current: APP_VERSION,
  };
  return { ...lastStatus };
}

function authHeaders(accept = "application/vnd.github+json"): Record<string, string> {
  const token = configuredGithubToken();
  const headers: Record<string, string> = {
    Accept: accept,
    "User-Agent": `steeldart-counter/${APP_VERSION}`,
    "X-GitHub-Api-Version": "2022-11-28",
  };
  if (token) headers.Authorization = `Bearer ${token}`;
  return headers;
}

function releaseByVersion(version: string): UpdateReleaseInfo | null {
  return lastStatus.releases.find((item) => item.version === version) ?? null;
}

export async function checkForUpdates(): Promise<UpdateStatus> {
  const platform = detectUpdatePlatform({ platform: process.platform, arch: process.arch });
  emit({
    phase: "checking",
    error: null,
    needToken: false,
    platform,
    current: APP_VERSION,
  });
  if (!platform) {
    return emit({
      phase: "error",
      error: "Für diese Plattform gibt es kein portable Update (Windows x64, Pi arm64 oder Pi armv7l).",
      releases: [],
      latest: null,
    });
  }
  const token = configuredGithubToken();
  try {
    const res = await fetch(`${GITHUB_RELEASES_API}?per_page=20`, {
      headers: authHeaders(),
      signal: AbortSignal.timeout(15000),
    });
    if (!res.ok) {
      const needToken = (res.status === 404 || res.status === 401) && !token;
      return emit({
        phase: "error",
        error: githubErrorMessage(res.status, Boolean(token)),
        needToken,
        releases: [],
        latest: null,
      });
    }
    const payload = (await res.json()) as GithubRelease[];
    const releases = collectUpdateReleases(Array.isArray(payload) ? payload : [], platform, APP_VERSION);
    const latest = releases[0] ?? null;
    const newer = Boolean(latest?.newer);
    return emit({
      phase: newer ? "available" : "none",
      error: null,
      needToken: false,
      releases,
      latest,
      selected: newer ? latest?.version ?? null : lastStatus.selected,
    });
  } catch (err) {
    return emit({
      phase: "error",
      error: err instanceof Error ? err.message : "GitHub ist nicht erreichbar.",
      releases: [],
      latest: null,
    });
  }
}

export async function listUpdates(): Promise<UpdateStatus> {
  if (lastStatus.phase === "idle" || lastStatus.releases.length === 0 || lastStatus.phase === "error") {
    return checkForUpdates();
  }
  return currentUpdateStatus();
}

function portableWinDir(): string | null {
  const exe = portableWinExe();
  if (exe) return path.dirname(exe);
  const envDir = process.env.PORTABLE_EXECUTABLE_DIR;
  if (envDir && fs.existsSync(envDir)) return envDir;
  return null;
}

function portableWinExe(): string | null {
  const resolved = resolvePortableWinExe(process.env, (file) => fs.existsSync(file), path.join);
  if (resolved) return resolved;
  const dir = process.env.PORTABLE_EXECUTABLE_DIR?.trim();
  if (!dir || !fs.existsSync(dir)) return null;
  try {
    const names = fs.readdirSync(dir);
    const skip = WIN_UPDATE_STAGING_NAME.toLowerCase();
    const match = names.find(
      (name) => name.toLowerCase() !== skip && /^steeldart-counter.*\.exe$/i.test(name),
    );
    return match ? path.join(dir, match) : null;
  } catch {
    return null;
  }
}

function unblockWindowsFile(file: string): void {
  try {
    fs.unlinkSync(`${file}:Zone.Identifier`);
  } catch {
    /* no MOTW stream */
  }
}

function linuxInstallDir(): string {
  const envDir = process.env.STEELDART_INSTALL;
  if (envDir?.trim()) return path.resolve(envDir.trim());
  if (app.isPackaged) return path.dirname(process.execPath);
  return path.join(os.homedir(), "steeldart-counter");
}

function run(cmd: string, args: string[]): Promise<void> {
  return new Promise((resolve, reject) => {
    const child = spawn(cmd, args, { stdio: ["ignore", "pipe", "pipe"] });
    let err = "";
    child.stderr?.on("data", (chunk) => {
      err += String(chunk);
    });
    child.on("error", reject);
    child.on("close", (code) => {
      if (code === 0) resolve();
      else reject(new Error(err.trim() || `${cmd} beendet mit Code ${code}`));
    });
  });
}

async function extractZip(archive: string, dest: string): Promise<void> {
  fs.mkdirSync(dest, { recursive: true });
  try {
    await run("unzip", ["-q", archive, "-d", dest]);
  } catch {
    await run("python3", [
      "-c",
      `import zipfile; zipfile.ZipFile(${JSON.stringify(archive)}).extractall(${JSON.stringify(dest)})`,
    ]);
  }
}

function findLinuxBinary(root: string): string | null {
  const stack = [root];
  let best: { file: string; depth: number } | null = null;
  while (stack.length) {
    const dir = stack.pop()!;
    let names: string[] = [];
    try {
      names = fs.readdirSync(dir);
    } catch {
      continue;
    }
    for (const name of names) {
      if (name === "node_modules") continue;
      const full = path.join(dir, name);
      let st: fs.Stats;
      try {
        st = fs.statSync(full);
      } catch {
        continue;
      }
      if (st.isDirectory()) {
        stack.push(full);
      } else if (name === "steeldart-counter" && st.isFile()) {
        const depth = full.split(path.sep).length;
        if (!best || depth < best.depth) best = { file: full, depth };
      }
    }
  }
  return best?.file ?? null;
}

async function downloadToFile(
  url: string,
  dest: string,
  headers: Record<string, string>,
  signal: AbortSignal,
): Promise<void> {
  const res = await fetch(url, { headers, redirect: "follow", signal });
  if (!res.ok || !res.body) {
    throw new Error(githubErrorMessage(res.status, Boolean(configuredGithubToken())));
  }
  const total = Number(res.headers.get("content-length") || 0);
  fs.mkdirSync(path.dirname(dest), { recursive: true });
  const tmp = `${dest}.part`;
  try {
    const nodeStream = Readable.fromWeb(res.body as import("node:stream/web").ReadableStream);
    let received = 0;
    nodeStream.on("data", (chunk: Buffer | string) => {
      received += Buffer.byteLength(chunk);
      emit({ phase: "downloading", received, total });
    });
    await pipeline(nodeStream, fs.createWriteStream(tmp));
    fs.renameSync(tmp, dest);
  } catch (err) {
    try {
      fs.unlinkSync(tmp);
    } catch {
      /* ignore */
    }
    throw err;
  }
}

function assetFetch(release: UpdateReleaseInfo): { url: string; headers: Record<string, string> } {
  const token = configuredGithubToken();
  if (token && (release.assetApiUrl || release.assetId)) {
    const url =
      release.assetApiUrl ||
      `https://api.github.com/repos/${GITHUB_OWNER}/${GITHUB_REPO}/releases/assets/${release.assetId}`;
    return { url, headers: authHeaders("application/octet-stream") };
  }
  if (release.downloadUrl) {
    return { url: release.downloadUrl, headers: authHeaders() };
  }
  throw new Error("Kein Download-Link für diese Version.");
}

function clearPendingFiles(): void {
  if (pending?.kind === "linux-dir") {
    try {
      fs.rmSync(pending.stagingDir, { recursive: true, force: true });
    } catch {
      /* ignore */
    }
  }
  pending = null;
  for (const dir of tmpDirs.splice(0)) {
    try {
      fs.rmSync(dir, { recursive: true, force: true });
    } catch {
      /* ignore */
    }
  }
}

export async function downloadUpdate(version?: string): Promise<UpdateStatus> {
  const platform = lastStatus.platform ?? detectUpdatePlatform({ platform: process.platform, arch: process.arch });
  if (!platform) {
    return emit({ phase: "error", error: "Kein passendes Portable-Paket für diese Plattform." });
  }
  if (lastStatus.releases.length === 0) {
    await checkForUpdates();
  }
  const wanted = (version || lastStatus.selected || lastStatus.latest?.version || "").trim();
  const release = releaseByVersion(wanted) ?? lastStatus.latest;
  if (!release) {
    return emit({ phase: "error", error: "Keine Version zum Laden gefunden." });
  }
  downloadAbort?.abort();
  downloadAbort = new AbortController();
  clearPendingFiles();
  emit({
    phase: "downloading",
    selected: release.version,
    downloadedVersion: null,
    received: 0,
    total: release.size,
    error: null,
  });
  try {
    const { url, headers } = assetFetch(release);
    if (platform === "win-x64") {
      const current = portableWinExe();
      const dir = portableWinDir() || os.tmpdir();
      const dest = path.join(dir, WIN_UPDATE_STAGING_NAME);
      await downloadToFile(url, dest, headers, downloadAbort.signal);
      unblockWindowsFile(dest);
      pending = { kind: "win-exe", version: release.version, file: dest, target: current };
    } else {
      const work = fs.mkdtempSync(path.join(os.tmpdir(), "steeldart-update-"));
      tmpDirs.push(work);
      const zip = path.join(work, release.assetName);
      await downloadToFile(url, zip, headers, downloadAbort.signal);
      const unpacked = path.join(work, "unpacked");
      await extractZip(zip, unpacked);
      const binary = findLinuxBinary(unpacked);
      if (!binary) {
        throw new Error("In der Zip fehlt die Datei steeldart-counter.");
      }
      const appRoot = path.dirname(binary);
      const staging = path.join(work, "staging");
      fs.cpSync(appRoot, staging, { recursive: true });
      pending = { kind: "linux-dir", version: release.version, stagingDir: staging };
    }
    return emit({
      phase: "ready",
      downloadedVersion: release.version,
      selected: release.version,
      error: null,
    });
  } catch (err) {
    if ((err as Error).name === "AbortError") {
      return emit({ phase: lastStatus.latest?.newer ? "available" : "none", error: null });
    }
    return emit({
      phase: "error",
      error: err instanceof Error ? err.message : "Download fehlgeschlagen.",
      downloadedVersion: null,
    });
  }
}

function spawnDetached(command: string, args: string[]): Promise<void> {
  return new Promise((resolve, reject) => {
    const child = spawn(command, args, {
      detached: true,
      stdio: "ignore",
      windowsHide: true,
      env: process.env,
    });
    const timer = setTimeout(() => {
      child.unref();
      resolve();
    }, 1500);
    child.once("error", (err) => {
      clearTimeout(timer);
      reject(err);
    });
    child.once("spawn", () => {
      clearTimeout(timer);
      child.unref();
      resolve();
    });
  });
}

function writeWindowsApply(newExe: string, targetExe: string): string {
  const helper = path.join(os.tmpdir(), `steeldart-apply-${process.pid}.cmd`);
  fs.writeFileSync(helper, windowsApplyBatch({ pid: process.pid, newExe, targetExe }), "utf8");
  return helper;
}

function shQuote(value: string): string {
  return `'${value.replaceAll("'", `'\\''`)}'`;
}

function writeLinuxApply(installDir: string, stagingDir: string): string {
  const helper = path.join(os.tmpdir(), `steeldart-apply-${process.pid}.sh`);
  const display = process.env.DISPLAY || ":0";
  const wayland = process.env.WAYLAND_DISPLAY || "";
  const xauth = process.env.XAUTHORITY || "";
  const script = `#!/bin/sh
set -eu
PID=${process.pid}
INSTALL=${shQuote(installDir)}
STAGING=${shQuote(stagingDir)}
PREV="$INSTALL.prev"
export DISPLAY=${shQuote(display)}
${wayland ? `export WAYLAND_DISPLAY=${shQuote(wayland)}` : ""}
${xauth ? `export XAUTHORITY=${shQuote(xauth)}` : ""}
while kill -0 "$PID" 2>/dev/null; do sleep 0.4; done
sleep 0.7
rm -rf "$PREV"
if [ -e "$INSTALL" ]; then mv "$INSTALL" "$PREV"; fi
if ! mv "$STAGING" "$INSTALL"; then
  if [ -d "$PREV" ]; then mv "$PREV" "$INSTALL"; fi
  exit 1
fi
chmod +x "$INSTALL/steeldart-counter" 2>/dev/null || true
chmod +x "$INSTALL/start.sh" 2>/dev/null || true
chmod +x "$INSTALL/update.sh" 2>/dev/null || true
rm -rf "$PREV"
if [ -x "$INSTALL/start.sh" ]; then
  nohup "$INSTALL/start.sh" >/tmp/steeldart-counter.log 2>&1 &
else
  nohup "$INSTALL/steeldart-counter" >/tmp/steeldart-counter.log 2>&1 &
fi
rm -f "$0"
`;
  fs.writeFileSync(helper, script, { encoding: "utf8", mode: 0o755 });
  return helper;
}

let quitForUpdate: (() => void) | null = null;

export function setQuitForUpdate(handler: () => void): void {
  quitForUpdate = handler;
}

export async function applyUpdate(): Promise<UpdateStatus> {
  if (!pending) {
    return emit({ phase: "error", error: "Kein geladenes Update. Zuerst Aktualisieren drücken." });
  }
  if (!app.isPackaged) {
    return emit({
      phase: "ready",
      error: "Update nur in der gepackten Desktop-App (portable Exe / Pi-Zip).",
    });
  }
  emit({ phase: "applying", error: null });
  try {
    if (pending.kind === "win-exe") {
      const target = pending.target || portableWinExe() || pending.file;
      const helper = writeWindowsApply(pending.file, target);
      await spawnDetached("cmd.exe", ["/d", "/c", helper]);
    } else {
      const helper = writeLinuxApply(linuxInstallDir(), pending.stagingDir);
      await spawnDetached("sh", [helper]);
    }
    setTimeout(() => {
      try {
        app.releaseSingleInstanceLock();
      } catch {
        /* ignore */
      }
      if (quitForUpdate) quitForUpdate();
      else app.exit(0);
    }, 800);
    return currentUpdateStatus();
  } catch (err) {
    return emit({
      phase: "error",
      error: err instanceof Error ? err.message : "Update ließ sich nicht anwenden.",
    });
  }
}

export async function startBackgroundUpdateCheck(): Promise<void> {
  try {
    await checkForUpdates();
  } catch (err) {
    console.warn("Update-Prüfung:", err);
  }
}
