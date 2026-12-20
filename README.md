# Steeldart Dart-Counter

Zähler für Steeldart-Spiele. Die **Spielregeln liegen immer auf dem Server**. Die Desktop-App und der Browser sind Clients.

## Desktop-App (Windows und Raspberry Pi)

Eigenes Fenster (Electron), kein Browser mit Adressleiste. Dieselbe Codebasis. **Chromium ist nicht nötig** — die portable App *ist* die Desktop-Anwendung.

Beim Start wählst du den Modus:

| Desktop-Modus | Was passiert |
| --- | --- |
| **Offline** | Nur sichtbar, wenn keine Webserver-URL gesetzt ist **oder** der Online-Server nicht erreichbar ist. Zusätzlich unten rechts (unter Admin) ein dezenter **Offline**-Link mit Bestätigung, falls der Server erreichbar ist. Die App startet dann einen lokalen Server. Handys öffnen die LAN-IP oder scannen den **QR-Code**. Alle landen im **einen** lokalen Spiel, ohne Raum-ID. Schließen speichert den Stand 2 Stunden; LAN-Beitritt geht nur bei laufender App. |
| **Online** | Kein lokaler Spielserver. Verbindung zum Node-Webserver. **Jede Anlage bekommt einen eigenen Raum.** Raum bleibt 2h nach letzter Aktion (auch ohne Desktop). Dieselbe Anlage innerhalb von 2 Stunden: gleicher Raum; sonst neuer Code. Die Website `/` tritt nicht von allein bei. |

Unter Windows und Raspberry Pi: maximiertes App-Fenster, F11 Vollbild, Escape beendet Vollbild. Kiosk (rahmenlos, immer Vollbild) nur mit `STEELDART_KIOSK=1`.

Entwicklung aus dem Quellcode:

```bash
npm install
npm run desktop
```

`npm run pi` ist dasselbe. Ohne erneutes Bauen: `npm run electron`.

## Portable Apps (Windows und Raspberry Pi)

