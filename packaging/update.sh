#!/bin/sh
# Aktualisiert die portable Pi-App aus einer Zip/.tar.gz.
# Einstellungen, Offline-Spielstand und Statistik liegen NICHT im Programmordner,
# sondern unter ~/.config/ (Electron userData) und bleiben erhalten.
#
# Einmalig auf den Pi legen (diese Datei, z. B. nach ~/update-steeldart-counter.sh).
# Neue Zip nach ~/Downloads kopieren, App schließen, dann:
#   ~/update-steeldart-counter.sh
#
# Optional: Pfad zur Zip angeben, oder --start nach dem Update starten.
set -eu

INSTALL_DIR="${STEELDART_INSTALL:-$HOME/steeldart-counter}"
START_AFTER=0
ARCHIVE=""

usage() {
  echo "Aufruf: update.sh [--start] [archiv.zip|.tar.gz]" >&2
  echo "  Ohne Archiv: neueste passende Zip in ~/Downloads, ~/Desktop oder /tmp" >&2
  echo "  --start     nach dem Tausch starten (braucht DISPLAY, z. B. am Pi-Desktop)" >&2
  echo "  STEELDART_INSTALL  Zielordner (Standard: ~/steeldart-counter)" >&2
  exit 1
}

for arg in "$@"; do
  case "$arg" in
    -h|--help) usage ;;
    --start) START_AFTER=1 ;;
    --) shift; break ;;
    -*)
      echo "Unbekanntes Argument: $arg" >&2
      usage
      ;;
    *)
      if [ -n "$ARCHIVE" ]; then
        echo "Nur ein Archiv angeben." >&2
        usage
      fi
      ARCHIVE=$arg
      ;;
  esac
done

machine=$(uname -m)
case "$machine" in
  aarch64|arm64) ARCH_TAG=linux-arm64 ;;
  armv7l|armv6l|armhf) ARCH_TAG=linux-armv7l ;;
  *)
    echo "Unbekannte CPU ($machine). Archiv per Argument angeben." >&2
    [ -n "$ARCHIVE" ] || exit 1
    ARCH_TAG=""
    ;;
esac

