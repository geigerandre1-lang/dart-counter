"""Besuchs-Zustandsmaschine für den Scheibe-Scorer.

Kamera-Module (detect, fusion, cameras, …) werden nur bei Bedarf importiert,
damit der Simulationsmodus und die Tests ohne diese Dateien laufen.
"""

from __future__ import annotations

import re
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from scheibe.journal import Journal, utc_now_iso

STATUS_READY = "bereit"
STATUS_HIT = "treffer"
STATUS_REVIEW = "pruefen"
STATUS_TAKEOUT = "ziehen"

VISIT_CAP = 3
BOARD_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_JOURNAL_PATH = BOARD_ROOT / "data" / "journal.jsonl"

_NAME_RE = re.compile(
    r"^(?:(?P<prefix>S|D|T|SINGLE|DOUBLE|TRIPLE)?\s*(?P<num>\d{1,2})|"
    r"(?P<bull>BULL|SBULL|SB|25)|"
    r"(?P<dbull>DBULL|DB|BULLSEYE|50)|"
    r"(?P<miss>MISS|OUTSIDE|OUT|0))$",
    re.IGNORECASE,
)


class ServiceError(Exception):
    """Fachlicher Fehler, der als HTTP 409/400 zurückgegeben wird."""

    def __init__(self, message: str, status_code: int = 409) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def bed_for(segment: int, multiplier: int) -> str:
    if segment == 0:
        return "Miss"
    if segment == 25:
        return "Double" if multiplier >= 2 else "Single"
    if multiplier == 3:
        return "Triple"
    if multiplier == 2:
        return "Double"
    return "Single"


def dart_name(segment: int, multiplier: int) -> str:
    if segment == 0:
        return "Miss"
    if segment == 25:
        return "DBull" if multiplier >= 2 else "Bull"
    if multiplier == 3:
        return f"T{segment}"
    if multiplier == 2:
        return f"D{segment}"
    return f"S{segment}"


def make_score(segment: int, multiplier: int) -> dict[str, Any]:
    if segment == 0:
        segment, multiplier = 0, 1
    elif segment == 25:
        multiplier = 2 if multiplier >= 2 else 1
    elif segment == 50:
        segment, multiplier = 25, 2
    if segment not in (0, 25) and not (1 <= segment <= 20):
        raise ServiceError(f"Ungültiges Segment: {segment}", 400)
    if segment not in (0, 25) and multiplier not in (1, 2, 3):
        raise ServiceError(f"Ungültiger Multiplikator: {multiplier}", 400)
    if segment == 25 and multiplier not in (1, 2):
        raise ServiceError(f"Ungültiger Bull-Multiplikator: {multiplier}", 400)
    return {
        "name": dart_name(segment, multiplier),
        "number": segment,
        "multiplier": multiplier,
        "bed": bed_for(segment, multiplier),
    }


def parse_dart_payload(payload: dict[str, Any] | None) -> dict[str, Any]:
    data = payload or {}
    name = data.get("name")
    if name:
        return parse_dart_name(str(name))
    if "segment" in data or "number" in data:
        segment = int(data.get("segment", data.get("number")))
        multiplier = int(data.get("multiplier", 1) or 1)
        if segment == 25 and str(data.get("bed", "")).lower().startswith("double"):
            multiplier = 2
        return make_score(segment, multiplier)
    raise ServiceError("Dart braucht name oder segment/multiplier", 400)


def parse_dart_name(name: str) -> dict[str, Any]:
    raw = name.strip()
    compact = re.sub(r"\s+", "", raw)
    match = _NAME_RE.match(compact)
    if not match:
        raise ServiceError(f"Unbekannter Dart-Name: {name}", 400)
    if match.group("miss"):
        return make_score(0, 1)
    if match.group("dbull"):
        return make_score(25, 2)
    if match.group("bull"):
        return make_score(25, 1)
    segment = int(match.group("num"))
    prefix = (match.group("prefix") or "S").upper()
    if prefix in ("TRIPLE", "T"):
        multiplier = 3
    elif prefix in ("DOUBLE", "D"):
        multiplier = 2
    else:
        multiplier = 1
    if segment == 25:
        return make_score(25, 2 if multiplier >= 2 else 1)
    if segment == 50:
        return make_score(25, 2)
    if segment == 0:
        return make_score(0, 1)
    return make_score(segment, multiplier)


