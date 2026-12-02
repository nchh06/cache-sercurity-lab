import json
from datetime import datetime, timedelta
from email.message import Message
from io import BytesIO
from urllib.error import URLError
from urllib.request import HTTPCookieProcessor, ProxyHandler, Request

import pytest

from tools.cache_security_tester import http
from tools.cache_security_tester.__main__ import main


REVISION = "3379d4a7b36680764a34e7dc817cc3c94c244764"
PLAY_PATH = "/check?uuid=00000000-0000-4000-8000-000000000001"


def arguments(output, url="http://127.0.0.1:5000"):
    return ["--adapter", "cache-it-to-win-it", "--scenario", "cache-reuse", "--url", url,
            "--target-revision", REVISION, "--output-dir", str(output)]


def fake_response(body, cache=None):
    response = BytesIO(body.encode())
    response.status = 200
    response.headers = Message()
    response.headers["Set-Cookie"] = "id=private-cookie"
    if cache is not None:
        response.headers["X-Cached"] = cache
    return response


@pytest.mark.parametrize("url", ["http://192.0.2.1/", "http://user:fake-password@127.0.0.1/",
                                 "http://127.0.0.1:65536/", "http://127.0.0.1/unexpected"])
def test_cli_rejects_non_lab_origins(monkeypatch, tmp_path, capsys, url):
    def reject_request(*handlers):
        pytest.fail("An invalid origin must be rejected before creating an opener")

    monkeypatch.setattr(http, "build_opener", reject_request)
    with pytest.raises(SystemExit) as error:
        main(arguments(tmp_path, url))

    assert error.value.code == 2
    assert not (tmp_path / "results.jsonl").exists()
    assert url not in capsys.readouterr().err


def test_cli_saves_a_pass_without_raw_or_sensitive_data(monkeypatch, tmp_path, capsys):
    body = "<p>Congrats! You have won! Only 99 more wins to go.</p><!-- private-flag -->"
    responses = iter([fake_response(f'<a href="{PLAY_PATH}">Play</a>'),
                      fake_response(body, "MISS"), fake_response(body, "HIT")])
    requested = []

    class Opener:
        def open(self, url, timeout):
            requested.append(url)
            assert timeout > 0
            return next(responses)

    monkeypatch.setattr(http, "build_opener", lambda *handlers: Opener())
    assert main(arguments(tmp_path)) == 0

    report = (tmp_path / "results.jsonl").read_text()
    result = json.loads(report)
    assert result["schema_version"] == 1 and result["target_revision"] == REVISION
    assert result["adapter"] == "cache-it-to-win-it" and result["scenario"] == "cache-reuse"
    assert result["status"] == "PASS" and result["mode"] == "black-box"
    assert result["source"] == "x_cached_header"
    assert datetime.fromisoformat(result["time"]).utcoffset() == timedelta(hours=7)
    assert result["actual"]["first"] == {"http": 200, "cache": "MISS", "value": 99}
    assert result["actual"]["repeat"] == {"http": 200, "cache": "HIT", "value": 99}
    assert requested == ["http://127.0.0.1:5000/", *["http://127.0.0.1:5000" + PLAY_PATH] * 2]
    output = report + capsys.readouterr().out
    assert all(value not in output for value in (PLAY_PATH.split("=")[1], "private-cookie", "private-flag", "<p>"))


def test_cli_reports_json_source_for_ttl_adapter(monkeypatch, tmp_path):
    responses = iter([
        fake_response('{"count": 3, "source": "database"}', "HIT"),
        fake_response('{"count": 3, "source": "cache"}', "MISS"),
    ])

    class Opener:
        def open(self, url, timeout):
            assert url == "http://127.0.0.1:18080/status"
            return next(responses)

    monkeypatch.setattr(http, "build_opener", lambda *handlers: Opener())
    args = arguments(tmp_path, "http://127.0.0.1:18080")
    args[1] = "cache-ttl-demo"

    assert main(args) == 0

    result = json.loads((tmp_path / "results.jsonl").read_text())
    assert result["adapter"] == "cache-ttl-demo"
    assert result["source"] == "response_json_source"
    assert result["actual"]["first"]["cache"] == "MISS"
    assert result["actual"]["repeat"]["cache"] == "HIT"


def test_cli_rejects_unsupported_ttl_scenario_before_http(monkeypatch, tmp_path, capsys):
    def reject_request(*handlers):
        pytest.fail("Unsupported scenarios must be rejected before HTTP")

    monkeypatch.setattr(http, "build_opener", reject_request)
    args = arguments(tmp_path, "http://127.0.0.1:18080")
    args[1] = "cache-ttl-demo"
    args[3] = "unknown-scenario"

    with pytest.raises(SystemExit) as error:
        main(args)

    assert error.value.code == 2
    assert "Available scenarios for cache-ttl-demo: cache-reuse" in capsys.readouterr().err
    assert not (tmp_path / "results.jsonl").exists()


def test_cli_records_connection_failure_without_exception_details(monkeypatch, tmp_path):
    class Opener:
        def open(self, url, timeout):
            raise URLError("private connection detail")

    monkeypatch.setattr(http, "build_opener", lambda *handlers: Opener())
    assert main(arguments(tmp_path)) == 2

    report = (tmp_path / "results.jsonl").read_text()
    result = json.loads(report)
    assert (result["status"], result["reason"]) == ("NOT_EVALUATED", "connection_error")
    assert "private connection detail" not in report


def test_cli_keeps_an_existing_report_and_skips_http(monkeypatch, tmp_path):
    report = tmp_path / "results.jsonl"
    report.write_text("existing report\n")

    def reject_request(*handlers):
        pytest.fail("An existing report must be detected before sending HTTP requests")

    monkeypatch.setattr(http, "build_opener", reject_request)
    assert main(arguments(tmp_path)) == 2
    assert report.read_text() == "existing report\n"


def test_interruption_leaves_no_partial_report(monkeypatch, tmp_path):
    class Opener:
        def open(self, url, timeout):
            raise KeyboardInterrupt

    monkeypatch.setattr(http, "build_opener", lambda *handlers: Opener())

    with pytest.raises(KeyboardInterrupt):
        main(arguments(tmp_path))

    assert list(tmp_path.iterdir()) == []


def test_http_sessions_have_separate_cookie_jars_and_ignore_proxy_settings(monkeypatch):
    observed = []
    monkeypatch.setattr(http, "build_opener", lambda *handlers: observed.append(handlers))

    http.HttpSession("http://127.0.0.1:5000")
    http.HttpSession("http://127.0.0.1:5000")

    jars = [next(h.cookiejar for h in handlers if isinstance(h, HTTPCookieProcessor)) for handlers in observed]
    assert jars[0] is not jars[1]
    assert all(next(h.proxies for h in handlers if isinstance(h, ProxyHandler)) == {} for handlers in observed)


def test_redirect_is_recorded_without_following_location(monkeypatch):
    build_opener = http.build_opener

    class Opener:
        def __init__(self, *handlers):
            self.inner = build_opener(*handlers)

        def open(self, url, timeout):
            headers = Message()
            headers["Location"] = "http://[invalid/"
            return self.inner.error("http", Request(url), BytesIO(b"redirect"), 302, "Found", headers)

    monkeypatch.setattr(http, "build_opener", Opener)
    assert http.HttpSession("http://127.0.0.1:5000").get("/").status == 302