# Wenn dieses Skript im Zielordner liegt, aus /tmp weiterlaufen —
# sonst fehlt die Datei, sobald der Ordner ersetzt wird.
SCRIPT_DIR=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
SCRIPT_BASE=$(basename "$0")
SCRIPT="$SCRIPT_DIR/$SCRIPT_BASE"
case "$SCRIPT_DIR" in
  "$INSTALL_DIR"|"$INSTALL_DIR"/*)
    copied=$(mktemp /tmp/steeldart-update.XXXXXX)
    cp "$SCRIPT" "$copied"
    chmod +x "$copied"
    exec /bin/sh "$copied" "$@"
    ;;
esac

pick_newest() {
  newest=""
  newest_t=0
  for f in "$@"; do
    [ -f "$f" ] || continue
    t=$(stat -c %Y "$f" 2>/dev/null) || continue
    if [ "$t" -ge "$newest_t" ]; then
      newest=$f
      newest_t=$t
    fi
  done
  [ -n "$newest" ] && printf '%s\n' "$newest"
}

if [ -z "$ARCHIVE" ]; then
  if [ -z "$ARCH_TAG" ]; then
    echo "Kein Archiv angegeben." >&2
    exit 1
  fi
  found=""
  for dir in "$HOME/Downloads" "$HOME/Desktop" /tmp "$PWD"; do
    [ -d "$dir" ] || continue
    for f in \
      "$dir"/steeldart-counter-*-"$ARCH_TAG".zip \
      "$dir"/steeldart-counter-*-"$ARCH_TAG".tar.gz
    do
      [ -f "$f" ] || continue
      found="$found $f"
    done
  done
  # shellcheck disable=SC2086
  ARCHIVE=$(pick_newest $found || true)
  if [ -z "$ARCHIVE" ]; then
    echo "Keine Zip für $ARCH_TAG gefunden." >&2
    echo "Lege z. B. steeldart-counter-*-$ARCH_TAG.zip nach ~/Downloads" >&2
    echo "oder: $SCRIPT_BASE /pfad/zur/datei.zip" >&2
    exit 1
  fi
fi

if [ ! -f "$ARCHIVE" ]; then
  echo "Datei nicht gefunden: $ARCHIVE" >&2
  exit 1
fi

if [ -n "$ARCH_TAG" ]; then
  case "$ARCHIVE" in
    *"$ARCH_TAG"*) ;;
    *)
      echo "Hinweis: Dateiname passt nicht zu dieser CPU ($ARCH_TAG): $ARCHIVE" >&2
      echo "Falsche Zip (32/64-Bit) startet auf dem Pi oft mit „No such file or directory“." >&2
      ;;
  esac
fi

WORKDIR=$(mktemp -d /tmp/steeldart-unpack.XXXXXX)
cleanup() {
  rm -rf "$WORKDIR"
}
trap cleanup EXIT INT TERM

echo "Archiv: $ARCHIVE"
echo "Ziel:   $INSTALL_DIR"

case "$ARCHIVE" in
  *.tar.gz|*.tgz) tar -xzf "$ARCHIVE" -C "$WORKDIR" ;;
  *.zip) unzip -q "$ARCHIVE" -d "$WORKDIR" ;;
  *)
    echo "Nur .zip oder .tar.gz" >&2
    exit 1
    ;;
esac

BIN=$(find "$WORKDIR" -type f -name steeldart-counter | awk '{
  n = split($0, a, "/")
  if (n < min || min == 0) { min = n; best = $0 }
}
END { if (best != "") print best }')

if [ -z "$BIN" ] || [ ! -f "$BIN" ]; then
  echo "In der Zip fehlt die Datei steeldart-counter." >&2
  exit 1
fi

APP_ROOT=$(dirname "$BIN")

echo "App beenden …"
if [ -x "$INSTALL_DIR/steeldart-counter" ]; then
  pkill -f "$INSTALL_DIR/steeldart-counter" 2>/dev/null || true
fi
pkill -x steeldart-counter 2>/dev/null || true
sleep 1
if [ -x "$INSTALL_DIR/steeldart-counter" ]; then
  pkill -9 -f "$INSTALL_DIR/steeldart-counter" 2>/dev/null || true
fi
pkill -9 -x steeldart-counter 2>/dev/null || true
sleep 1

PREV="${INSTALL_DIR}.prev"
rm -rf "$PREV"
if [ -e "$INSTALL_DIR" ]; then
  mv "$INSTALL_DIR" "$PREV"
fi

restore_prev() {
  echo "Update fehlgeschlagen — vorherige Version zurücklegen." >&2
  rm -rf "$INSTALL_DIR"
  if [ -d "$PREV" ]; then
    mv "$PREV" "$INSTALL_DIR"
  fi
  exit 1
}

mkdir -p "$INSTALL_DIR"
if ! cp -a "$APP_ROOT"/. "$INSTALL_DIR"/; then
  restore_prev
fi

if [ ! -f "$INSTALL_DIR/start.sh" ] && [ -f "$PREV/start.sh" ]; then
  cp "$PREV/start.sh" "$INSTALL_DIR/start.sh"
fi

chmod +x "$INSTALL_DIR/steeldart-counter" 2>/dev/null || true
chmod +x "$INSTALL_DIR/start.sh" 2>/dev/null || true
chmod +x "$INSTALL_DIR/update.sh" 2>/dev/null || true

if [ ! -x "$INSTALL_DIR/steeldart-counter" ]; then
  restore_prev
fi

rm -rf "$PREV"

if [ ! -f "$INSTALL_DIR/update.sh" ]; then
  cp "$SCRIPT" "$INSTALL_DIR/update.sh"
fi
chmod +x "$INSTALL_DIR/update.sh" 2>/dev/null || true

HOME_COPY="$HOME/update-steeldart-counter.sh"
cp "$INSTALL_DIR/update.sh" "$HOME_COPY"
chmod +x "$HOME_COPY" 2>/dev/null || true

echo "Fertig. Einstellungen unter ~/.config bleiben unberührt."
echo "Nächstes Update: Zip nach Downloads, dann $HOME_COPY"

if [ "$START_AFTER" -eq 1 ]; then
  if [ -z "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ]; then
    echo "Kein DISPLAY — starte am Pi-Desktop oder: export DISPLAY=:0 && $INSTALL_DIR/start.sh" >&2
    exit 0
  fi
  echo "Starte App …"
  nohup "$INSTALL_DIR/start.sh" >/tmp/steeldart-counter.log 2>&1 &
else
  echo "Starten: $INSTALL_DIR/start.sh"
fi
