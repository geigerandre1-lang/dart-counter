import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { afterEach, describe, expect, it } from "vitest";
import { WebSocket } from "ws";
import { STEELDART_APP, deployModeFromEnv, startServer } from "./app.js";
import { getAdminPassword, issueAdminToken } from "./admin.js";
import { APP_VERSION, createDefaultConfig } from "../shared/index.js";
import { openStatsStore } from "./store.js";

const dirs: string[] = [];

afterEach(() => {
  while (dirs.length) {
    const dir = dirs.pop();
    if (dir) rmSync(dir, { recursive: true, force: true });
  }
});

function tmpDb(): string {
  const dir = mkdtempSync(path.join(tmpdir(), "steeldart-api-"));
  dirs.push(dir);
  return path.join(dir, "steeldart.sqlite");
}

function openWs(port: number): Promise<WebSocket> {
  return new Promise((resolve, reject) => {
    const socket = new WebSocket(`ws://127.0.0.1:${port}/ws`);
    socket.once("open", () => resolve(socket));
    socket.once("error", reject);
  });
}

function waitType(
  socket: WebSocket,
  type: string,
  match?: (msg: Record<string, unknown>) => boolean,
): Promise<Record<string, unknown>> {
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error(`timeout waiting for ${type}`)), 4000);
    const onMsg = (raw: WebSocket.RawData) => {
      const msg = JSON.parse(String(raw)) as { type: string };
      if (msg.type !== type) return;
      if (match && !match(msg as Record<string, unknown>)) return;
      clearTimeout(timer);
      socket.off("message", onMsg);
      resolve(msg as Record<string, unknown>);
    };
    socket.on("message", onMsg);
  });
}

describe("REST stats API", () => {
  it("serves teams and spieltage from the given sqlite file", async () => {
    const dbPath = tmpDb();
    const store = await openStatsStore(dbPath);
    const created = store.createTeam("1. Mannschaft");
    expect(created.ok).toBe(true);
    store.close();

    const started = await startServer({
      port: 39151,
      host: "127.0.0.1",
      mode: "offline",
      dbPath,
      publicDir: null,
    });
    try {
      const teamsRes = await fetch(`http://127.0.0.1:${started.port}/api/teams`);
      expect(teamsRes.ok).toBe(true);
      const teams = (await teamsRes.json()) as { teams: { name: string }[] };
      expect(teams.teams.some((team) => team.name === "1. Mannschaft")).toBe(true);

      const daysRes = await fetch(`http://127.0.0.1:${started.port}/api/spieltage`);
      expect(daysRes.ok).toBe(true);
      const days = (await daysRes.json()) as { spieltage: unknown[] };
      expect(Array.isArray(days.spieltage)).toBe(true);

      const infoRes = await fetch(`http://127.0.0.1:${started.port}/api/info`);
      const info = (await infoRes.json()) as { port: number; app: string; version?: string };
      expect(info.app).toBe(STEELDART_APP);
      expect(info.version).toBe(APP_VERSION);
      expect(info.port).toBe(started.port);
    } finally {
      await started.close();
    }
  });
});

