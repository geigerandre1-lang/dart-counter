"""Start: python3 -m scheibe --sim --host 0.0.0.0 --port 3181"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Paketimport auch dann, wenn jemand die Datei direkt startet.
_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Scheibe Dartboard-Scorer")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--sim", action="store_true", help="Simulation ohne Kameras")
    mode.add_argument("--live", action="store_true", help="Drei USB-Kameras auswerten")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=3181)
    parser.add_argument(
        "--auto-accept",
        action="store_true",
        help="Sichere Treffer automatisch annehmen (Liga: aus lassen)",
    )
    parser.add_argument("--journal", default=None, help="Pfad zur journal.jsonl")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    mode = "live" if args.live else "sim"
    import uvicorn

    from scheibe.server import create_app

    app = create_app(
        mode=mode,
        auto_accept=args.auto_accept,
        journal_path=args.journal,
    )
    uvicorn.run(app, host=args.host, port=args.port, log_level="info")


if __name__ == "__main__":
    main()
