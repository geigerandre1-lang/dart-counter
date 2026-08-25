# Changelog

Alle nennenswerten Änderungen an der App. Die Versionsnummer steht in `package.json`, im Dateinamen der portable Exe und in der Oberfläche.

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
