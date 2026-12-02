from email.message import Message

import pytest

from tools.cache_security_tester import ctf_adapter
from tools.cache_security_tester.http import HttpResponse


PLAY_LINK = "/check?uuid=00000000-0000-4000-8000-000000000001"


@pytest.mark.parametrize("home", [
    f'<a href="https://example.test{PLAY_LINK}">Play</a>',
    f'<!-- <a href="{PLAY_LINK}">Play</a> -->',
    f'<a href="{PLAY_LINK}&extra=1">Play</a>',
])
def test_adapter_requires_a_valid_relative_play_link(monkeypatch, home):
    class Session:
        def get(self, path):
            assert path == "/"
            return HttpResponse(200, Message(), home)

    monkeypatch.setattr(ctf_adapter, "HttpSession", lambda origin: Session())

    result = ctf_adapter.check_cache_reuse("http://127.0.0.1:5000")

    assert (result.status, result.reason) == ("NOT_EVALUATED", "missing_observation")
    assert "repeat" not in result.actual


def test_adapter_requires_a_win_message_before_reporting_a_count(monkeypatch):
    headers = Message()
    headers["X-Cached"] = "MISS"
    responses = iter([HttpResponse(200, Message(), f'<a href="{PLAY_LINK}">Play</a>'),
                      HttpResponse(200, headers, "Error. Only 99 more wins to go.")])

    class Session:
        def get(self, path):
            return next(responses)

    monkeypatch.setattr(ctf_adapter, "HttpSession", lambda origin: Session())

    result = ctf_adapter.check_cache_reuse("http://127.0.0.1:5000")

    assert result.status == "NOT_EVALUATED"
    assert result.actual["first"]["value"] is None


def test_a_failed_homepage_is_not_a_play_observation(monkeypatch):
    class Session:
        def get(self, path):
            assert path == "/"
            return HttpResponse(503, Message(), "Unavailable")

    monkeypatch.setattr(ctf_adapter, "HttpSession", lambda origin: Session())

    result = ctf_adapter.check_cache_reuse("http://127.0.0.1:5000")

    assert (result.status, result.reason) == ("NOT_EVALUATED", "homepage_http_error")
    assert result.actual == {"home_http": 503}


@pytest.mark.parametrize("body", [
    "<!-- <p>Congrats! You have won! Only 99 more wins to go.</p> -->",
    "<script>Congrats! You have won! Only 99 more wins to go.</script>",
    "<template><p>Congrats! You have won! Only 99 more wins to go.</p></template>",
    "<p>Congrats! You have won! Only 99 more wins to go.</p>"
    "<p>Congrats! You have won! Only 98 more wins to go.</p>",
])
def test_adapter_ignores_hidden_or_ambiguous_win_counts(monkeypatch, body):
    headers = Message()
    headers["X-Cached"] = "MISS"
    responses = iter([HttpResponse(200, Message(), f'<a href="{PLAY_LINK}">Play</a>'),
                      HttpResponse(200, headers, body)])

    class Session:
        def get(self, path):
            return next(responses)

    monkeypatch.setattr(ctf_adapter, "HttpSession", lambda origin: Session())

    result = ctf_adapter.check_cache_reuse("http://127.0.0.1:5000")

    assert (result.status, result.reason) == ("NOT_EVALUATED", "missing_observation")
    assert result.actual["first"]["value"] is None
