from uuid import NAMESPACE_DNS, uuid5
from unittest.mock import patch

import pytest

from tools.cache_security_tester.patched_fixture import (
    _BASE_REVISION, _FixtureUnavailable, _prepare_patched_source, _wins as wins, open_input_fixture,
)


@pytest.fixture(scope="session")
def patched_app_path(tmp_path_factory):
    try:
        app_path, _ = _prepare_patched_source(tmp_path_factory.mktemp("patched-app"), _BASE_REVISION)
        return app_path
    except _FixtureUnavailable as error:
        pytest.fail(f"Could not prepare the defensive patch: {error}")


@pytest.fixture
def lab(patched_app_path):
    with open_input_fixture(patched_app_path) as (module, database, account):
        with module.app.app_context():
            cache = module.cache.cache
        with patch.object(module, "run_query", wraps=module.run_query) as queries, \
                patch.object(cache, "get", wraps=cache.get), patch.object(cache, "set", wraps=cache.set):
            yield module.app, database, account, queries, cache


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