describe("GET /api/monitor", () => {
  it("is unavailable on the offline/local server", async () => {
    const started = await startServer({
      port: 39311,
      host: "127.0.0.1",
      mode: "offline",
      dbPath: tmpDb(),
      publicDir: null,
    });
    try {
      const res = await fetch(`http://127.0.0.1:${started.port}/api/monitor`);
      expect(res.status).toBe(404);
      const body = (await res.json()) as { error?: string };
      expect(body.error).toMatch(/Webserver/i);
    } finally {
      await started.close();
    }
  });

  it("lists only live matches with Anlagen-Name and never a room code", async () => {
    const started = await startServer({
      port: 39312,
      host: "127.0.0.1",
      mode: "online",
      dbPath: tmpDb(),
      publicDir: null,
    });
    const sockets: WebSocket[] = [];
    try {
      const emptyRes = await fetch(`http://127.0.0.1:${started.port}/api/monitor`);
      expect(emptyRes.ok).toBe(true);
      const empty = (await emptyRes.json()) as { games: unknown[] };
      expect(empty.games).toEqual([]);

      const setup = await openWs(started.port);
      sockets.push(setup);
      const setupSnap = waitType(setup, "snapshot");
      setup.send(
        JSON.stringify({
          type: "createRoom",
          mode: "online",
          password: getAdminPassword(),
        }),
      );
      await setupSnap;

      const setupMonitor = await fetch(`http://127.0.0.1:${started.port}/api/monitor`);
      expect(((await setupMonitor.json()) as { games: unknown[] }).games).toEqual([]);

      const live = await openWs(started.port);
      sockets.push(live);
      const created = waitType(live, "snapshot");
      live.send(
        JSON.stringify({
          type: "createRoom",
          mode: "online",
          password: getAdminPassword(),
          boardName: "Scheibe 1",
        }),
      );
      const createdMsg = (await created) as { snapshot?: { code?: string; match?: unknown } };
      expect(createdMsg.snapshot?.code).toBeTruthy();
      expect(createdMsg.snapshot?.match).toBeNull();

      const startedSnap = waitType(live, "snapshot");
      live.send(JSON.stringify({ type: "startMatch" }));
      await startedSnap;

      const liveRes = await fetch(`http://127.0.0.1:${started.port}/api/monitor`);
      expect(liveRes.ok).toBe(true);
      const liveBody = (await liveRes.json()) as {
        games: Array<{ boardName: string | null; occupancy: number; match: { id: string }; code?: string }>;
      };
      expect(liveBody.games).toHaveLength(1);
      expect(liveBody.games[0]?.boardName).toBe("Scheibe 1");
      expect(liveBody.games[0]).not.toHaveProperty("code");
      expect(liveBody.games[0]?.match?.id).toBeTruthy();
      expect(Object.keys(liveBody.games[0] ?? {}).sort()).toEqual(["boardName", "match", "occupancy"]);

      const unnamed = await openWs(started.port);
      sockets.push(unnamed);
      const unnamedCreated = waitType(unnamed, "snapshot");
      unnamed.send(
        JSON.stringify({
          type: "createRoom",
          mode: "online",
          password: getAdminPassword(),
        }),
      );
      await unnamedCreated;
      const unnamedStarted = waitType(unnamed, "snapshot");
      unnamed.send(JSON.stringify({ type: "startMatch" }));
      await unnamedStarted;

      const bothRes = await fetch(`http://127.0.0.1:${started.port}/api/monitor`);
      const both = (await bothRes.json()) as {
        games: Array<{ boardName: string | null }>;
      };
      expect(both.games).toHaveLength(2);
      expect(both.games.some((game) => game.boardName === "Scheibe 1")).toBe(true);
      expect(both.games.some((game) => game.boardName == null)).toBe(true);
      expect(both.games.every((game) => !("code" in game))).toBe(true);
    } finally {
      for (const socket of sockets) {
        try {
          socket.close();
        } catch {
          /* ignore */
        }
      }
      await started.close();
    }
  });
});

describe("GET /monitor SPA", () => {
  it("serves index.html for /monitor and /monitor/ without redirects", async () => {
    const dir = mkdtempSync(path.join(tmpdir(), "steeldart-spa-"));
    dirs.push(dir);
    writeFileSync(path.join(dir, "index.html"), "<!doctype html><title>steeldart-spa</title>");

    const started = await startServer({
      port: 39313,
      host: "127.0.0.1",
      mode: "online",
      dbPath: tmpDb(),
      publicDir: dir,
    });
    try {
      for (const pathname of ["/monitor", "/monitor/"]) {
        const res = await fetch(`http://127.0.0.1:${started.port}${pathname}`, { redirect: "manual" });
        expect(res.status).toBe(200);
        expect(res.headers.get("location")).toBeNull();
        expect(await res.text()).toContain("steeldart-spa");
      }
    } finally {
      await started.close();
    }
  });

  it("POST /api/admin/login returns JSON, never the SPA HTML", async () => {
    const dir = mkdtempSync(path.join(tmpdir(), "steeldart-spa-"));
    dirs.push(dir);
    writeFileSync(path.join(dir, "index.html"), "<!doctype html><title>steeldart-spa</title>");

    const started = await startServer({
      port: 39314,
      host: "127.0.0.1",
      mode: "online",
      dbPath: tmpDb(),
      publicDir: dir,
    });
    try {
      const wrong = await fetch(`http://127.0.0.1:${started.port}/api/admin/login`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ password: "not-the-password" }),
      });
      expect(wrong.status).toBe(401);
      expect(wrong.headers.get("content-type") ?? "").toMatch(/json/i);
      const body = (await wrong.json()) as { ok?: boolean; error?: string };
      expect(body.ok).toBe(false);
      expect(body.error).toBe("Passwort falsch");

      const ok = await fetch(`http://127.0.0.1:${started.port}/api/admin/login`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ password: getAdminPassword() }),
      });
      expect(ok.status).toBe(200);
      const granted = (await ok.json()) as { ok?: boolean; token?: string };
      expect(granted.ok).toBe(true);
      expect(granted.token).toBeTruthy();
    } finally {
      await started.close();
    }
  });
});