**Download:** [GitHub Releases](https://github.com/geigerandre1-lang/dart-counter/releases). Jeder Push auf `master` baut neu und veröffentlicht **zwei** Einträge:

- **`v1.1.0`** (Versionsnummer aus `package.json`) — bleibt stehen, mit Release-Notes aus `CHANGELOG.md`
- **`latest`** — dieselben Dateien, Titel `v1.1.0 (aktuell)`, für den gewohnten Download-Link

Die Dateinamen enthalten die Version, z. B. `steeldart-counter-1.1.0-win-x64.exe`. In der App steht die Nummer auf dem Startbildschirm und im Admin. Die Desktop-App prüft GitHub Releases im Hintergrund und bietet **Aktualisieren** an (Windows: neue Exe neben der aktuellen; Pi: Programmordner tauschen, `~/.config` bleibt). Für das private Repo ein GitHub-Token (classic PAT, Recht `repo`) unter Admin speichern.

Neues Release: Version in `package.json` hochzählen, Abschnitt in `CHANGELOG.md` anlegen, dann auf `master` pushen.

Auf der Release-Seite liegen **drei** Arten von Dateien:

| Plattform | Datei | Start |
| --- | --- | --- |
| **Windows** (x64) | `steeldart-counter-*-win-x64.exe` | Doppelklick — **kein Setup, keine Installation** |
| **Raspberry Pi 64-Bit** (`arm64`) | `steeldart-counter-*-linux-arm64.zip` | Entpacken, `chmod +x`, `./start.sh` |
| **Raspberry Pi 32-Bit** (`armv7l`) | `steeldart-counter-*-linux-armv7l.zip` | Entpacken, `chmod +x`, `./start.sh` |

Zusätzlich als Actions-Artifacts (Repo → **Actions** → **Portable Builds**).

Binaries gehören **nicht** ins Git (`release/` und `dist/` stehen in `.gitignore`).

### Windows portable lokal bauen

Node 18+:

```powershell
npm install
npm run dist:win
```

Ergebnis unter `release/`: z. B. `steeldart-counter-1.1.0-win-x64.exe`. Die Datei irgendwohin kopieren und doppelklicken.

### Raspberry Pi — fertiges Paket starten

Kein Chromium, kein `apt install chromium`. Welche Zip:

```bash
uname -m
```

- `aarch64` / `arm64` → `steeldart-counter-*-linux-arm64.zip`
- `armv7l` / `armv6l` → `steeldart-counter-*-linux-armv7l.zip` (32-Bit)

```bash
unzip steeldart-counter-*-linux-armv7l.zip -d ~/steeldart-counter
cd ~/steeldart-counter
# Falls die Dateien in einem Unterordner liegen (linux-armv7l-unpacked o. ä.), dort hinein:
# cd linux-armv7l-unpacked
chmod +x steeldart-counter start.sh
./start.sh
```

64-Bit analog mit `linux-arm64` / `linux-arm64-unpacked`. `.tar.gz` analog: `tar -xzf steeldart-counter-*-linux-armv7l.tar.gz`.

Die Datei `steeldart-counter` *ist* die App.

### Raspberry Pi — Update

Einstellungen (Server-URL, Passwort, Autodarts, Scheibenname), Offline-Spielstand und lokale Statistik liegen unter `~/.config/` und **bleiben** beim Tausch des Programmordners erhalten. Desktop-Icon und Autostart ebenfalls.

In der App: **Auf Updates prüfen** / **Aktualisieren** (Admin, Startbildschirm, Match-Menü). Alternativ weiterhin per Skript:

Einmalig `packaging/update.sh` auf den Pi kopieren (z. B. nach `~/update-steeldart-counter.sh`). Ab dem nächsten Release liegt `update.sh` auch in der Zip.

Neue Zip nach `~/Downloads` legen, App beenden, dann:

```bash
chmod +x ~/update-steeldart-counter.sh
~/update-steeldart-counter.sh
```

Oder: `~/update-steeldart-counter.sh /pfad/zur/steeldart-counter-*-linux-arm64.zip`. Mit `--start` startet die App danach (nur wenn `DISPLAY` gesetzt ist, z. B. am Pi-Desktop).

Das Skript erkennt 64-Bit (`linux-arm64`) vs. 32-Bit (`linux-armv7l`), stoppt die laufende App, ersetzt `~/steeldart-counter` und legt eine Kopie nach `~/update-steeldart-counter.sh`.

### Auf dem Pi selbst bauen

CI baut linux-arm64 per Cross-Compile auf `ubuntu-latest` (private GitHub-Free-Konten haben keinen ARM-Runner). Lokal am Pi (nativ, empfohlen):

```bash
sudo apt update
sudo apt install -y git nodejs npm
git clone https://github.com/geigerandre1-lang/dart-counter.git dart-counter
cd dart-counter
npm install
npm run dist:pi:native
# nur 64-Bit: npm run dist:pi:arm64
```

`dist:pi` macht dasselbe, überspringt aber das Neuübersetzen nativer Module (Fallback `sql.js` reicht). `dist:pi:native` / `dist:pi:arm64` bauen `better-sqlite3` gegen Electron — besser, wenn Compiler-Tools vorhanden sind.

Ergebnis:

- `release/linux-arm64-unpacked/` — Ordner zum Kopieren
- `release/steeldart-counter-*-linux-arm64.zip` / `.tar.gz` — Archive zum Verteilen
- analog `linux-armv7l` für 32-Bit (Pi 3), wenn `dist:pi` / `dist:pi:native` beide Architekturen bauen

Von Windows aus (nur Konfiguration testen, oft ohne lauffähige ARM-Binary):

```powershell
npm run dist:pi
```

Wenn electron-builder ARM von Windows nicht packen kann: Quellcode auf den Pi legen und dort `npm run dist:pi:arm64` bzw. `dist:pi:native` ausführen.

Display drehen (Beispiel):

```bash
xrandr --output HDMI-1 --rotate left
```

Autostart: Electron, **nicht** Chromium. Siehe `packaging/steeldart-counter.desktop` und `packaging/steeldart-counter.service`. Helfer: `packaging/start-desktop.sh`.

Handy im selben WLAN: `http://<ip>:3000` oder QR-Code in Setup/Match (**Mit Handy beitreten**).

Beide Plattformen auf einmal (Windows portable + Pi-Artefakte, soweit der Host das kann):

```bash
npm run dist
```

## Web-App auf dem öffentlichen Node-Server

Online-Modus (Räume, Monitor, Admin). **Kein Python, kein node-gyp.** `better-sqlite3` und Electron sind optional; fehlt das Native-Addon, nutzt der Server **sql.js** (reines JavaScript).

```bash
STEELDART_MODE=online npm run build
STEELDART_MODE=online npm start
```

PowerShell:

```powershell
$env:STEELDART_MODE="online"
npm run build
npm start
```

`npm start` startet **sofort** `server.cjs` → `dist/server.cjs` (kein Vite zur Laufzeit, wenn `dist/client` schon da ist). Fehlt das Client-Build, baut der Start **einmal** mit Vite. Der Server-Bundle wird beim Start mit esbuild erzeugt/aktualisiert; `sql-wasm.wasm` wird kopiert.

### Hostinger (Node.js, Express-Preset)

**Eingabedatei / Startdatei: `app.js` lassen.** `app.js` ist CommonJS (Kopie von `server.cjs`): `node app.js` und `require("./app.js")` funktionieren. `package.json` hat kein `"type": "module"` mehr — sonst stirbt das Express-Preset mit `ERR_REQUIRE_ESM` und **leeren Runtime-Logs** (503). Procfile: `web: node server.cjs`.

| Panel-Feld | Wert |
| --- | --- |
| Node.js-Version | **18** (oder höher) |
| **Anwendungsroot** | Ordner des Git-Repos (nicht `public_html`) |
| **Eingabedatei / Startdatei der Anwendung** | **`app.js`** (nicht `dist/electron.cjs`) |
| **Build-Befehl** | leer lassen, oder optional `npm run build:web` |
| **Start-Befehl** | nur falls extra nötig: `npm start` |
| **STEELDART_MODE** | `online` (auch `ONLINE` / `Online` — Vergleich ist case-insensitive) |
| **PORT** | **nicht setzen** — das Panel injiziert den Port |

Die Domain `dart-counter.turniertool.eu` muss **dieser Node-App** zugeordnet sein. `package.json` `"main"` ist `server.cjs`. Nach Git-Pull **Redeploy** und Status **Running**.

Der Server bindet `process.env.PORT` (sonst `APP_PORT`, sonst 3000) auf `0.0.0.0`. Kein Port-Hopping wenn `PORT` gesetzt ist. `better-sqlite3` darf fehlen — Fallback ist sql.js (`dist/sql-wasm.wasm` oder `node_modules/sql.js`).

**Umgebung:**

```bash
STEELDART_MODE=online
STEELDART_ADMIN_PASSWORD=dein-geheimes-passwort
```

`PORT` nicht von Hand setzen. Optional: `STEELDART_SQLJS=1` (sql.js erzwingen, Native-SQLite gar nicht laden).

**MySQL (Hostinger, empfohlen für den Online-Server):** Wenn Host, Benutzer und Datenbankname gesetzt sind, speichert der Server in MySQL. Das Passwort geht **nicht** in eine URL — Sonderzeichen (`@ # % & !`) bleiben erhalten. In den Logs steht nur `password=********`.

Für die **Datenbank derselben Hostinger-Seite** (nicht Remote-Host):

```bash
STEELDART_MYSQL_HOST=localhost
STEELDART_MYSQL_USER=uXXXX_dartcounter
STEELDART_MYSQL_PASSWORD=dein-db-passwort
STEELDART_MYSQL_DATABASE=uXXXX_dartcounter
```

`127.0.0.1` / `localhost` werden **nicht per TCP** verbunden (sonst `'user'@'::1'` / `@'127.0.0.1'` und Access denied). Lokal nutzt die App den Unix-Socket (`/tmp/mysql.sock` oder `/var/run/mysqld/mysqld.sock`). Optional: `STEELDART_MYSQL_SOCKET=/pfad/mysql.sock`. **SSL aus** lassen.

Passwort: das des **MySQL-Users** (hPanel → Datenbanken), nicht das Hosting-Login. Roh einfügen, ohne Anführungszeichen.

Wenn das Panel `$` `#` `&` verschluckt — **Base64** (empfohlen auf Hostinger):

PowerShell:

```powershell
[Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes('dein-db-passwort'))
```

Dann nur:

```bash
STEELDART_MYSQL_PASSWORD_B64=ZGVpbi1kYi1wYXNzd29ydA==
```

`STEELDART_MYSQL_PASSWORD` in dem Fall leer lassen / löschen.

```bash
STEELDART_MODE=online
STEELDART_ADMIN_PASSWORD=dein-geheimes-passwort
STEELDART_MYSQL_HOST=localhost
STEELDART_MYSQL_USER=dein-db-benutzer
STEELDART_MYSQL_PASSWORD=dein-db-passwort
STEELDART_MYSQL_DATABASE=dein-db-name
```

Ohne diese drei Pflichtfelder (Host, Benutzer, Datenbank) bleibt SQLite aktiv.

**SQLite-Datei (Hostinger, Fallback):** Jedes Redeploy löscht `hbuilds/versions/<uuid>/nodejs/`. Die App legt die Datenbank deshalb **nicht** dort ab. Wenn `cwd` `hbuilds` enthält, wird automatisch

`…/domains/dart-counter.turniertool.eu/data/steeldart.sqlite`

genutzt (vom cwd nach oben bis zum Ordner `hbuilds`, dann dessen Parent + `data/`). Alternativ **`STEELDART_DB` auf einen absoluten Pfad außerhalb von `versions/` setzen** (empfohlen, dann gilt nur dieser Wert). Der Start loggt den verwendeten Pfad einmal (`sqlite file: …`). sql.js schreibt bei jeder Änderung in diese Datei.

```bash
STEELDART_DB=/home/…/domains/dart-counter.turniertool.eu/data/steeldart.sqlite
```

Kein `--omit=dev` beim Install: der Build braucht Vite und esbuild (`devDependencies`). Volles `npm install` ist korrekt.

Die öffentliche Website `/` bleibt auf **Raum-ID eingeben**, bis jemand eine ID eintippt oder Admin einen Raum eröffnet. Browser **treten nicht automatisch** dem letzten/aktuellen Spiel bei (kein LOCAL, kein „letzter Raum“). Snapshots gehen nur an Sockets nach `joinRoom` / `createRoom`. Optional: QR-Link `https://<server>/?raum=CODE` tritt gezielt diesem Raum bei. `/api/info` liefert im Online-Modus keine LAN-URLs mit internem Port — die Website bleibt same-origin (kein `:3000`).

### Live-Monitor `/monitor`

Unter `https://<server>/monitor` läuft die **Zuschauer-Ansicht** (laufende Spiele, Anlagen-Name — keine Raum-IDs). Nur im Online-Modus. API: `GET /api/monitor`.

### Admin-Passwort

**Raum eröffnen (Semi-Offline)** erscheint erst nach **Admin-Login** (dezenter Link unten rechts). Das Passwort kommt aus der Umgebung:

```bash
export STEELDART_ADMIN_PASSWORD='dein-geheimes-passwort'
STEELDART_MODE=online npm start
```

PowerShell:

```powershell
$env:STEELDART_ADMIN_PASSWORD="dein-geheimes-passwort"
$env:STEELDART_MODE="online"
npm start
```

Ohne gesetzte Variable nutzt der Server den im Code hinterlegten Fallback — **in Produktion immer `STEELDART_ADMIN_PASSWORD` setzen**. Das UI-Login reicht nicht: `createRoom` prüft Passwort oder Admin-Token erneut.

**Desktop:** Unter Admin bzw. auf dem Startbildschirm **Webserver-URL** und **Online-Passwort** (dasselbe wie `STEELDART_ADMIN_PASSWORD`) speichern. Online starten schickt dieses Passwort an `createRoom` — kein zweites Login mit dem lokalen Fallback (`Admin17`) nötig. Dasselbe Online-Passwort kann auch den Desktop-Admin (Teams, Statistik) entsperren.

Maximal **4 Räume gleichzeitig**; der 5. Versuch wird auf Deutsch abgelehnt. Beitreten per ID zählt nicht als Admin und braucht kein Passwort.

Leere Online-Räume bleiben **2 Stunden nach der letzten Aktion** bestehen (auch ohne Desktop-Client). Jede Aktion eines Web-Clients setzt den Timer zurück. Danach räumt der Server den Raum auf. Die 4-Räume-Grenze zählt diese gepufferten Räume mit.

**Desktop Online:** Jede Anlage (eindeutige Board-ID + Name) eröffnet einen **eigenen Raum**. Gespeichert wird `{ serverUrl, roomCode, boardId }` pro Board, nicht global. Beim erneuten Start derselben Anlage innerhalb von 2 Stunden (gleicher Server): dieser Raum. Sonst immer `createRoom` mit neuem Code — nie der Raum einer anderen Anlage. Zwei Desktops → zwei Raum-IDs; Web-Spieler wählen die ID, `/monitor` zeigt beide Scheiben.

**Desktop Offline:** Beim Beenden wird der Spielstand auf die Platte geschrieben. LAN-Beitritt geht nur, solange die App läuft. Beim nächsten Offline-Start innerhalb von 2 Stunden erscheint *„Laufendes Spiel fortsetzen?“* oder *„Neuen Raum erstellen“*.

## Web ohne Desktop (Entwicklung)

```bash
npm run dev
```

Browser: `http://localhost:5173`

## Tests

```bash
npm test
```

## Spiele

- **x01** — 301/501/701/901; Straight/Double In; Straight/Double/Master Out
- **Cricket** — 15–20 + Bull, eigene oder zufällige Zahlen
- **Elimination** — Leben; Score halten oder übertreffen
- **Around the Clock** — 1→20→Bull; Doppel überspringt eine Zahl, Triple zwei
- **Shanghai** — 1→20→Bull; Shanghai (S+D+T) kann sofort gewinnen

Eingabe: **Einzeleingabe** oder **Gesamteingabe** (0–180).

## Eigene Kamera-Wertung (Scheibe)

Unter `board/` liegt ein eigener lokaler Scorer für drei OV9732-Kameras. Er ersetzt Autodarts nicht automatisch. Simulation ohne Kameras:

```bash
cd board
python3 -m pip install -r requirements.txt
python3 -m scheibe --sim --host 0.0.0.0 --port 3181
```

Die Operator-Seite läuft auf Port **3181**. Unsichere Treffer bleiben zur Prüfung. `/api/state` hat dieselbe Form wie der bisherige Board-Manager, damit der Dart-Counter die bestätigten Würfe lesen kann. Details: `board/README.md`.
