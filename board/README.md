# Scheibe — Kamera-Scorer

Lokaler Dienst für die automatische Dart-Erkennung. Drei Kameras sollen später
jeden Dart sehen, der Score bleibt aber **prüfbar**: unsichere Treffer werden
nie stillschweigend übernommen. Der Dienst ist für den späteren Ligabetrieb
gedacht und spricht nach außen dasselbe `/api/state`-Dokument wie ein
Board-Manager, damit der bestehende Dart-Counter pollen kann.

Standardport ist **3181**, damit Autodarts auf 3180 unberührt bleibt.

## Simulation starten

Ohne Kameras, für Oberfläche und API:

```bash
cd board
python3 -m pip install --user fastapi uvicorn pytest httpx
python3 -m scheibe --sim --host 0.0.0.0 --port 3181
```

Operator-Seite: [http://127.0.0.1:3181/](http://127.0.0.1:3181/)

Im Simulationsmodus setzt du Darts über die großen Tasten (T20, D20, S20, Bull,
DBull, Miss) oder per API:

```bash
curl -X POST http://127.0.0.1:3181/api/sim/dart -H 'Content-Type: application/json' -d '{"name":"T20"}'
curl -X POST http://127.0.0.1:3181/api/review/confirm
curl http://127.0.0.1:3181/api/state
```

## Späterer Live-Start

Wenn Kameramodule, Kalibrierung und Erkennung eingebunden sind:

```bash
cd board
python3 -m scheibe --live --host 0.0.0.0 --port 3181
```

`--auto-accept` nimmt nur **sichere** Treffer automatisch an. Unsichere Scores
bleiben immer in der Prüfung. Für die Liga bleibt Auto-Accept aus.

## Liga-Ablauf

1. Ein Dart erscheint als Vorschlag. Status: **pruefen**.
2. Der Schreiber bestätigt, korrigiert oder verwirft. Erst dann zählt der Dart.
3. Höchstens drei angenommene Darts pro Aufnahme.
4. **Takeout** beendet die Aufnahme. `/api/state` meldet `Takeout` und `throws: []`.
5. Jeder angenommene oder korrigierte Dart steht im Journal
   (`board/data/journal.jsonl`) mit Zeit, Vorschlag, Endstand, Konfidenz,
   Kamerazahl und ob ein Mensch korrigiert hat.

Nützliche Endpunkte: `/api/health`, `/api/board`, `/api/state`, `/api/journal`,
`/api/review/confirm`, `/api/review/correct`, `/api/review/void`.

## Tests

```bash
cd board
python3 -m pytest tests/test_service.py
```
