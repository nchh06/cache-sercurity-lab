import importlib.util
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from types import ModuleType
from unittest.mock import Mock
from uuid import NAMESPACE_DNS, uuid4, uuid5

import pytest


ROOT = Path(__file__).resolve().parents[2]
UPSTREAM_COMMIT = "3379d4a7b36680764a34e7dc817cc3c94c244764"
UPSTREAM_APP = "2025/web/cache-it-to-win-it/app.py"
PATCH = ROOT / "patched" / "account-input-validation.patch"


@pytest.fixture(scope="session")
def patched_app_path(tmp_path_factory):
    upstream = Path(
        os.environ.get("CTF_UPSTREAM_REPO", "~/ctf-upstream/lactf-archive")
    ).expanduser()
    if not upstream.is_dir():
        pytest.fail("Set CTF_UPSTREAM_REPO to a local checkout of lactf-archive")
    directory = tmp_path_factory.mktemp("patched-app")
    source = subprocess.run(
        ["git", "-C", str(upstream), "show", f"{UPSTREAM_COMMIT}:{UPSTREAM_APP}"],
        capture_output=True,
        check=True,
    ).stdout
    app_path = directory / "app.py"
    app_path.write_bytes(source)
    result = subprocess.run(
        ["git", "apply", str(PATCH)],
        cwd=directory,
        capture_output=True,
        text=True,
    )
    if result.returncode:
        pytest.fail(f"Could not apply the defensive patch: {result.stderr.strip()}")
    return app_path


@pytest.fixture
def lab(patched_app_path, monkeypatch):
    mariadb = ModuleType("mariadb")
    mariadb.connect = Mock(side_effect=AssertionError("Unexpected MariaDB connection"))
    monkeypatch.setitem(sys.modules, "mariadb", mariadb)

    spec = importlib.util.spec_from_file_location("challenge_for_regression", patched_app_path)
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, module)
    spec.loader.exec_module(module)
    module.app.config["TESTING"] = True
    module.cache.init_app(module.app, config={"CACHE_TYPE": "SimpleCache"})

    with module.app.app_context():
        cache = module.cache.cache
    monkeypatch.setattr(cache, "get", Mock(wraps=cache.get))
    monkeypatch.setattr(cache, "set", Mock(wraps=cache.set))

    database = sqlite3.connect(":memory:")
    database.row_factory = sqlite3.Row
    database.execute("CREATE TABLE users (id TEXT PRIMARY KEY, value INTEGER NOT NULL)")
    test_id = str(uuid4())
    database.execute("INSERT INTO users VALUES (?, 0)", (test_id,))
    database.commit()

    def run_query(query, params=None):
        cursor = database.execute(query.replace("%s", "?"), params or ())
        rows = [dict(row) for row in cursor.fetchall()]
        database.commit()
        return {
            "success": True,
            "affected_rows": len(rows) if cursor.description else cursor.rowcount,
            "result": rows,
        }

    queries = Mock(side_effect=run_query)
    monkeypatch.setattr(module, "run_query", queries)

    try:
        yield module.app, database, test_id, queries, cache
    finally:
        database.close()


def wins(database, account_id):
    return database.execute(
        "SELECT value FROM users WHERE id = ?", (account_id,)
    ).fetchone()["value"]


@pytest.mark.parametrize(
    "case", ["missing", "empty", "malformed", "wrong-version", "noncanonical", "duplicate"]
)
def test_f03_rejects_invalid_input_before_cache_or_database(lab, case):
    app, database, test_id, queries, cache = lab
    test_inputs = {
        "missing": [],
        "empty": [("uuid", "")],
        "malformed": [("uuid", "invalid-account")],
        "wrong-version": [("uuid", str(uuid5(NAMESPACE_DNS, "example.test")))],
        "noncanonical": [("uuid", "ABCDEF00-0000-4000-8000-000000000000")],
        "duplicate": [("uuid", test_id), ("uuid", test_id)],
    }
    before = wins(database, test_id)

    response = app.test_client().get("/check", query_string=test_inputs[case])

    assert response.status_code == 400
    assert response.json == {"error": "A single valid account ID is required"}
    assert "X-Cached" not in response.headers
    assert wins(database, test_id) == before
    queries.assert_not_called()
    cache.get.assert_not_called()
    cache.set.assert_not_called()


def test_f03_accepts_valid_input_and_counts_once(lab):
    app, database, test_id, _, _ = lab
    client = app.test_client()
    before = wins(database, test_id)

    first = client.get("/check", query_string={"uuid": test_id})
    repeated = client.get("/check", query_string={"uuid": test_id})

    assert first.status_code == repeated.status_code == 200
    assert b"Only 99 more wins to go" in first.data
    assert repeated.data == first.data
    assert first.headers["X-Cached"] == "MISS"
    assert repeated.headers["X-Cached"] == "HIT"
    assert wins(database, test_id) == before + 1


def test_f03_preserves_sign_up_and_independent_accounts(lab):
    app, database, first_id, _, _ = lab
    client = app.test_client()
    homepage = client.get("/")
    account = client.get_cookie("id")
    assert homepage.status_code == 200
    assert account is not None
    assert account.value != first_id
    assert wins(database, account.value) == 0

    response = client.get("/check", query_string={"uuid": account.value})

    assert response.status_code == 200
    assert wins(database, account.value) == 1
    assert wins(database, first_id) == 0
