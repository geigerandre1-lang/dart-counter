"""Append-only JSONL-Journal für angenommene und korrigierte Darts."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class Journal:
    """Schreibt jede relevante Entscheidung als eine JSON-Zeile.

    Die Datei wird nur angehängt, nie überschrieben. Leser bekommen die
    letzten N Einträge in chronologischer Reihenfolge (älteste zuerst).
    """

    def __init__(self, path: str | os.PathLike[str]) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            self.path.touch()

    def append(self, entry: dict[str, Any]) -> dict[str, Any]:
        record = dict(entry)
        record.setdefault("time", utc_now_iso())
        line = json.dumps(record, ensure_ascii=False, separators=(",", ":"))
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")
            fh.flush()
            os.fsync(fh.fileno())
        return record

    def last(self, n: int = 50) -> list[dict[str, Any]]:
        if n <= 0:
            return []
        if not self.path.exists():
            return []
        entries: list[dict[str, Any]] = []
        with self.path.open("r", encoding="utf-8") as fh:
            for raw in fh:
                text = raw.strip()
                if not text:
                    continue
                try:
                    item = json.loads(text)
                except json.JSONDecodeError:
                    continue
                if isinstance(item, dict):
                    entries.append(item)
        return entries[-n:]