describe("player create API", () => {
  it("creates players and Training members with empty PassNr", async () => {
    const started = await startServer({
      port: 39321,
      host: "127.0.0.1",
      mode: "offline",
      dbPath: tmpDb(),
      publicDir: null,
    });
    try {
      const token = issueAdminToken();
      const created = await fetch(`http://127.0.0.1:${started.port}/api/players`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name: "Admin Gast", passNr: "" }),
      });
      expect(created.status).toBe(200);
      const body = (await created.json()) as { ok: boolean; player?: { passNr: string | null } };
      expect(body.ok).toBe(true);
      expect(body.player?.passNr).toBeNull();

      const teamsRes = await fetch(`http://127.0.0.1:${started.port}/api/teams`);
      const teams = (await teamsRes.json()) as { teams: { id: string; name: string }[] };
      const training = teams.teams.find((team) => team.name === "Training");
      expect(training).toBeTruthy();

      const first = await fetch(`http://127.0.0.1:${started.port}/api/admin/teams/${training!.id}/players`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
        body: JSON.stringify({ name: "Trainingsgast", passNr: "" }),
      });
      expect(first.status).toBe(200);
      const firstBody = (await first.json()) as { ok: boolean; player?: { passNr: string | null } };
      expect(firstBody.ok).toBe(true);
      expect(firstBody.player?.passNr).toBeNull();

      const second = await fetch(`http://127.0.0.1:${started.port}/api/admin/teams/${training!.id}/players`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
        body: JSON.stringify({ name: "Noch ein Gast" }),
      });
      expect(second.status).toBe(200);
      const secondBody = (await second.json()) as { ok: boolean };
      expect(secondBody.ok).toBe(true);
    } finally {
      await started.close();
    }
  });
});

describe("STEELDART_MODE", () => {
  it("treats ONLINE / Online / online as online (trim, case-insensitive)", () => {
    expect(deployModeFromEnv("ONLINE")).toBe("online");
    expect(deployModeFromEnv("Online")).toBe("online");
    expect(deployModeFromEnv("online")).toBe("online");
    expect(deployModeFromEnv("  ONLINE  ")).toBe("online");
    expect(deployModeFromEnv("offline")).toBe("offline");
    expect(deployModeFromEnv("OFFLINE")).toBe("offline");
    expect(deployModeFromEnv("")).toBe("offline");
    expect(deployModeFromEnv(undefined)).toBe("offline");
  });

  it("starts in online mode when env is ONLINE", async () => {
    const prev = process.env.STEELDART_MODE;
    const prevPort = process.env.PORT;
    const prevApp = process.env.APP_PORT;
    process.env.STEELDART_MODE = "ONLINE";
    process.env.PORT = "39407";
    delete process.env.APP_PORT;
    try {
      const started = await startServer({
        host: "127.0.0.1",
        dbPath: tmpDb(),
        publicDir: null,
      });
      try {
        expect(started.mode).toBe("online");
        expect(started.port).toBe(39407);
        expect(typeof started.app).toBe("function");
        const info = await fetch(`http://127.0.0.1:${started.port}/api/info`);
        expect(info.ok).toBe(true);
        const body = (await info.json()) as { mode?: string; lanUrls?: string[] };
        expect(body.mode).toBe("online");
        expect(body.lanUrls).toEqual([]);
      } finally {
        await started.close();
      }
    } finally {
      if (prev == null) delete process.env.STEELDART_MODE;
      else process.env.STEELDART_MODE = prev;
      if (prevPort == null) delete process.env.PORT;
      else process.env.PORT = prevPort;
      if (prevApp == null) delete process.env.APP_PORT;
      else process.env.APP_PORT = prevApp;
    }
  });
});

