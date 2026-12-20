#!/bin/sh
# Prüft, ob drei OV9732 als MJPEG 1280x720 geöffnet werden können.
set -e
cd "$(dirname "$0")/.."
python3 - <<'PY'
from scheibe.cameras import CameraCapture, list_cameras

devices = list_cameras()
print(f"Gefundene Video-Geräte: {len(devices)}")
for item in devices:
    print(f"  {item['path']}")
if len(devices) < 3:
    raise SystemExit("Mindestens drei Kameras nötig.")

opened = []
try:
    for item in devices:
        try:
            cam = CameraCapture(item["path"])
        except Exception as exc:
            print(f"übersprungen {item['path']}: {exc}")
            continue
        frame = cam.read()
        print(f"ok {item['path']} {frame.shape[1]}x{frame.shape[0]}")
        opened.append(cam)
        if len(opened) == 3:
            break
finally:
    for cam in opened:
        cam.release()

if len(opened) < 3:
    raise SystemExit(
        "Weniger als drei Kameras liefern MJPEG. "
        "Gespeisten USB-Hub nutzen und prüfen, ob die dritte Kamera an der USB-Bandbreite scheitert."
    )
print("Drei Kameras liefern Bilder.")
PY
