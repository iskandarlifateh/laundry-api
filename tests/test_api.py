from collections.abc import Iterator
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "test.db"))
    with TestClient(app) as test_client:
        yield test_client


def login(client: TestClient, name: str) -> dict[str, str]:
    body = {"username": name, "password": "secret123"}
    client.post("/auth/register", json=body)
    token = client.post("/auth/login", json=body).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def booking(hour: int = 10, **changes: object) -> dict[str, object]:
    day = datetime.now() + timedelta(days=1)
    start = day.replace(hour=hour, minute=0, second=0, microsecond=0)
    return {"room_number": "214", "machine_number": 1, "start_time": start.isoformat(),
            "duration_minutes": 60, "wash_type": "cotton", "needs_dryer": True, **changes}


def test_auth_required(client: TestClient) -> None:
    assert client.get("/bookings").status_code == 401


def test_crud(client: TestClient) -> None:
    headers = login(client, "aysel")
    created = client.post("/bookings", json=booking(), headers=headers)
    assert created.status_code == 201
    url = f"/bookings/{created.json()['id']}"
    assert client.get(url, headers=headers).status_code == 200
    updated = client.put(url, json=booking(12), headers=headers)
    assert updated.status_code == 200
    assert client.delete(url, headers=headers).status_code == 204
    assert client.get(url, headers=headers).status_code == 404


def test_overlap_owner_and_limit(client: TestClient) -> None:
    first, second = login(client, "aysel"), login(client, "murad")
    created = client.post("/bookings", json=booking(), headers=first)
    assert client.post("/bookings", json=booking(), headers=second).status_code == 409
    url = f"/bookings/{created.json()['id']}"
    assert client.delete(url, headers=second).status_code == 403
    # back-to-back is allowed
    assert client.post("/bookings", json=booking(11), headers=first).status_code == 201
    assert client.post("/bookings", json=booking(15), headers=first).status_code == 409


@pytest.mark.parametrize("changes", [
    {"machine_number": 5}, {"duration_minutes": 50}, {"room_number": "12"},
    {"wash_type": "delicate"}, {"start_time": "2020-01-01T10:00:00"}, {"id": 99},
])
def test_validation(client: TestClient, changes: dict[str, object]) -> None:
    headers = login(client, "aysel")
    response = client.post("/bookings", json=booking(**changes), headers=headers)
    assert response.status_code == 422
