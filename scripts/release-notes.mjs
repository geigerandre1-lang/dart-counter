import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const pkg = JSON.parse(fs.readFileSync(path.join(root, "package.json"), "utf8"));
const version = pkg.version;
const log = fs.readFileSync(path.join(root, "CHANGELOG.md"), "utf8");
const escaped = version.replace(/\./g, "\\.");
const match = log.match(new RegExp(`## \\[${escaped}\\][\\s\\S]*?(?=\\n## \\[|$)`));

if (!match) {
  console.error(`CHANGELOG.md hat keinen Abschnitt ## [${version}].`);
  process.exit(1);
}

const sha = process.env.GITHUB_SHA ? process.env.GITHUB_SHA.slice(0, 7) : "";
let notes = `${match[0].trim()}

**Windows (x64):** \`steeldart-counter-*-win-x64.exe\` — doppelklicken, kein Installer.
**Raspberry Pi 64-Bit (linux-arm64):** \`steeldart-counter-*-linux-arm64.zip\` — entpacken, \`chmod +x\`, \`./start.sh\`. Update: Zip nach Downloads, dann \`~/update-steeldart-counter.sh\` (siehe \`packaging/update.sh\`).
**Raspberry Pi 32-Bit (linux-armv7l):** \`steeldart-counter-*-linux-armv7l.zip\` — entpacken, \`chmod +x\`, \`./start.sh\`. Update analog.`;
if (sha) notes += `\nCommit: ${sha}`;

process.stdout.write(`${notes}\n`);
