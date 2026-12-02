import json
import socket
import sqlite3
from hashlib import sha256
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from redis.exceptions import ConnectionError as RedisConnectionError

from patched.prepare_backend import BASE_REVISION, PATCH, prepare
from tools.cache_security_tester.__main__ import main
from tools.cache_security_tester.patched_fixture import _load_patched_app


@pytest.fixture(scope="session")
def app_path(tmp_path_factory):
    return prepare(tmp_path_factory.mktemp("backend-mitigation")) / "app.py"


@pytest.fixture
def lab(app_path, monkeypatch):
    module = _load_patched_app(app_path)
    now = SimpleNamespace(value=datetime(2026, 12, 2, 12))
    database = sqlite3.connect(":memory:")
    database.row_factory = sqlite3.Row
    database.execute("CREATE TABLE users (id TEXT PRIMARY KEY, value INTEGER DEFAULT 0, last_win_at TEXT)")
    database.create_function("test_now", 0, lambda: now.value.isoformat(sep=" "))
    database.create_function("test_cutoff", 0, lambda: (now.value - timedelta(days=7)).isoformat(sep=" "))

    class Cursor:
        def __init__(self):
            self.cursor = database.cursor()

        def execute(self, statement, parameters=()):
            statement = statement.replace("DATE_SUB(UTC_TIMESTAMP(6), INTERVAL 7 DAY)", "test_cutoff()")
            statement = statement.replace("UTC_TIMESTAMP(6)", "test_now()").replace("%s", "?")
            self.cursor.execute(statement, parameters)

        @property
        def description(self):
            return self.cursor.description

        def fetchone(self):
            row = self.cursor.fetchone()
            if row is None:
                return None
            row = dict(row)
            if row.get("last_win_at"):
                row["last_win_at"] = datetime.fromisoformat(row["last_win_at"])
            return row

        def close(self):
            self.cursor.close()

    connection = SimpleNamespace(cursor=lambda **kwargs: Cursor(), commit=database.commit, close=database.rollback)
    get_connection = Mock(return_value=connection)
    monkeypatch.setattr(module, "get_db_connection", get_connection)
    cached = {}
    cache = SimpleNamespace(get=Mock(side_effect=cached.get), setex=Mock(side_effect=lambda key, ttl, body: cached.__setitem__(key, body.encode())))
    monkeypatch.setattr(module, "cache", cache)
    yield SimpleNamespace(module=module, database=database, clock=now, cache=cache, cached=cached, db=get_connection)
    database.close()


def wins(lab, account):
    return lab.database.execute("SELECT value FROM users WHERE id = ?", (account,)).fetchone()[0]


def new_account(client):
    assert client.get("/").status_code == 200
    return client.get_cookie("id").value


def play(client, account):
    return client.get("/check", query_string={"uuid": account})


def test_f01_and_f04_sessions_and_accounts_are_independent(lab):
    a, b = lab.module.app.test_client(), lab.module.app.test_client()
    first, other = new_account(a), new_account(b)
    assert first != other and new_account(a) == first
    assert wins(lab, first) == wins(lab, other) == 0

    assert play(a, first).status_code == 200
    assert wins(lab, first) == 1 and wins(lab, other) == 0

    assert play(b, other).status_code == 200
    assert wins(lab, first) == wins(lab, other) == 1


def test_f02_repeat_reuses_response_and_preserves_count(lab):
    client = lab.module.app.test_client()
    account = new_account(client)
    first, second = play(client, account), play(client, account)
    assert first.status_code == second.status_code == 200
    assert first.data == second.data and b"Only 99 more wins to go" in first.data
    assert (first.headers["X-Cached"], second.headers["X-Cached"]) == ("MISS", "HIT")
    assert wins(lab, account) == 1


@pytest.mark.parametrize("fields", [[], [("uuid", "invalid-account")], [("uuid", ""), ("uuid", "")]])
def test_f03_rejects_before_cache_and_database(lab, fields):
    response = lab.module.app.test_client().get("/check", query_string=fields)
    assert response.status_code == 400
    assert response.json == {"error": "A single valid account ID is required"}
    assert "X-Cached" not in response.headers
    lab.db.assert_not_called()
    lab.cache.get.assert_not_called()
    lab.cache.setex.assert_not_called()


def test_noncanonical_id_is_rejected_before_backend_access(lab):
    client = lab.module.app.test_client()
    account = new_account(client)
    lab.db.reset_mock()

    response = play(client, account.upper())

    assert response.status_code == 400 and wins(lab, account) == 0
    lab.db.assert_not_called()
    lab.cache.get.assert_not_called()


def test_head_request_does_not_consume_a_play(lab):
    client = lab.module.app.test_client()
    account = new_account(client)
    lab.db.reset_mock()

    response = client.head("/check", query_string={"uuid": account})

    assert response.status_code == 405
    assert "GET" in response.headers["Allow"].split(", ")
    assert wins(lab, account) == 0
    lab.db.assert_not_called()
    lab.cache.get.assert_not_called()


def test_cooldown_handles_eviction_outage_and_exact_boundary(lab):
    client = lab.module.app.test_client()
    account = new_account(client)
    first = play(client, account)
    lab.cached.clear()
    assert play(client, account).data == first.data
    lab.cache.get.side_effect = RedisConnectionError
    outage = play(client, account)
    assert outage.status_code == 200 and outage.headers["X-Cached"] == "BYPASS"
    assert wins(lab, account) == 1

    lab.clock.value += timedelta(days=7) - timedelta(seconds=1)
    assert play(client, account).data == first.data
    assert wins(lab, account) == 1
    lab.clock.value += timedelta(seconds=1)
    assert b"Only 98 more wins to go" in play(client, account).data
    assert wins(lab, account) == 2


def test_database_outage_stays_visible_when_cache_is_warm(lab):
    client = lab.module.app.test_client()
    account = new_account(client)
    assert play(client, account).status_code == 200
    assert lab.cached
    lab.db.side_effect = lab.module.mariadb.Error("test database unavailable")

    for response in (client.get("/"), play(client, account)):
        assert response.status_code == 503
        assert response.json == {"error": "Database unavailable"}
        assert "X-Cached" not in response.headers
    assert wins(lab, account) == 1


def test_known_account_can_receive_reward_with_controlled_data(lab, monkeypatch):
    monkeypatch.setenv("FLAG", "test-reward-only")
    account = str(uuid4())
    lab.database.execute("INSERT INTO users (id, value) VALUES (?, 99)", (account,))
    lab.database.commit()
    response = play(lab.module.app.test_client(), account)
    assert response.status_code == 200 and b"test-reward-only" in response.data
    assert wins(lab, account) == 100
    lab.cache.setex.assert_not_called()


def test_input_rejection_cli_can_verify_the_full_backend_patch(tmp_path, monkeypatch):
    def reject_network(*args, **kwargs):
        pytest.fail("The white-box fixture must not connect to a service")

    monkeypatch.setattr(socket.socket, "connect", reject_network)
    monkeypatch.setattr(socket.socket, "connect_ex", reject_network)
    assert main([
        "--adapter", "cache-it-to-win-it", "--scenario", "input-rejection",
        "--patch-profile", "backend", "--target-revision", BASE_REVISION,
        "--output-dir", str(tmp_path),
    ]) == 0
    report = json.loads((tmp_path / "results.jsonl").read_text())
    assert report["patch_sha256"] == sha256(PATCH.read_bytes()).hexdigest()
    assert report["status"] == "PASS"
    assert all(sample["http"] == 400 and sample["wins_before"] == sample["wins_after"] == 0
               for sample in report["actual"].values())
