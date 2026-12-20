from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from scheibe.server import create_app


@pytest.fixture()
def journal_path(tmp_path: Path) -> Path:
    return tmp_path / "journal.jsonl"


@pytest.fixture()
def client(journal_path: Path) -> TestClient:
    app = create_app(mode="sim", auto_accept=False, journal_path=journal_path)
    return TestClient(app)


@pytest.fixture()
def auto_client(journal_path: Path) -> TestClient:
    app = create_app(mode="sim", auto_accept=True, journal_path=journal_path)
    return TestClient(app)


def _confirm_dart(client: TestClient, name: str) -> dict:
    proposed = client.post("/api/sim/dart", json={"name": name})
    assert proposed.status_code == 200, proposed.text
    body = proposed.json()
    if body.get("pending"):
        confirmed = client.post("/api/review/confirm")
        assert confirmed.status_code == 200, confirmed.text
        return confirmed.json()
    return body


def test_health_and_operator_page(client: TestClient) -> None:
    health = client.get("/api/health")
    assert health.status_code == 200
    data = health.json()
    assert data["ok"] is True
    assert data["mode"] == "sim"
    assert "cameras" in data
    assert "calibrated" in data
    page = client.get("/")
    assert page.status_code == 200
    assert "Bestätigen" in page.text
    assert "Korrigieren" in page.text


def test_pending_until_confirm(client: TestClient) -> None:
    board = client.get("/api/board").json()
    assert board["status"] == "bereit"
    assert board["pending"] is None

    proposed = client.post("/api/sim/dart", json={"name": "T20"})
    assert proposed.status_code == 200
    body = proposed.json()
    assert body["status"] == "pruefen"
    assert body["pending"]["proposed"]["name"] == "T20"
    assert body["throws"] == []

    state = client.get("/api/state").json()
    assert state["throws"] == []
    assert state["event"] == "Throw"

    confirmed = client.post("/api/review/confirm")
    assert confirmed.status_code == 200
    done = confirmed.json()
    assert done["status"] == "treffer"
    assert done["pending"] is None
    assert done["throws"][0]["name"] == "T20"
    assert done["throws"][0]["number"] == 20
    assert done["throws"][0]["multiplier"] == 3
    assert done["throws"][0]["bed"] == "Triple"


def test_visit_cap_three_darts(client: TestClient) -> None:
    for name in ("T20", "S20", "D20"):
        _confirm_dart(client, name)
    board = client.get("/api/board").json()
    assert len(board["throws"]) == 3
    fourth = client.post("/api/sim/dart", json={"segment": 19, "multiplier": 3})
    assert fourth.status_code == 409
    still = client.get("/api/board").json()
    assert len(still["throws"]) == 3


def test_correction_journals_human_change(client: TestClient, journal_path: Path) -> None:
    client.post("/api/sim/dart", json={"name": "T20"})
    corrected = client.post("/api/review/correct", json={"segment": 20, "multiplier": 1})
    assert corrected.status_code == 200
    body = corrected.json()
    assert body["pending"] is None
    assert body["throws"][0]["name"] == "S20"
    assert body["throws"][0]["multiplier"] == 1

    entries = client.get("/api/journal?n=10").json()
    assert entries
    last = entries[-1]
    assert last["proposed_score"] == "T20"
    assert last["final_score"] == "S20"
    assert last["corrected"] is True
    assert last["human_corrected"] is True
    assert "time" in last
    assert "confidence" in last
    assert "camera_count" in last or "cameras" in last
    text = journal_path.read_text(encoding="utf-8")
    assert "S20" in text


def test_void_removes_last_accepted_dart(client: TestClient) -> None:
    _confirm_dart(client, "T20")
    _confirm_dart(client, "S5")
    voided = client.post("/api/review/void")
    assert voided.status_code == 200
    body = voided.json()
    assert [d["name"] for d in body["throws"]] == ["T20"]
    client.post("/api/review/void")
    empty = client.get("/api/board").json()
    assert empty["throws"] == []
    assert empty["status"] == "bereit"


def test_void_pending_does_not_accept(client: TestClient) -> None:
    client.post("/api/sim/dart", json={"name": "T19"})
    voided = client.post("/api/review/void")
    assert voided.status_code == 200
    body = voided.json()
    assert body["pending"] is None
    assert body["throws"] == []
    state = client.get("/api/state").json()
    assert state["throws"] == []


def test_takeout_ends_visit(client: TestClient) -> None:
    _confirm_dart(client, "T20")
    _confirm_dart(client, "T20")
    takeout = client.post("/api/sim/takeout")
    assert takeout.status_code == 200
    board = takeout.json()
    assert board["status"] == "ziehen"
    assert board["throws"] == []
    assert board["pending"] is None

    state = client.get("/api/state").json()
    assert state["event"] == "Takeout"
    assert state["status"] == "Takeout"
    assert state["throws"] == []
    assert state["connected"] is True
    assert state["source"] == "scheibe"

    nxt = client.post("/api/sim/dart", json={"name": "Bull"})
    assert nxt.status_code == 200
    after = nxt.json()
    assert after["status"] == "pruefen"
    confirmed = client.post("/api/review/confirm").json()
    assert confirmed["throws"][0]["name"] == "Bull"
    live = client.get("/api/state").json()
    assert live["event"] == "Throw"
    assert live["status"] == "Throw"


def test_uncertain_stays_pending_even_if_auto_accept(auto_client: TestClient) -> None:
    certain = auto_client.post("/api/sim/dart", json={"name": "T20"})
    assert certain.status_code == 200
    body = certain.json()
    assert body["pending"] is None
    assert body["throws"][0]["name"] == "T20"

    unsure = auto_client.post(
        "/api/sim/dart",
        json={"name": "D16", "uncertain": True, "confidence": 0.31},
    )
    assert unsure.status_code == 200
    pending = unsure.json()
    assert pending["status"] == "pruefen"
    assert pending["pending"]["proposed"]["name"] == "D16"
    assert pending["pending"]["uncertain"] is True
    assert [d["name"] for d in pending["throws"]] == ["T20"]

    state = auto_client.get("/api/state").json()
    assert [d["name"] for d in state["throws"]] == ["T20"]


def test_api_state_shape(client: TestClient) -> None:
    empty = client.get("/api/state").json()
    assert empty == {
        "event": "Throw",
        "status": "Throw",
        "throws": [],
        "connected": True,
        "source": "scheibe",
    }
    _confirm_dart(client, "T20")
    state = client.get("/api/state").json()
    assert state["event"] == "Throw"
    assert state["status"] == "Throw"
    assert state["connected"] is True
    assert state["source"] == "scheibe"
    assert state["throws"] == [
        {"name": "T20", "number": 20, "multiplier": 3, "bed": "Triple"}
    ]


def test_journal_records_accepted_dart(client: TestClient) -> None:
    _confirm_dart(client, "T20")
    entries = client.get("/api/journal").json()
    accepted = [e for e in entries if e.get("action") == "accept"]
    assert accepted
    last = accepted[-1]
    assert last["proposed_score"] == "T20"
    assert last["final_score"] == "T20"
    assert last["corrected"] is False
    assert last["confidence"] is not None
    assert "time" in last
