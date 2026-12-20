"""Live camera loop: settle, detect, fuse, and propose one dart at a time.

The runtime never writes a league score by itself. It proposes a dart to
``BoardService``. Uncertain tips and refused fusions stay pending until a
person confirms, corrects, or voids them.
"""

from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Any, Protocol

import cv2
import numpy as np

from scheibe.calibration import (
    Calibration,
    calibrate_from_bull_and_twenty,
    image_to_board,
    is_acceptable_for_play,
    load_calibration,
    save_calibration,
)
from scheibe.cameras import CameraCapture, CameraError, env_camera_ids, list_cameras
from scheibe.detect import classify_change, diff_mask, find_dart_axis, looks_like_empty
from scheibe.fusion import fuse_tips, intersect_lines
from scheibe.scoring import score_point
from scheibe.service import BoardService, make_score

BOARD_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CALIB_DIR = BOARD_ROOT / "data" / "calibration"
DEFAULT_EVIDENCE_DIR = BOARD_ROOT / "data" / "throws"

# Changed-pixel fraction that counts as motion. A dart is thin, so a
# whole-frame mean stays small even when the dart is clearly new.
MOTION_FRACTION = 0.0002
# Consecutive stable frames before a scene is judged.
STABLE_FRAMES = 3
# Extra millimetres added to the fusion residual for the wire band.
BASE_UNCERTAINTY_MM = 1.2


class FrameSource(Protocol):
    def read(self) -> np.ndarray: ...

    def release(self) -> None: ...


class ArrayCamera:
    """Test double that returns the latest assigned frame."""

    def __init__(self, frame: np.ndarray) -> None:
        self.frame = frame

    def read(self) -> np.ndarray:
        return self.frame.copy()

    def release(self) -> None:
        return None