describe("Hostinger PORT bind", () => {
  it("listens on process.env.PORT exactly", async () => {
    const prev = process.env.PORT;
    const prevApp = process.env.APP_PORT;
    process.env.PORT = "39401";
    delete process.env.APP_PORT;
    try {
      const started = await startServer({
        host: "127.0.0.1",
        mode: "offline",
        dbPath: tmpDb(),
        publicDir: null,
      });
      try {
        expect(started.port).toBe(39401);
        const res = await fetch(`http://127.0.0.1:${started.port}/api/health`);
        expect(res.ok).toBe(true);
        const healthz = await fetch(`http://127.0.0.1:${started.port}/healthz`);
        expect(healthz.status).toBe(200);
        expect(await healthz.text()).toBe("ok");
      } finally {
        await started.close();
      }
    } finally {
      if (prev == null) delete process.env.PORT;
      else process.env.PORT = prev;
      if (prevApp == null) delete process.env.APP_PORT;
      else process.env.APP_PORT = prevApp;
    }
  });

  it("listens on process.env.APP_PORT when PORT is unset", async () => {
    const prev = process.env.PORT;
    const prevApp = process.env.APP_PORT;
    delete process.env.PORT;
    process.env.APP_PORT = "39402";
    try {
      const started = await startServer({
        host: "127.0.0.1",
        mode: "offline",
        dbPath: tmpDb(),
        publicDir: null,
      });
      try {
        expect(started.port).toBe(39402);
        const healthz = await fetch(`http://127.0.0.1:${started.port}/healthz`);
        expect(healthz.status).toBe(200);
        expect(await healthz.text()).toBe("ok");
      } finally {
        await started.close();
      }
    } finally {
      if (prev == null) delete process.env.PORT;
      else process.env.PORT = prev;
      if (prevApp == null) delete process.env.APP_PORT;
      else process.env.APP_PORT = prevApp;
    }
  });

  it("never hops when PORT is set, even if options.port differs", async () => {
    const prev = process.env.PORT;
    const prevApp = process.env.APP_PORT;
    process.env.PORT = "39405";
    delete process.env.APP_PORT;
    try {
      const started = await startServer({
        port: 3000,
        host: "127.0.0.1",
        mode: "offline",
        dbPath: tmpDb(),
        publicDir: null,
      });
      try {
        expect(started.port).toBe(39405);
      } finally {
        await started.close();
      }
    } finally {
      if (prev == null) delete process.env.PORT;
      else process.env.PORT = prev;
      if (prevApp == null) delete process.env.APP_PORT;
      else process.env.APP_PORT = prevApp;
    }
  });
});

describe("primary boot singleton", () => {
  it("returns the same listener when startServer() is called twice", async () => {
    const g = globalThis as { __steeldartStarted?: Promise<{ server: unknown; port: number; close: () => Promise<void> }> };
    delete g.__steeldartStarted;
    const prev = process.env.PORT;
    const prevApp = process.env.APP_PORT;
    const prevDb = process.env.STEELDART_DB;
    const prevHost = process.env.HOST;
    process.env.PORT = "39411";
    process.env.STEELDART_DB = tmpDb();
    process.env.HOST = "127.0.0.1";
    delete process.env.APP_PORT;
    try {
      const a = await startServer();
      const b = await startServer();
      expect(a.server).toBe(b.server);
      expect(a.port).toBe(39411);
      await a.close();
    } finally {
      delete g.__steeldartStarted;
      if (prev == null) delete process.env.PORT;
      else process.env.PORT = prev;
      if (prevApp == null) delete process.env.APP_PORT;
      else process.env.APP_PORT = prevApp;
      if (prevDb == null) delete process.env.STEELDART_DB;
      else process.env.STEELDART_DB = prevDb;
      if (prevHost == null) delete process.env.HOST;
      else process.env.HOST = prevHost;
    }
  });
});

