"""USB camera discovery and MJPEG capture for OV9732 boards.

Cameras are always opened as MJPEG 1280x720. Raw YUYV is never requested:
three uncompressed 720p streams would saturate USB 2.0.

Exposure, gain, and white balance are locked after open when the V4L2
driver exposes those controls. Missing devices raise immediately.
"""

from __future__ import annotations

import os
import threading
from pathlib import Path
from typing import Any

import cv2
import numpy as np

FRAME_WIDTH = 1280
FRAME_HEIGHT = 720
FRAME_FPS = 30
OPEN_TIMEOUT_S = 2.5
READ_TIMEOUT_S = 2.0

# V4L2 / OpenCV: 0.25 (or 1) selects manual exposure on many UVC drivers.
_V4L2_EXPOSURE_MANUAL = 1
_V4L2_EXPOSURE_MANUAL_ALT = 0.25


class CameraError(RuntimeError):
    """Raised when a camera cannot be listed, opened, or read."""


def mjpeg_fourcc() -> str:
    """Return the MJPEG pixel-format fourcc used for every capture."""
    return "MJPG"


def mjpeg_fourcc_code() -> int:
    """OpenCV integer fourcc for MJPG."""
    return int(cv2.VideoWriter_fourcc(*mjpeg_fourcc()))


def _fourcc_to_str(value: float) -> str:
    code = int(value)
    chars = [chr((code >> (8 * i)) & 0xFF) for i in range(4)]
    return "".join(chars)


def list_cameras() -> list[dict[str, Any]]:
    """List capture devices.

    Prefer stable ``/dev/v4l/by-path`` names (USB port) when that directory
    exists. Otherwise fall back to ``/dev/videoN`` indices that exist.
    """
    by_path = Path("/dev/v4l/by-path")
    devices: list[dict[str, Any]] = []
    if by_path.is_dir():
        for entry in sorted(by_path.iterdir()):
            name = entry.name
            # Capture nodes are video-index0; metadata nodes are index1.
            if "video-index0" not in name and not name.endswith("video-index0"):
                if "video" not in name:
                    continue
                if "index0" not in name:
                    continue
            resolved = entry.resolve()
            devices.append(
                {
                    "id": str(entry),
                    "path": str(entry),
                    "resolved": str(resolved),
                    "name": name,
                    "source": "by-path",
                }
            )
        if devices:
            return devices

    for index in range(16):
        node = Path(f"/dev/video{index}")
        if node.exists():
            devices.append(
                {
                    "id": index,
                    "path": str(node),
                    "resolved": str(node),
                    "name": node.name,
                    "source": "index",
                }
            )
    return devices


def _device_exists(device: str | int) -> bool:
    if isinstance(device, int):
        return Path(f"/dev/video{device}").exists()
    text = str(device)
    if text.isdigit():
        return Path(f"/dev/video{int(text)}").exists()
    return Path(text).exists()


def _opencv_source(device: str | int) -> str | int:
    if isinstance(device, int):
        return device
    text = str(device)
    if text.isdigit():
        return int(text)
    return text


def _run_with_timeout(fn, timeout_s: float, what: str):
    box: dict[str, Any] = {}

    def worker() -> None:
        try:
            box["value"] = fn()
        except Exception as exc:  # noqa: BLE001 — surface any backend error
            box["error"] = exc

    thread = threading.Thread(target=worker, daemon=True)
    thread.start()
    thread.join(timeout_s)
    if thread.is_alive():
        raise CameraError(f"{what} timed out after {timeout_s:.1f}s")
    if "error" in box:
        raise CameraError(f"{what} failed: {box['error']}") from box["error"]
    return box.get("value")


