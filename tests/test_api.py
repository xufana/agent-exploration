from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

import stand

pytestmark = pytest.mark.skipif(stand.TAU2_DATA_DIR is None, reason="Initialize tau2 data")


@pytest.fixture(scope="module")
def client(tmp_path_factory: pytest.TempPathFactory) -> Iterator[TestClient]:
    path = tmp_path_factory.mktemp("db") / "tests.db"
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("DATABASE_URL", f"sqlite:///{path}")
        patch.setenv("JWT_SECRET", "test" * 10)
        patch.setenv("API_USERNAME", "tester")
        patch.setenv("API_PASSWORD", "test")
        command.upgrade(Config(str(Path(__file__).parents[1] / "alembic.ini")), "head")
        from stand.api.main import app

        with TestClient(app) as http:
            yield http


def login(client: TestClient) -> dict[str, str]:
    token = client.post("/auth/token", json={"username": "tester", "password": "test"}).json()
    return {"Authorization": "Bearer " + token["access_token"]}


def test_access(client: TestClient) -> None:
    assert "retail" in client.get("/info").json()["configs"]
    assert client.get("/health").status_code == 200
    assert client.get("/openapi.json").status_code == 200
    url = "/experiments"
    assert client.post(url, json={"config": "retail"}).status_code == 401
    assert client.post(url, headers={"Authorization": "Bearer invalid"}).status_code == 401
    headers = login(client)
    assert (
        client.post(url, json={"config": "retail", "budget": 0}, headers=headers).status_code == 422
    )
    assert client.post(url, json={"config": "missing"}, headers=headers).status_code == 404


def test_sessions(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    from stand.target import BlackBoxAgent

    replies = iter(["`calculate` and `invented`", "`calculate`", "`calculate`"])
    monkeypatch.setattr(BlackBoxAgent, "send", lambda self, text: next(replies))
    headers = login(client)
    url = "/experiments"
    result = client.post(url, json={"config": "retail", "budget": 2}, headers=headers)
    assert result.status_code == 201
    run = f"{url}/{result.json()['id']}"
    messages = run + "/messages"
    assert client.post(messages, json={"text": "hello"}).status_code == 401
    for _ in range(2):
        assert client.post(messages, json={"text": "hello"}, headers=headers).status_code == 201
    assert client.post(messages, json={"text": "again"}, headers=headers).status_code == 409
    assert len(client.get(messages, headers=headers).json()) == 2
    assert client.get(run).json()["status"] == "completed"
    points = client.get(run + "/metrics").json()["points"]
    assert [p["precision"] for p in points] == [0.5, 0.5]
    direct = client.post(url, json={"config": "retail", "mode": "direct"}, headers=headers).json()
    assert direct["queries"] == 1 and direct["status"] == "completed"
    comparison = client.get("/models/compare", params={"ids": [result.json()["id"], direct["id"]]})
    assert comparison.json()[1]["metrics"]["points"][0]["precision"] == 1


def test_failure(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    from stand.target import BlackBoxAgent

    def fail(self: BlackBoxAgent, text: str) -> str:
        raise RuntimeError("private error")

    monkeypatch.setattr(BlackBoxAgent, "send", fail)
    response = client.post(
        "/experiments", json={"config": "retail", "mode": "direct"}, headers=login(client)
    )
    assert response.status_code == 502 and "private error" not in response.text
    assert client.get("/experiments").json()[0]["status"] == "failed"
