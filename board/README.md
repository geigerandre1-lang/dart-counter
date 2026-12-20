# Scheibe — Kamera-Scorer

Lokaler Dienst für die eigene Dart-Erkennung mit drei Kameras. Der bestehende Dart-Counter bleibt die Spielanzeige. Scheibe liefert nur bestätigte Treffer.

Hardware, für die der Dienst gebaut ist:

- Raspberry Pi 500+ oder vergleichbar
- 3× OV9732, 1280×720, MJPEG
- 270°-Ringlicht
- gespeister USB-Hub

Standardport ist **3181**, damit ein vorhandener Board-Manager auf 3180 unberührt bleibt.

## Simulation

Ohne Kameras, für Oberfläche und API:

```bash
cd board
python3 -m pip install -r requirements.txt
python3 -m scheibe --sim --host 0.0.0.0 --port 3181
```

Operator-Seite: [http://127.0.0.1:3181/](http://127.0.0.1:3181/)

## Live am Pi

```bash
cd board
python3 -m pip install -r requirements.txt
sh scripts/check-cameras.sh
python3 -m scheibe --live --host 0.0.0.0 --port 3181
```

Kameras festlegen, falls die Reihenfolge sonst springt:

```bash
export SCHEIBE_CAMERAS=/dev/v4l/by-path/…-video-index0,/dev/v4l/by-path/…-video-index0,/dev/v4l/by-path/…-video-index0
```

Auf der Operator-Seite jede Kamera kalibrieren: zuerst Bull tippen, dann die äußere Double-Kante der 20. Gespeichert wird unter `board/data/calibration/`.

Wenn die dritte Kamera nicht startet, reserviert der Linux-Kameratreiber oft zu viel USB-Bandbreite für MJPEG. Dann hilft ein gespeister USB-3-Hub und, falls nötig, ein UVC-Payload-Cap. Die Kameras selbst müssen MJPEG liefern, nicht YUYV.

## Liga-Ablauf

1. Ein Dart erscheint als Vorschlag. Status: **pruefen**.
2. Der Schreiber bestätigt, korrigiert oder verwirft. Erst dann steht der Dart in `/api/state`.
3. Ein Treffer nahe am Draht oder mit nur einer Kamera bleibt unsicher und wird nicht automatisch übernommen.
4. Höchstens drei angenommene Darts pro Aufnahme.
5. Takeout beendet die Aufnahme. `/api/state` meldet `Takeout` und `throws: []`.
6. Journal: `board/data/journal.jsonl`. Kamerabilder eines Vorschlags liegen unter `board/data/throws/`.

`--auto-accept` nimmt nur sichere Treffer automatisch an. Für die Liga bleibt Auto-Accept aus.

Im Dart-Counter kann die Board-Manager-URL auf `http://127.0.0.1:3181` zeigen, sobald die Anlage kalibriert ist und die Prüfung sitzt. Die Darteingabe bleibt die Korrektur.

Die Erkennung ist mit synthetischen Kamerabildern geprüft. Die Trefferquote auf der echten Scheibe muss vor dem Ligabetrieb mit geworfenen Darts gemessen werden.

## Tests

```bash
cd board
python3 -m pytest -q
```
