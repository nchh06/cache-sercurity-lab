import json
import os
import socket
import sqlite3
from hashlib import sha256
from pathlib import Path
from uuid import UUID

import pytest

from tools.cache_security_tester import patched_fixture
from tools.cache_security_tester.__main__ import main
from tools.cache_security_tester.core import RejectionObservation


REVISION = "3379d4a7b36680764a34e7dc817cc3c94c244764"


def arguments(output, revision=REVISION):
    return ["--adapter", "cache-it-to-win-it", "--scenario", "input-rejection",
            "--target-revision", revision, "--output-dir", str(output)]


def read_report(output):
    return json.loads((output / "results.jsonl").read_text())


@pytest.fixture
def local_upstream():
    pytest.importorskip("flask_caching")
    checkout = Path(os.environ.get("CTF_UPSTREAM_REPO", "~/ctf-upstream/lactf-archive")).expanduser()
    if not checkout.is_dir():
        pytest.skip("A local challenge checkout is required for this integration test")


def test_cli_collects_both_rejection_observations_in_process(tmp_path, monkeypatch, local_upstream):
    def reject_network(*args, **kwargs):
        pytest.fail("The patched fixture must not open a network connection")

    monkeypatch.setattr(socket.socket, "connect", reject_network)
    monkeypatch.setattr(socket.socket, "connect_ex", reject_network)

    run_git = patched_fixture.subprocess.run

    def require_offline_git(command, **kwargs):
        if "cat-file" in command:
            assert kwargs["env"]["GIT_NO_LAZY_FETCH"] == "1"
            assert kwargs["env"]["GIT_ALLOW_PROTOCOL"] == ""
        return run_git(command, **kwargs)

    monkeypatch.setattr(patched_fixture.subprocess, "run", require_offline_git)

    assert main(arguments(tmp_path)) == 0

    report = read_report(tmp_path)
    assert report["status"] == "PASS" and report["mode"] == "white-box"
    assert report["source"] == "patched_flask_test_client"
    assert report["target_revision"] == REVISION
    assert report["patch_sha256"] == sha256(patched_fixture._PATCH.read_bytes()).hexdigest()
    assert set(report["actual"]) == {"missing", "malformed"}
    for result in report["actual"].values():
        assert result == {
            "http": 400, "error_reported": True, "wins_before": 0,
            "wins_after": 0, "wins_unchanged": True,
        }


def test_cli_reports_missing_counter_as_not_evaluated(tmp_path, monkeypatch, local_upstream):
    monkeypatch.setattr(patched_fixture, "_wins", lambda database, account: None)

    assert main(arguments(tmp_path)) == 2

    report = read_report(tmp_path)
    assert (report["status"], report["reason"]) == ("NOT_EVALUATED", "missing_observation")
    assert all(result["http"] == 400 for result in report["actual"].values())
    assert all(result["wins_unchanged"] is None for result in report["actual"].values())


def test_counter_read_error_preserves_http_and_the_other_case(tmp_path, monkeypatch, local_upstream):
    original = patched_fixture._wins
    reads = iter((False, True, False, False))

    def read_counter(database, account):
        if next(reads):
            raise sqlite3.OperationalError("private database detail")
        return original(database, account)

    monkeypatch.setattr(patched_fixture, "_wins", read_counter)

    assert main(arguments(tmp_path)) == 2
    report = read_report(tmp_path)
    assert (report["status"], report["reason"]) == ("NOT_EVALUATED", "missing_observation")
    assert report["actual"]["missing"]["http"] == 400
    assert report["actual"]["missing"]["error_reported"] is True
    assert report["actual"]["missing"]["wins_before"] == 0
    assert report["actual"]["missing"]["wins_after"] is None
    assert report["actual"]["malformed"]["wins_unchanged"] is True
    assert "private database detail" not in json.dumps(report)


@pytest.mark.parametrize(("after", "status", "exit_code"), [(0, "NOT_EVALUATED", 2), (1, "FAIL", 1)])
def test_fixture_error_does_not_prevent_evaluation_of_the_other_case(
    tmp_path, monkeypatch, after, status, exit_code,
):
    monkeypatch.setattr(patched_fixture, "_prepare_patched_source", lambda directory, revision: (None, "a" * 64))

    def observe(app_path, query):
        if not query:
            raise patched_fixture._FixtureUnavailable("fixture_database_error")
        return RejectionObservation(400, True, 0, after)

    monkeypatch.setattr(patched_fixture, "_observe_rejection", observe)

    assert main(arguments(tmp_path)) == exit_code
    report = read_report(tmp_path)
    assert report["status"] == status
    assert report["actual"]["missing"]["http"] is None
    assert report["actual"]["malformed"]["wins_after"] == after


def test_cli_reports_unavailable_checkout_without_leaking_path(tmp_path, monkeypatch):
    monkeypatch.setenv("CTF_UPSTREAM_REPO", str(tmp_path / "private-missing-checkout"))

    assert main(arguments(tmp_path)) == 2

    report = read_report(tmp_path)
    assert (report["status"], report["reason"]) == ("NOT_EVALUATED", "missing_upstream")
    assert report["actual"] == {}
    assert "private-missing-checkout" not in json.dumps(report)


def test_cli_does_not_run_source_when_the_patch_cannot_be_applied(tmp_path, monkeypatch, local_upstream):
    bad_patch = tmp_path / "bad.patch"
    bad_patch.write_text("invalid patch\n")
    monkeypatch.setattr(patched_fixture, "_PATCH", bad_patch)

    def reject_execution(*args):
        pytest.fail("Unpatched source must not run")

    monkeypatch.setattr(patched_fixture, "_observe_rejection", reject_execution)

    assert main(arguments(tmp_path / "output")) == 2
    report = read_report(tmp_path / "output")
    assert (report["status"], report["reason"]) == ("NOT_EVALUATED", "patch_setup_error")
    assert "patch_sha256" not in report


def test_fixture_counter_records_a_normal_account_update(tmp_path, monkeypatch, local_upstream):
    account = UUID("00000000-0000-4000-8000-000000000001")
    monkeypatch.setattr(patched_fixture, "uuid4", lambda: account)
    app_path, _ = patched_fixture._prepare_patched_source(tmp_path, REVISION)

    observation = patched_fixture._observe_rejection(app_path, {"uuid": str(account)})

    assert observation.http == 200
    assert (observation.wins_before, observation.wins_after) == (0, 1)


def test_cli_rejects_a_url_for_the_in_process_scenario(tmp_path, capsys):
    with pytest.raises(SystemExit) as error:
        main(arguments(tmp_path) + ["--url", "http://127.0.0.1:5000"])

    assert error.value.code == 2
    assert "--url" in capsys.readouterr().err
    assert not (tmp_path / "results.jsonl").exists()