def _lazy_live_modules() -> dict[str, Any]:
    """Importiert optionale Live-Module erst beim Zugriff."""
    modules: dict[str, Any] = {}
    for name in (
        "cameras",
        "calibration",
        "detect",
        "fusion",
        "geometry",
        "scoring",
        "synth",
    ):
        try:
            modules[name] = __import__(f"scheibe.{name}", fromlist=[name])
        except ImportError:
            modules[name] = None
    return modules


@dataclass
class PendingDart:
    proposed: dict[str, Any]
    confidence: float
    cameras: int
    uncertain: bool
    source: str
    time: str = field(default_factory=utc_now_iso)

    def as_dict(self) -> dict[str, Any]:
        return {
            "proposed": dict(self.proposed),
            "confidence": self.confidence,
            "cameras": self.cameras,
            "uncertain": self.uncertain,
            "source": self.source,
            "time": self.time,
        }


@dataclass
class AcceptedDart:
    score: dict[str, Any]
    proposed: dict[str, Any]
    confidence: float
    cameras: int
    corrected: bool
    time: str

    def as_throw(self) -> dict[str, Any]:
        return dict(self.score)


class BoardService:
    """Hält Besuch, Prüfung und Journal. Threadsicher für FastAPI."""

    def __init__(
        self,
        mode: str = "sim",
        journal_path: str | Path | None = None,
        auto_accept: bool = False,
    ) -> None:
        if mode not in ("sim", "live"):
            raise ValueError("mode muss 'sim' oder 'live' sein")
        self.mode = mode
        self.auto_accept = bool(auto_accept)
        self.journal = Journal(journal_path or DEFAULT_JOURNAL_PATH)
        self._lock = threading.RLock()
        self.visit: list[AcceptedDart] = []
        self.pending: PendingDart | None = None
        self.status = STATUS_READY
        self.last_error: str | None = None
        self.takeout_active = False
        self.connected = True
        self.runtime: Any = None

    def health(self) -> dict[str, Any]:
        cameras, calibrated = self._camera_status()
        return {
            "ok": True,
            "mode": self.mode,
            "cameras": cameras,
            "calibrated": calibrated,
        }

    def _camera_status(self) -> tuple[int, bool]:
        if self.runtime is not None:
            return int(self.runtime.camera_count()), bool(self.runtime.calibrated())
        if self.mode == "sim":
            return 0, True
        live = _lazy_live_modules()
        cameras_mod = live.get("cameras")
        calib_mod = live.get("calibration")
        camera_count = 0
        calibrated = False
        if cameras_mod is not None:
            counter = getattr(cameras_mod, "camera_count", None) or getattr(
                cameras_mod, "count", None
            )
            if callable(counter):
                try:
                    camera_count = int(counter())
                except Exception:
                    camera_count = 0
            elif hasattr(cameras_mod, "CAMERAS"):
                try:
                    camera_count = len(cameras_mod.CAMERAS)
                except Exception:
                    camera_count = 0
        if calib_mod is not None:
            checker = getattr(calib_mod, "is_calibrated", None) or getattr(
                calib_mod, "calibrated", None
            )
            if callable(checker):
                try:
                    calibrated = bool(checker())
                except Exception:
                    calibrated = False
            elif isinstance(checker, bool):
                calibrated = checker
        return camera_count, calibrated

    def board_state(self) -> dict[str, Any]:
        with self._lock:
            return {
                "visit": [d.as_throw() for d in self.visit],
                "throws": [d.as_throw() for d in self.visit],
                "pending": None if self.pending is None else self.pending.as_dict(),
                "status": self.status,
                "last_error": self.last_error,
                "auto_accept": self.auto_accept,
                "mode": self.mode,
                "visit_count": len(self.visit),
                "visit_cap": VISIT_CAP,
            }

    def autodarts_state(self) -> dict[str, Any]:
        """Kompaktes Dokument für den bestehenden Dart-Counter."""
        with self._lock:
            if self.takeout_active or self.status == STATUS_TAKEOUT:
                return {
                    "event": "Takeout",
                    "status": "Takeout",
                    "throws": [],
                    "connected": self.connected,
                    "source": "scheibe",
                }
            return {
                "event": "Throw",
                "status": "Throw",
                "throws": [d.as_throw() for d in self.visit],
                "connected": self.connected,
                "source": "scheibe",
            }

    def journal_entries(self, n: int = 50) -> list[dict[str, Any]]:
        return self.journal.last(n)

    def set_auto_accept(self, value: bool) -> dict[str, Any]:
        with self._lock:
            self.auto_accept = bool(value)
            self.last_error = None
            return self.board_state()

    def sim_dart(
        self,
        payload: dict[str, Any] | None = None,
        *,
        uncertain: bool | None = None,
        confidence: float | None = None,
    ) -> dict[str, Any]:
        if self.mode != "sim":
            raise ServiceError("Simulation nur im sim-Modus", 409)
        data = dict(payload or {})
        score = parse_dart_payload(data)
        flag = data.get("uncertain") if uncertain is None else uncertain
        is_uncertain = bool(flag)
        conf = data.get("confidence") if confidence is None else confidence
        if conf is None:
            conf = 0.42 if is_uncertain else 0.99
        cameras = int(data.get("cameras", 0) or 0)
        return self.propose_dart(
            score,
            confidence=float(conf),
            cameras=cameras,
            uncertain=is_uncertain,
            source="sim",
        )

    def propose_dart(
        self,
        score: dict[str, Any],
        *,
        confidence: float,
        cameras: int,
        uncertain: bool,
        source: str,
    ) -> dict[str, Any]:
        with self._lock:
            if self.pending is not None:
                raise ServiceError("Es liegt bereits ein Dart zur Prüfung", 409)
            if self.takeout_active or self.status == STATUS_TAKEOUT:
                self._begin_new_visit_locked()
            if len(self.visit) >= VISIT_CAP:
                raise ServiceError("Aufnahme voll: höchstens drei Darts", 409)

            pending = PendingDart(
                proposed=dict(score),
                confidence=float(confidence),
                cameras=int(cameras),
                uncertain=bool(uncertain),
                source=source,
            )
            must_review = pending.uncertain or not self.auto_accept
            if must_review:
                self.pending = pending
                self.status = STATUS_REVIEW
                self.last_error = None
                return self.board_state()
            self._accept_locked(pending, final=pending.proposed, corrected=False)
            state = self.board_state()
        self._notify_runtime("accept")
        return state

    def confirm(self) -> dict[str, Any]:
        with self._lock:
            pending = self._require_pending_locked()
            self._accept_locked(pending, final=pending.proposed, corrected=False)
            state = self.board_state()
        self._notify_runtime("accept")
        return state

    def correct(self, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        with self._lock:
            score = parse_dart_payload(payload)
            if self.pending is not None:
                pending = self.pending
                self._accept_locked(pending, final=score, corrected=True)
                state = self.board_state()
            else:
                state = None
        if state is not None:
            self._notify_runtime("correct")
            return state
        with self._lock:
            if not self.visit:
                raise ServiceError("Kein Dart zum Korrigieren", 409)
            last = self.visit[-1]
            last.score = dict(score)
            last.corrected = True
            last.time = utc_now_iso()
            self.status = STATUS_HIT
            self.last_error = None
            self._write_journal_locked(
                proposed=last.proposed,
                final=last.score,
                confidence=last.confidence,
                cameras=last.cameras,
                corrected=True,
                action="correct",
            )
            state = self.board_state()
        self._notify_runtime("correct")
        return state

    def void_last(self) -> dict[str, Any]:
        with self._lock:
            if self.pending is not None:
                pending = self.pending
                self.pending = None
                self._write_journal_locked(
                    proposed=pending.proposed,
                    final=None,
                    confidence=pending.confidence,
                    cameras=pending.cameras,
                    corrected=False,
                    action="void",
                )
                self.status = STATUS_HIT if self.visit else STATUS_READY
                if self.takeout_active:
                    self.status = STATUS_TAKEOUT
                self.last_error = None
                state = self.board_state()
            else:
                state = None
        if state is not None:
            self._notify_runtime("void")
            return state
        with self._lock:
            if not self.visit:
                raise ServiceError("Kein Dart zum Verwerfen", 409)
            removed = self.visit.pop()
            self._write_journal_locked(
                proposed=removed.proposed,
                final=removed.score,
                confidence=removed.confidence,
                cameras=removed.cameras,
                corrected=removed.corrected,
                action="void",
            )
            self.status = STATUS_HIT if self.visit else STATUS_READY
            self.last_error = None
            state = self.board_state()
        self._notify_runtime("void")
        return state

    def takeout(self) -> dict[str, Any]:
        with self._lock:
            if self.pending is not None:
                pending = self.pending
                self.pending = None
                self._write_journal_locked(
                    proposed=pending.proposed,
                    final=None,
                    confidence=pending.confidence,
                    cameras=pending.cameras,
                    corrected=False,
                    action="void",
                )
            self.visit = []
            self.takeout_active = True
            self.status = STATUS_TAKEOUT
            self.last_error = None
            self._write_journal_locked(
                proposed=None,
                final=None,
                confidence=None,
                cameras=0,
                corrected=False,
                action="takeout",
            )
            state = self.board_state()
        self._notify_runtime("takeout")
        return state

    def reset(self) -> dict[str, Any]:
        with self._lock:
            self.pending = None
            self.visit = []
            self.takeout_active = False
            self.status = STATUS_READY
            self.last_error = None
            return self.board_state()

    def sim_takeout(self) -> dict[str, Any]:
        if self.mode != "sim":
            raise ServiceError("Simulation nur im sim-Modus", 409)
        return self.takeout()

    def _begin_new_visit_locked(self) -> None:
        self.visit = []
        self.takeout_active = False
        self.status = STATUS_READY

    def _require_pending_locked(self) -> PendingDart:
        if self.pending is None:
            raise ServiceError("Kein Dart zur Prüfung", 409)
        return self.pending

    def _accept_locked(
        self,
        pending: PendingDart,
        *,
        final: dict[str, Any],
        corrected: bool,
    ) -> None:
        if len(self.visit) >= VISIT_CAP:
            raise ServiceError("Aufnahme voll: höchstens drei Darts", 409)
        accepted = AcceptedDart(
            score=dict(final),
            proposed=dict(pending.proposed),
            confidence=pending.confidence,
            cameras=pending.cameras,
            corrected=corrected,
            time=utc_now_iso(),
        )
        self.visit.append(accepted)
        self.pending = None
        self.takeout_active = False
        self.status = STATUS_HIT
        self.last_error = None
        self._write_journal_locked(
            proposed=accepted.proposed,
            final=accepted.score,
            confidence=accepted.confidence,
            cameras=accepted.cameras,
            corrected=corrected,
            action="correct" if corrected else "accept",
        )

    def _write_journal_locked(
        self,
        *,
        proposed: dict[str, Any] | None,
        final: dict[str, Any] | None,
        confidence: float | None,
        cameras: int,
        corrected: bool,
        action: str,
    ) -> None:
        self.journal.append(
            {
                "time": utc_now_iso(),
                "proposed": proposed,
                "final": final,
                "proposed_score": None if proposed is None else proposed.get("name"),
                "final_score": None if final is None else final.get("name"),
                "confidence": confidence,
                "cameras": cameras,
                "camera_count": cameras,
                "corrected": corrected,
                "human_corrected": corrected,
                "action": action,
            }
        )

    def remember_error(self, message: str) -> None:
        with self._lock:
            self.last_error = message

    def _notify_runtime(self, action: str) -> None:
        runtime = self.runtime
        if runtime is None:
            return
        notify = getattr(runtime, "note_decision", None)
        if callable(notify):
            notify(action)