class CameraCapture:
    """Open one UVC camera as MJPEG 1280x720 and read BGR frames."""

    def __init__(
        self,
        device: str | int,
        *,
        width: int = FRAME_WIDTH,
        height: int = FRAME_HEIGHT,
        fps: int = FRAME_FPS,
        lock_controls: bool = True,
        open_timeout_s: float = OPEN_TIMEOUT_S,
    ) -> None:
        self.device = device
        self.width = width
        self.height = height
        self.fps = fps
        self._cap: cv2.VideoCapture | None = None
        self._locked: dict[str, Any] = {}

        if not _device_exists(device):
            raise CameraError(
                f"Camera device not found: {device}. "
                "No V4L2 node is present at that path or index."
            )

        source = _opencv_source(device)

        def _open() -> cv2.VideoCapture:
            cap = cv2.VideoCapture(source, cv2.CAP_V4L2)
            if not cap.isOpened():
                cap.release()
                cap = cv2.VideoCapture(source)
            return cap

        cap = _run_with_timeout(_open, open_timeout_s, f"Opening camera {device}")
        if cap is None or not cap.isOpened():
            if cap is not None:
                cap.release()
            raise CameraError(f"Could not open camera device: {device}")

        try:
            self._configure_mjpg(cap)
            if lock_controls:
                self._locked = self._lock_imaging(cap)
            ok, frame = cap.read()
            if not ok or frame is None:
                raise CameraError(f"Camera {device} opened but returned no frame")
        except Exception:
            cap.release()
            raise

        self._cap = cap

    def _configure_mjpg(self, cap: cv2.VideoCapture) -> None:
        fourcc = mjpeg_fourcc_code()
        cap.set(cv2.CAP_PROP_FOURCC, fourcc)
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
        cap.set(cv2.CAP_PROP_FPS, self.fps)
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        # Re-assert MJPG after size; some UVC stacks reset the format.
        cap.set(cv2.CAP_PROP_FOURCC, fourcc)

        actual = _fourcc_to_str(cap.get(cv2.CAP_PROP_FOURCC))
        if actual.strip("\x00") and actual != mjpeg_fourcc():
            # Keep going if the backend reports 0 / empty; fail on a real mismatch.
            if actual.replace("\x00", "") not in ("", mjpeg_fourcc()):
                raise CameraError(
                    f"Camera {self.device} refused MJPEG ({mjpeg_fourcc()}); "
                    f"driver reported {actual!r}. Raw YUYV is not used."
                )

        got_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        got_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        if got_w and got_h and (got_w != self.width or got_h != self.height):
            raise CameraError(
                f"Camera {self.device} opened at {got_w}x{got_h}, "
                f"need {self.width}x{self.height} MJPEG"
            )

    def _lock_imaging(self, cap: cv2.VideoCapture) -> dict[str, Any]:
        locked: dict[str, Any] = {}

        def _try_set(prop: int, value: float) -> bool:
            try:
                return bool(cap.set(prop, value))
            except Exception:
                return False

        def _try_get(prop: int) -> float | None:
            try:
                return float(cap.get(prop))
            except Exception:
                return None

        # Manual exposure: try the two conventions OpenCV/V4L2 use.
        if not _try_set(cv2.CAP_PROP_AUTO_EXPOSURE, _V4L2_EXPOSURE_MANUAL):
            _try_set(cv2.CAP_PROP_AUTO_EXPOSURE, _V4L2_EXPOSURE_MANUAL_ALT)

        exposure = _try_get(cv2.CAP_PROP_EXPOSURE)
        if exposure is not None and exposure != -1:
            _try_set(cv2.CAP_PROP_EXPOSURE, exposure)
            locked["exposure"] = exposure

        gain = _try_get(cv2.CAP_PROP_GAIN)
        if gain is not None and gain != -1:
            _try_set(cv2.CAP_PROP_GAIN, gain)
            locked["gain"] = gain

        auto_wb = getattr(cv2, "CAP_PROP_AUTO_WB", None)
        if auto_wb is not None:
            _try_set(auto_wb, 0)
        wb = _try_get(cv2.CAP_PROP_WB_TEMPERATURE) if hasattr(cv2, "CAP_PROP_WB_TEMPERATURE") else None
        if wb is None:
            wb = _try_get(getattr(cv2, "CAP_PROP_WHITE_BALANCE_BLUE_U", -1))
        if wb is not None and wb != -1 and hasattr(cv2, "CAP_PROP_WB_TEMPERATURE"):
            _try_set(cv2.CAP_PROP_WB_TEMPERATURE, wb)
            locked["white_balance"] = wb

        locked["auto_exposure"] = _try_get(cv2.CAP_PROP_AUTO_EXPOSURE)
        return locked

    @property
    def locked_controls(self) -> dict[str, Any]:
        return dict(self._locked)

    def read(self) -> np.ndarray:
        if self._cap is None:
            raise CameraError("Camera is closed")

        def _read():
            return self._cap.read()

        ok, frame = _run_with_timeout(_read, READ_TIMEOUT_S, f"Reading camera {self.device}")
        if not ok or frame is None:
            raise CameraError(f"Failed to read a frame from camera {self.device}")
        return frame

    def release(self) -> None:
        if self._cap is not None:
            self._cap.release()
            self._cap = None

    def close(self) -> None:
        self.release()

    def __enter__(self) -> CameraCapture:
        return self

    def __exit__(self, *exc: object) -> None:
        self.release()

    def __del__(self) -> None:
        try:
            self.release()
        except Exception:
            pass


def env_camera_ids() -> list[str]:
    """Optional override: SCHEIBE_CAMERAS=path0,path1,path2."""
    raw = os.environ.get("SCHEIBE_CAMERAS", "").strip()
    if not raw:
        return []
    return [part.strip() for part in raw.split(",") if part.strip()]
