import json
from email.message import Message

import pytest

from tools.cache_security_tester import ttl_adapter
from tools.cache_security_tester.http import HttpResponse


def check_responses(monkeypatch, *responses):
    responses = iter(responses)

    class Session:
        def __init__(self, origin):
            assert origin == "http://127.0.0.1:18080"

        def get(self, path):
            assert path == "/status"
            return next(responses)

    monkeypatch.setattr(ttl_adapter, "HttpSession", Session)
    return ttl_adapter.check_cache_reuse("http://127.0.0.1:18080")


def response(data, status=200):
    return HttpResponse(status, Message(), json.dumps(data))


def test_ttl_adapter_normalizes_response(monkeypatch):
    result = check_responses(monkeypatch, response({"count": 3, "source": "database"}),
                             response({"count": 3, "source": "cache"}))

    assert result.status == "PASS"
    assert result.actual == {
        "first": {"http": 200, "cache": "MISS", "value": 3},
        "repeat": {"http": 200, "cache": "HIT", "value": 3},
        "value_unchanged": True,
    }


@pytest.mark.parametrize("body", [
    '{"count": 3}', '{"count": 3, "source": "unknown"}',
    '{"count": 3, "source": []}', '{"count": true, "source": "database"}',
    '{"source": "database"}', '[]', 'not json',
])
def test_ttl_adapter_requires_normalizable_observations(monkeypatch, body):
    result = check_responses(monkeypatch, HttpResponse(200, Message(), body))

    assert (result.status, result.reason) == ("NOT_EVALUATED", "missing_observation")
    assert "repeat" not in result.actual


@pytest.mark.parametrize("source", [None, "unknown"])
def test_ttl_adapter_requires_source_on_repeat_even_when_count_changes(monkeypatch, source):
    first = response({"count": 3, "source": "database"})
    repeat = {"count": 4}
    if source is not None:
        repeat["source"] = source

    result = check_responses(monkeypatch, first, response(repeat))

    assert (result.status, result.reason) == ("NOT_EVALUATED", "missing_observation")
    assert result.actual["repeat"] == {"http": 200, "cache": None, "value": None}


def test_ttl_adapter_uses_the_lab_observation_window(monkeypatch):
    clock = iter((1.0, 4.0))
    monkeypatch.setattr("tools.cache_security_tester.core.monotonic", lambda: next(clock))

    result = check_responses(monkeypatch, response({"count": 3, "source": "database"}),
                             response({"count": 3, "source": "cache"}))

    assert (result.status, result.reason) == ("NOT_EVALUATED", "observation_window_elapsed")


def test_ttl_adapter_passes_through_http_error(monkeypatch):
    result = check_responses(monkeypatch, HttpResponse(503, Message(), "service unavailable"))

    assert result.status == "FAIL"
    assert result.actual["first"]["http"] == 503