describe("online rooms stay isolated", () => {
  it("does not send snapshots to sockets that never joined, and createRoom always allocates a new code", async () => {
    const started = await startServer({
      port: 39331,
      host: "127.0.0.1",
      mode: "online",
      dbPath: tmpDb(),
      publicDir: null,
    });
    const sockets: WebSocket[] = [];
    try {
      const spectator = await openWs(started.port);
      sockets.push(spectator);
      const leaked: unknown[] = [];
      spectator.on("message", (raw) => leaked.push(JSON.parse(String(raw))));

      const host1 = await openWs(started.port);
      sockets.push(host1);
      const created1 = waitType(host1, "snapshot");
      host1.send(
        JSON.stringify({
          type: "createRoom",
          mode: "online",
          password: getAdminPassword(),
          boardId: "board-1",
          boardName: "Scheibe 1",
        }),
      );
      const snap1 = (await created1) as { snapshot?: { code?: string; lanUrls?: string[] } };
      const code1 = snap1.snapshot?.code;
      expect(code1).toBeTruthy();
      expect(snap1.snapshot?.lanUrls).toEqual([]);

      const startedSnap = waitType(host1, "snapshot");
      host1.send(JSON.stringify({ type: "startMatch", boardId: "board-1", boardName: "Scheibe 1" }));
      await startedSnap;

      const host2 = await openWs(started.port);
      sockets.push(host2);
      const created2 = waitType(host2, "snapshot");
      host2.send(
        JSON.stringify({
          type: "createRoom",
          mode: "online",
          password: getAdminPassword(),
          boardId: "board-2",
          boardName: "Scheibe 2",
        }),
      );
      const snap2 = (await created2) as { snapshot?: { code?: string } };
      expect(snap2.snapshot?.code).toBeTruthy();
      expect(snap2.snapshot?.code).not.toBe(code1);

      await new Promise((r) => setTimeout(r, 250));
      expect(leaked).toEqual([]);

      spectator.send(JSON.stringify({ type: "joinRoom", code: code1 }));
      const joined = (await waitType(spectator, "snapshot")) as { snapshot?: { code?: string } };
      expect(joined.snapshot?.code).toBe(code1);
      const afterJoin = leaked.length;
      spectator.send(JSON.stringify({ type: "leaveRoom" }));
      await new Promise((r) => setTimeout(r, 50));
      const hostBack = waitType(host1, "snapshot");
      host1.send(JSON.stringify({ type: "toSetup" }));
      await hostBack;
      await new Promise((r) => setTimeout(r, 200));
      expect(leaked.length).toBe(afterJoin);
    } finally {
      for (const socket of sockets) {
        try {
          socket.close();
        } catch {
          /* ignore */
        }
      }
      await started.close();
    }
  });
});

