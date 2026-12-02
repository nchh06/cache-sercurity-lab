import json
from email.message import Message
from io import BytesIO
from urllib.error import HTTPError, URLError
from urllib.request import Request, build_opener

import pytest

functional_check = pytest.importorskip("tools.functional_check", reason="Phase 6 CLI archived", exc_type=ModuleNotFoundError)


COMMIT = "3379d4a7b36680764a34e7dc817cc3c94c244764"
ACCOUNT = "00000000-0000-4000-8000-000000000001"
FAKE_COOKIE = "test-cookie-do-not-export"


def response(body, cache=None):
    result = BytesIO(body.encode())
    result.status = 200
    result.headers = Message()
    result.headers["Set-Cookie"] = f"id={FAKE_COOKIE}"
    if cache:
        result.headers["X-Cached"] = cache
    return result


def run_check(tmp_path, *args):
    return functional_check.main([
        "--url", "http://127.0.0.1:5000", "--commit", COMMIT,
        "--output-dir", str(tmp_path), *args,
    ])


@pytest.mark.parametrize(("repeat_cache", "status", "exit_code"), [
    ("HIT", "PASS", 0),
    ("MISS", "FAIL", 1),
    (None, "NOT_EVALUATED", 2),
])
def test_f02_report_distinguishes_outcomes(
    monkeypatch, tmp_path, repeat_cache, status, exit_code,
):
    responses = iter([
        response(f'<a href="/check?uuid={ACCOUNT}">Check</a>'),
        response("<p>Congrats! You have won! Only 99 more wins to go.</p>", "MISS"),
        response("<p>Congrats! You have won! Only 99 more wins to go.</p>", repeat_cache)
        if repeat_cache else URLError("unreachable"),
    ])

    class FakeOpener:
        def open(self, url, timeout):
            result = next(responses)
            if isinstance(result, URLError):
                raise result
            return result

    monkeypatch.setattr(functional_check, "build_opener", lambda *handlers: FakeOpener())
    assert run_check(tmp_path, "--cases", "F02") == exit_code

    report = (tmp_path / "results.jsonl").read_text()
    assert FAKE_COOKIE not in report and ACCOUNT not in report
    assert "unreachable" not in report
    record = json.loads(report)
    assert record["case"] == "F02" and record["commit"] == COMMIT
    assert record["status"] == status
    assert record["expected"]["repeat"]["x_cached"] == "HIT"
    assert record["actual"]["first"]["remaining_wins"] == 99
    if repeat_cache:
        assert record["actual"]["repeat"]["x_cached"] == repeat_cache
    else:
        assert record["reason"] == "connection_error"


def test_f03_reads_recorded_result_without_network(monkeypatch, tmp_path):
    source = tmp_path / "recorded.json"
    source.write_text(json.dumps({
        "commit": COMMIT,
        "missing": {"http": 400, "error_reported": True, "wins_before": 4, "wins_after": 4},
        "malformed": {"http": 200, "error_reported": True, "wins_before": 4, "wins_after": 4,
                      "cookie": FAKE_COOKIE},
    }))

    def reject_network(*handlers):
        pytest.fail("F03 must use recorded observations")

    monkeypatch.setattr(functional_check, "build_opener", reject_network)
    assert run_check(tmp_path, "--cases", "F03", "--f03-observations", str(source)) == 1
    report = (tmp_path / "results.jsonl").read_text()
    assert FAKE_COOKIE not in report
    record = json.loads(report)
    assert record["status"] == "FAIL"
    assert record["source"] == "recorded"
    assert record["actual"]["malformed"]["http"] == 200


def test_f03_collects_new_measurements_without_a_report_or_docker(monkeypatch, tmp_path):
    def reject_network(*handlers):
        pytest.fail("F03 uses the patched Flask test client")

    monkeypatch.setattr(functional_check, "build_opener", reject_network)
    assert functional_check.main([
        "--commit", COMMIT, "--cases", "F03", "--output-dir", str(tmp_path),
    ]) == 0

    report = (tmp_path / "results.jsonl").read_text()
    record = json.loads(report)
    assert record["status"] == "PASS"
    assert record["source"] == "patched_flask_test_client"
    assert record["actual"] == record["expected"]
    for case in ("missing", "malformed"):
        assert record["measurements"][case] == {"wins_before": 0, "wins_after": 0, "x_cached": None}


def test_f03_reports_missing_source_as_not_evaluated(monkeypatch, tmp_path):
    monkeypatch.setenv("CTF_UPSTREAM_REPO", str(tmp_path / "missing"))
    assert run_check(tmp_path, "--cases", "F03") == 2

    record = json.loads((tmp_path / "results.jsonl").read_text())
    assert record["status"] == "NOT_EVALUATED"
    assert record["reason"] == "missing_upstream"


def test_cli_rejects_non_loopback_url(tmp_path):
    with pytest.raises(SystemExit) as raised:
        functional_check.main([
            "--url", "http://192.0.2.1", "--commit", COMMIT,
            "--cases", "F02", "--output-dir", str(tmp_path),
        ])
    assert raised.value.code == 2
    assert not (tmp_path / "results.jsonl").exists()


def test_redirect_is_an_http_result_even_with_an_invalid_location():
    opener = build_opener(functional_check.NoRedirect())
    request = Request("http://127.0.0.1:5000/")
    headers = Message()
    headers["Location"] = "http://[invalid/"

    with pytest.raises(HTTPError) as raised:
        opener.error("http", request, BytesIO(), 302, "Found", headers)

    assert raised.value.code == 302


def test_win_count_requires_a_win_response(monkeypatch):
    session = functional_check.LabSession("http://127.0.0.1:5000")
    monkeypatch.setattr(session, "get", lambda path: (200, "MISS", "Error. Only 99 more wins to go."))

    assert session.play(f"/check?uuid={ACCOUNT}")["remaining_wins"] is None
