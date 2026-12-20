"""End-to-end scoring on synthetic three-camera views."""

from __future__ import annotations

from pathlib import Path

from scheibe.geometry import point_from_polar
from scheibe.runtime import STABLE_FRAMES, ArrayCamera, LiveRuntime
from scheibe.service import BoardService
from scheibe.synth import three_oblique_views


def _runtime(tmp_path: Path) -> tuple[LiveRuntime, list[ArrayCamera], BoardService]:
    empty = three_oblique_views(None)
    cameras = [ArrayCamera(view["image"]) for view in empty]
    service = BoardService(mode="live", journal_path=tmp_path / "journal.jsonl", auto_accept=False)
    runtime = LiveRuntime(
        service,
        cameras,
        [view["calib"] for view in empty],
        calib_dir=tmp_path / "calibration",
        evidence_dir=tmp_path / "throws",
    )
    return runtime, cameras, service


def _settle(runtime: LiveRuntime) -> None:
    runtime.step()
    for _ in range(STABLE_FRAMES + 1):
        runtime.step()


def test_three_camera_t20_is_proposed_and_held_for_review(tmp_path: Path):
    runtime, cameras, service = _runtime(tmp_path)
    runtime.step()  # capture empty reference

    tip = point_from_polar(103.4, 0.0)
    thrown = three_oblique_views(tip)
    for camera, view in zip(cameras, thrown):
        camera.frame = view["image"]

    proposal = None
    runtime.step()
    for _ in range(STABLE_FRAMES + 2):
        result = runtime.step()
        if result and result.get("score"):
            proposal = result
            break

    assert proposal is not None, runtime.last_error
    assert proposal["cameras"] >= 2
    assert proposal["score"]["name"] == "T20"
    assert service.pending is not None
    assert service.autodarts_state()["throws"] == []
    service.confirm()
    state = service.autodarts_state()
    assert state["throws"][0]["name"] == "T20"
    assert state["event"] == "Throw"


def test_takeout_clears_visit_after_board_is_empty(tmp_path: Path):
    runtime, cameras, service = _runtime(tmp_path)
    runtime.step()
    tip = point_from_polar(103.4, 0.0)
    thrown = three_oblique_views(tip)
    for camera, view in zip(cameras, thrown):
        camera.frame = view["image"]
    runtime.step()
    for _ in range(STABLE_FRAMES + 2):
        runtime.step()
    if service.pending is not None:
        service.confirm()

    # A hand covers the board, then the empty board returns.
    hand = three_oblique_views(None)
    for camera, view in zip(cameras, hand):
        covered = view["image"].copy()
        covered[180:520, 360:920] = (20, 20, 20)
        camera.frame = covered
    runtime.step()
    empty = three_oblique_views(None)
    for camera, view in zip(cameras, empty):
        camera.frame = view["image"]
    runtime.step()
    for _ in range(STABLE_FRAMES + 2):
        runtime.step()

    assert service.status == "ziehen"
    assert service.autodarts_state()["event"] == "Takeout"
    assert service.autodarts_state()["throws"] == []
