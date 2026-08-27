# Changelog

Alle nennenswerten Änderungen an der App. Die Versionsnummer steht in `package.json`, im Dateinamen der portable Exe und in der Oberfläche.

## [1.2.0] - 2026-08-27

### Neu

- Spielmodus **Highscore**: 7 Runden, höchste Punktzahl gewinnt. Persönlicher Rekord in der Statistik; Gratulation wenn er übertroffen wird.
- Startbildschirm: Fußzeile mit Copyright, Impressum und Datenschutz; Admin- und Offline-Zugang dort statt über der Karte.
- Admin-Anmeldung im Match-Menü.
- Spielreihenfolge-Popup bei Rematch und bei mehreren Legs (Cricket, Elimination, Around the Clock, Shanghai, Highscore).

### Geändert

- x01: Standard Eingabe Gesamteingabe; Team-Beschreibungen.
- Cricket / Elimination / Clock / Shanghai: immer 2 Spieler, Spieler 1 beginnt, kein Ausbullen, kein „Wirft zuerst“.
- Around the Clock Nur Doubles/Triples: Zahlen werden nicht übersprungen.
- Shanghai: Feld „Runden“; „Shanghai zählt nur Punkte“ entfällt.
- QR-Code im Match in der Kopfzeile, verdeckt nicht mehr die Spielerleiste.
- Shanghai, Elimination, Around the Clock, Highscore und Cricket: Anzeige folgt der festgelegten Wurfreihenfolge (erster Spieler oben bzw. links).
- Dev-Tools: Vite 6.4.3, Vitest 3.2.7, esbuild 0.28.2 (Hostinger-Scan: Dev-Server-CVEs, nicht die produktive Node-App).

### Behoben

- x01: bei 2 Spielern beginnt Spieler 2, bei mehr als 2 Spielern Spieler 1 — auch nach Wechsel von Cricket oder nach Ändern der Spielerzahl.
- Desktop-Build mit esbuild 0.28 (Vite-Target Safari 14).

## [1.1.9] - 2026-08-27

### Geändert

- Einzige veröffentlichte Desktop-Version. Ältere GitHub-Releases entfallen.

## [1.1.8] - 2026-08-26

### Geändert

- Desktop-Release zum Testen der In-App-Aktualisierung (von 1.1.7 auf 1.1.8).

## [1.1.7] - 2026-08-26

### Behoben

- Windows: In-App-Update hat eine zweite Exe neben die alte gelegt und den Neustart oft nicht ausgeführt. Die gestartete Datei wird jetzt überschrieben und danach neu gestartet.

## [1.1.6] - 2026-08-26

### Geändert

- Desktop-Release zum Testen der In-App-Aktualisierung (von 1.1.5 auf 1.1.6).

## [1.1.5] - 2026-08-26

### Behoben

- Windows: Nach „Aktualisieren“ stürzte die App mit „Object has been destroyed“ ab, weil das Fenster schon geschlossen war. Das Update beendet den Prozess jetzt sauber und startet die neue Exe.

## [1.1.4] - 2026-08-26

### Geändert

- Desktop-Release zum Testen der In-App-Aktualisierung (von 1.1.3 auf 1.1.4).

## [1.1.3] - 2026-08-26

### Neu

- Team-Modus für x01 und Cricket: **Liga-Team** (ein Zähler pro Mannschaft) und **Team** (eigene Scores, Team-Regeln beim Ausmachen / Cricket-Schließen)
- Desktop: Update aus GitHub Releases in der App (prüfen, Version wählen, **Aktualisieren**). Privates Repo: optionales GitHub-Token (classic PAT, Recht `repo`)

### Geändert

- Kiosk ist aus, außer `STEELDART_KIOSK=1`. Windows und Pi starten im maximierten Fenster; F11 bleibt Vollbild.
- Teamspiele: Anzeige nach Mannschaft (Team, dann beide Spieler). Ohne ausgewählte Mannschaften werden leere Plätze beim Start dauerhaft als Spieler angelegt; mit Mannschaften startet das Match erst, wenn jeder Platz belegt ist.
- Elimination: Standard-Ziel ist **301** (nicht mehr 501).
- Around the Clock: richtiges Doppel überspringt die nächste Zahl, richtiges Triple die nächsten zwei.
- Shanghai: nach 20 kommt Bull (nicht 21).
- Legs/Sätze: x01 bleibt First to 3 / 1 Satz; alle anderen Spiele starten mit 1 / 1.

### Behoben

- Lokal: „Neues Spiel“ ging fehl mit „Nur der Host kann das Match beenden“, wenn ein anderer Tab oder ein zweites Gerät zuerst verbunden war.

## [1.1.2] - 2026-08-25

### Neu

- Portable Raspberry-Pi-Paket für **32-Bit** (`linux-armv7l`, z. B. Raspberry Pi OS 32-Bit). Datei: `steeldart-counter-*-linux-armv7l.zip`

## [1.1.1] - 2026-08-25

### Behoben

- Online: „Beenden“ hat nur den Raum verlassen, das Match lief weiter (Raumcode setzte das Spiel fort). Der Host geht jetzt wie offline zurück zur Match-Einrichtung und beendet das Spiel.

## [1.1.0] - 2026-08-25

Erstes versioniertes Release (vorher nur rolling `latest` ohne Historie).

### Neu

- Cricket mit drei Wertungen: Normal, CutThroat und No Score
- Autodarts als eigene Eingabe (Tastatur bleibt Standard); Board Manager im LAN, Standard `http://127.0.0.1:3180`
- Versionsnummer in der App (Startbildschirm, Admin, Fenstertitel) und versionierte GitHub-Releases mit diesen Notes

### Behoben

- Autodarts-Button im Match hat fälschlich „Keine Darts eingegeben“ gezeigt (leere Aufnahme bestätigt)

## [1.0.0]

Erstes portable Desktop-Build. Wurde auf GitHub als **Portable Builds (aktuell)** (Tag `latest`) bei jedem Push ersetzt, ohne eigene Release-Notes.