class LiveRuntime:
    def __init__(
        self,
        service: BoardService,
        cameras: list[FrameSource],
        calibrations: list[Calibration | None] | None = None,
        *,
        calib_dir: str | Path = DEFAULT_CALIB_DIR,
        evidence_dir: str | Path = DEFAULT_EVIDENCE_DIR,
    ) -> None:
        if len(cameras) != 3:
            raise ValueError("Scheibe braucht genau drei Kameras")
        self.service = service
        self.cameras = cameras
        self.calib_dir = Path(calib_dir)
        self.evidence_dir = Path(evidence_dir)
        self.calibrations: list[Calibration | None] = list(calibrations or [None, None, None])
        if len(self.calibrations) != 3:
            raise ValueError("Kalibrierung braucht drei Einträge")
        self._lock = threading.RLock()
        self._frames: list[np.ndarray | None] = [None, None, None]
        self._previous: list[np.ndarray | None] = [None, None, None]
        self._reference: list[np.ndarray | None] = [None, None, None]
        self._empty: list[np.ndarray | None] = [None, None, None]
        self._stable = 0
        self._saw_motion = False
        self._saw_hand = False
        self._armed = True
        self.last_proposal: dict[str, Any] | None = None
        self.last_error: str | None = None
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.service.runtime = self

    @classmethod
    def open_live(cls, service: BoardService, calib_dir: str | Path = DEFAULT_CALIB_DIR) -> LiveRuntime:
        ids = env_camera_ids()
        if len(ids) != 3:
            listed = list_cameras()
            ids = [str(item["path"]) for item in listed[:3]]
        if len(ids) != 3:
            raise CameraError(
                "Drei Kameras nötig. SCHEIBE_CAMERAS=pfad0,pfad1,pfad2 setzen "
                "oder drei USB-Kameras anschließen."
            )
        cameras: list[FrameSource] = [CameraCapture(device) for device in ids]
        runtime = cls(service, cameras, calib_dir=calib_dir)
        runtime.load_saved_calibrations()
        return runtime

    def load_saved_calibrations(self) -> None:
        self.calib_dir.mkdir(parents=True, exist_ok=True)
        loaded: list[Calibration | None] = []
        for index in range(3):
            path = self.calib_dir / f"cam{index}.json"
            loaded.append(load_calibration(path) if path.exists() else None)
        self.calibrations = loaded

    def calibrated(self) -> bool:
        return all(item is not None and is_acceptable_for_play(item) for item in self.calibrations)

    def camera_count(self) -> int:
        return sum(1 for frame in self._frames if frame is not None)

    def latest_jpeg(self, index: int) -> bytes | None:
        with self._lock:
            if index < 0 or index > 2 or self._frames[index] is None:
                return None
            frame = self._frames[index]
        ok, encoded = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
        if not ok:
            return None
        return encoded.tobytes()

    def calibrate_camera(
        self,
        index: int,
        bull: tuple[float, float],
        twenty: tuple[float, float],
    ) -> dict[str, Any]:
        if index < 0 or index > 2:
            raise ValueError("Kamera muss 0, 1 oder 2 sein")
        frame = self.cameras[index].read()
        height, width = frame.shape[:2]
        calib = calibrate_from_bull_and_twenty(
            bull,
            twenty,
            (width, height),
            image=frame,
        )
        path = self.calib_dir / f"cam{index}.json"
        save_calibration(calib, path)
        with self._lock:
            self.calibrations[index] = calib
            self._frames[index] = frame
        return {
            "camera": index,
            "quality": calib.quality,
            "acceptable": is_acceptable_for_play(calib),
            "path": str(path),
        }

    def start(self) -> None:
        if self._thread is not None:
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="scheibe-live", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None
        for camera in self.cameras:
            camera.release()

    def note_decision(self, action: str) -> None:
        """Called after confirm, correct, void, or takeout."""
        with self._lock:
            frames = [None if frame is None else frame.copy() for frame in self._frames]
        if any(frame is None for frame in frames):
            return
        if action == "takeout":
            self._empty = frames
            self._reference = [frame.copy() for frame in frames]
        else:
            # The dart stays in the board, so the next dart is a new difference.
            self._reference = frames
        self._armed = True
        self._saw_motion = False
        self._stable = 0

    def step(self) -> dict[str, Any] | None:
        frames = [camera.read() for camera in self.cameras]
        with self._lock:
            self._frames = frames

        if self._reference[0] is None:
            self._reference = [frame.copy() for frame in frames]
            self._empty = [frame.copy() for frame in frames]
            self._previous = [frame.copy() for frame in frames]
            return None

        motion = max(_motion_fraction(prev, cur) for prev, cur in zip(self._previous, frames))
        self._previous = [frame.copy() for frame in frames]
        if motion >= MOTION_FRACTION:
            self._saw_motion = True
            self._stable = 0
            if any(
                classify_change(diff_mask(ref, cur)) == "hand"
                for ref, cur in zip(self._reference, frames)
                if ref is not None
            ):
                self._saw_hand = True
            return None

        self._stable += 1
        if self._stable < STABLE_FRAMES or not self._saw_motion:
            return None
        if self.service.pending is not None or not self._armed:
            return None

        self._saw_motion = False
        self._stable = 0
        return self._judge(frames)

    def _judge(self, frames: list[np.ndarray]) -> dict[str, Any] | None:
        empty_hits = 0
        if all(ref is not None for ref in self._empty):
            empty_hits = sum(
                1
                for ref, frame in zip(self._empty, frames)
                if ref is not None and looks_like_empty(ref, frame)
            )
        if self._saw_hand and empty_hits >= 2:
            self._saw_hand = False
            self.service.takeout()
            self._empty = [frame.copy() for frame in frames]
            self._reference = [frame.copy() for frame in frames]
            self._armed = True
            return {"event": "takeout"}

        if not self.calibrated():
            self.last_error = "Kalibrierung fehlt oder ist zu ungenau"
            self.service.remember_error(self.last_error)
            return None

        tips = []
        lines = []
        confidences = []
        for index, frame in enumerate(frames):
            reference = self._reference[index]
            calib = self.calibrations[index]
            if reference is None or calib is None:
                continue
            observation = find_dart_axis(reference, frame, calib)
            if observation is None:
                continue
            # The tip sits in the board plane. The shaft does not, so the
            # board point comes from the tip pixel, not from the whole axis.
            tips.append(image_to_board(calib, observation.tip_pixel[0], observation.tip_pixel[1]))
            if observation.board_line is not None:
                lines.append(observation.board_line)
            confidences.append(observation.confidence)

        fused = fuse_tips(tips)
        if not fused.ok and len(lines) >= 2:
            fused = intersect_lines(lines)
        if fused.point is None:
            self.last_error = fused.reason
            self.service.remember_error(fused.reason)
            self._armed = False
            return {"event": "refused", "reason": fused.reason}

        uncertainty = BASE_UNCERTAINTY_MM + (0.0 if not np.isfinite(fused.residual_mm) else fused.residual_mm)
        scored = score_point(fused.point[0], fused.point[1], uncertainty_mm=uncertainty)
        uncertain = (not fused.ok) or scored.uncertain or fused.used_count < 2
        score = make_score(scored.segment, scored.multiplier)
        confidence = float(sum(confidences) / len(confidences)) if confidences else 0.0
        evidence = self._save_evidence(frames, score["name"])
        self.last_proposal = {
            "score": score,
            "x_mm": scored.x_mm,
            "y_mm": scored.y_mm,
            "uncertain": uncertain,
            "residual_mm": fused.residual_mm,
            "cameras": fused.used_count,
            "evidence": evidence,
            "reason": fused.reason,
        }
        # Disarm before proposing so an auto-accept can re-arm on the new reference.
        self._armed = False
        self.service.propose_dart(
            score,
            confidence=confidence,
            cameras=fused.used_count,
            uncertain=uncertain,
            source="live",
        )
        self.last_error = None
        return self.last_proposal

    def _save_evidence(self, frames: list[np.ndarray], name: str) -> str:
        stamp = time.strftime("%Y%m%d-%H%M%S")
        folder = self.evidence_dir / f"{stamp}-{name}"
        folder.mkdir(parents=True, exist_ok=True)
        for index, frame in enumerate(frames):
            cv2.imwrite(str(folder / f"cam{index}.jpg"), frame)
        return str(folder)

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                self.step()
            except Exception as exc:  # noqa: BLE001 — keep the board alive
                self.last_error = str(exc)
                self.service.remember_error(str(exc))
            time.sleep(0.03)


def _motion_fraction(previous: np.ndarray | None, current: np.ndarray) -> float:
    if previous is None:
        return 0.0
    mask = diff_mask(previous, current)
    return float(cv2.countNonZero(mask)) / float(mask.size)