describe("toSetup ends the match", () => {
  it("host returns the room to setup; rejoining does not continue the match", async () => {
    const started = await startServer({
      port: 39341,
      host: "127.0.0.1",
      mode: "online",
      dbPath: tmpDb(),
      publicDir: null,
    });
    const sockets: WebSocket[] = [];
    try {
      const host = await openWs(started.port);
      sockets.push(host);
      const created = waitType(host, "snapshot");
      host.send(
        JSON.stringify({
          type: "createRoom",
          mode: "online",
          password: getAdminPassword(),
        }),
      );
      const createdMsg = (await created) as {
        snapshot?: { code?: string; isHost?: boolean; match?: unknown; phase?: string };
      };
      const code = createdMsg.snapshot?.code;
      expect(code).toBeTruthy();
      expect(createdMsg.snapshot?.isHost).toBe(true);

      const startedSnap = waitType(host, "snapshot");
      host.send(JSON.stringify({ type: "startMatch" }));
      const live = (await startedSnap) as { snapshot?: { match?: unknown; phase?: string } };
      expect(live.snapshot?.match).toBeTruthy();
      expect(live.snapshot?.phase).toBe("match");

      const ended = waitType(host, "snapshot");
      host.send(JSON.stringify({ type: "toSetup" }));
      const setup = (await ended) as { snapshot?: { match?: unknown; phase?: string } };
      expect(setup.snapshot?.match).toBeNull();
      expect(setup.snapshot?.phase).toBe("setup");

      const guest = await openWs(started.port);
      sockets.push(guest);
      const joined = waitType(guest, "snapshot");
      guest.send(JSON.stringify({ type: "joinRoom", code }));
      const guestSnap = (await joined) as { snapshot?: { match?: unknown; phase?: string; isHost?: boolean } };
      expect(guestSnap.snapshot?.phase).toBe("setup");
      expect(guestSnap.snapshot?.match).toBeNull();
      expect(guestSnap.snapshot?.isHost).toBe(false);

      const denied = waitType(guest, "error");
      guest.send(JSON.stringify({ type: "toSetup" }));
      const err = (await denied) as { message?: string };
      expect(err.message).toMatch(/Host/);
    } finally {
      for (const socket of sockets) {
        try {
          socket.close();
        } catch {
          /* ignore */
        }
      }
      await started.close();
    }
  });

  it("lets any local client end the match", async () => {
    const started = await startServer({
      port: 39352,
      host: "127.0.0.1",
      mode: "offline",
      dbPath: tmpDb(),
      publicDir: null,
    });
    const sockets: WebSocket[] = [];
    try {
      const first = await openWs(started.port);
      sockets.push(first);
      const startedSnap = waitType(
        first,
        "snapshot",
        (msg) => Boolean((msg.snapshot as { match?: unknown } | undefined)?.match),
      );
      first.send(JSON.stringify({ type: "startMatch" }));
      await startedSnap;

      const second = await openWs(started.port);
      sockets.push(second);
      const ended = waitType(
        second,
        "snapshot",
        (msg) => (msg.snapshot as { match?: unknown } | undefined)?.match == null,
      );
      second.send(JSON.stringify({ type: "toSetup" }));
      const setup = (await ended) as { snapshot?: { match?: unknown; phase?: string } };
      expect(setup.snapshot?.match).toBeNull();
      expect(setup.snapshot?.phase).toBe("setup");
    } finally {
      for (const socket of sockets) {
        try {
          socket.close();
        } catch {
          /* ignore */
        }
      }
      await started.close();
    }
  });
});

describe("startMatch roster", () => {
  it("refuses a team match when clubs are selected and slots are empty", async () => {
    const started = await startServer({
      port: 39351,
      host: "127.0.0.1",
      mode: "offline",
      dbPath: tmpDb(),
      publicDir: null,
    });
    const socket = await openWs(started.port);
    try {
      const updated = waitType(
        socket,
        "snapshot",
        (msg) => ((msg.snapshot as { config?: { teams?: unknown[] } } | undefined)?.config?.teams?.length ?? 0) > 0,
      );
      socket.send(
        JSON.stringify({
          type: "updateConfig",
          config: {
            ...createDefaultConfig(),
            teamPlay: "team",
            teams: [
              { id: "t1", name: "Alpha" },
              { id: "t2", name: "Beta" },
            ],
            players: [
              { id: "", name: "" },
              { id: "", name: "" },
              { id: "", name: "" },
              { id: "", name: "" },
            ],
          },
        }),
      );
      await updated;
      const failed = waitType(socket, "error");
      socket.send(JSON.stringify({ type: "startMatch" }));
      const err = await failed;
      expect(err.message).toBe("Bitte für jeden Platz einen Spieler zuweisen.");
    } finally {
      try {
        socket.close();
      } catch {
        /* ignore */
      }
      await started.close();
    }
  });
});

describe("Hostinger CJS entry", () => {
  it("server.cjs is require-safe CommonJS", () => {
    const src = readFileSync(path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "server.cjs"), "utf8");
    expect(src).toContain("steeldart starting");
    expect(src).toContain("module.exports");
    expect(src).not.toMatch(/^import\s/m);
  });
});
