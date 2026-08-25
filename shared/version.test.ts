import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import { APP_VERSION } from "./version.js";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");

describe("version", () => {
  it("matches package.json", () => {
    const pkg = JSON.parse(readFileSync(join(root, "package.json"), "utf8")) as { version: string };
    expect(APP_VERSION).toBe(pkg.version);
  });

  it("has a CHANGELOG section for the current version", () => {
    const log = readFileSync(join(root, "CHANGELOG.md"), "utf8");
    expect(log).toMatch(new RegExp(`^## \\[${APP_VERSION.replaceAll(".", "\\.")}\\]`, "m"));
  });
});
