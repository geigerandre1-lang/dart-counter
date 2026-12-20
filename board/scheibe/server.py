"""FastAPI-Anwendung für den Scheibe-Scorer."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from scheibe.service import BOARD_ROOT, BoardService, ServiceError

WEB_DIR = BOARD_ROOT / "web"


class DartBody(BaseModel):
    name: str | None = None
    segment: int | None = None
    number: int | None = None
    multiplier: int | None = None
    bed: str | None = None
    uncertain: bool | None = None
    confidence: float | None = None
    cameras: int | None = None


class CorrectBody(BaseModel):
    name: str | None = None
    segment: int | None = None
    number: int | None = None
    multiplier: int | None = Field(default=1)
    bed: str | None = None


class SettingsBody(BaseModel):
    auto_accept: bool


def _payload(model: BaseModel) -> dict[str, Any]:
    data = model.model_dump(exclude_none=True)
    return data


def create_app(
    mode: str = "sim",
    *,
    auto_accept: bool = False,
    journal_path: str | Path | None = None,
    service: BoardService | None = None,
) -> FastAPI:
    board = service or BoardService(
        mode=mode,
        journal_path=journal_path,
        auto_accept=auto_accept,
    )
    app = FastAPI(title="Scheibe", version="0.1.0")
    app.state.board = board

    def fail(exc: ServiceError) -> None:
        board.remember_error(exc.message)
        raise HTTPException(status_code=exc.status_code, detail=exc.message)

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return board.health()

    @app.get("/api/board")
    def api_board() -> dict[str, Any]:
        return board.board_state()

    @app.get("/api/state")
    def api_state() -> dict[str, Any]:
        return board.autodarts_state()

    @app.get("/api/journal")
    def api_journal(n: int = Query(default=50, ge=1, le=500)) -> list[dict[str, Any]]:
        return board.journal_entries(n)

    @app.get("/api/settings")
    def api_settings() -> dict[str, Any]:
        state = board.board_state()
        return {"auto_accept": state["auto_accept"], "mode": state["mode"]}

    @app.post("/api/settings")
    def api_set_settings(body: SettingsBody) -> dict[str, Any]:
        return board.set_auto_accept(body.auto_accept)

    @app.post("/api/sim/dart")
    def api_sim_dart(body: DartBody) -> dict[str, Any]:
        try:
            return board.sim_dart(_payload(body))
        except ServiceError as exc:
            fail(exc)
            raise

    @app.post("/api/sim/takeout")
    def api_sim_takeout() -> dict[str, Any]:
        try:
            return board.sim_takeout()
        except ServiceError as exc:
            fail(exc)
            raise

    @app.post("/api/review/confirm")
    def api_confirm() -> dict[str, Any]:
        try:
            return board.confirm()
        except ServiceError as exc:
            fail(exc)
            raise

    @app.post("/api/review/correct")
    def api_correct(body: CorrectBody) -> dict[str, Any]:
        try:
            return board.correct(_payload(body))
        except ServiceError as exc:
            fail(exc)
            raise

    @app.post("/api/review/void")
    def api_void() -> dict[str, Any]:
        try:
            return board.void_last()
        except ServiceError as exc:
            fail(exc)
            raise

    @app.post("/api/takeout")
    def api_takeout() -> dict[str, Any]:
        try:
            return board.takeout()
        except ServiceError as exc:
            fail(exc)
            raise

    @app.post("/api/reset")
    def api_reset() -> dict[str, Any]:
        return board.reset()

    @app.get("/favicon.ico")
    def favicon() -> Response:
        return Response(status_code=204)

    @app.get("/")
    def operator_page() -> FileResponse:
        index = WEB_DIR / "index.html"
        if not index.exists():
            raise HTTPException(status_code=500, detail="Operator-Seite fehlt")
        return FileResponse(index)

    if WEB_DIR.exists():
        app.mount("/web", StaticFiles(directory=str(WEB_DIR)), name="web")

    return app
