from dataclasses import asdict

import pytest

from tools.cache_security_tester import core
from tools.cache_security_tester.core import (
    CacheObservation,
    RejectionObservation,
    evaluate_rejection,
    run_cache_reuse,
)


FIRST_READ = CacheObservation(200, "MISS", 0)
REPEAT_READ = CacheObservation(200, "HIT", 0)


def reads(*observations):
    stream = iter(observations)
    return lambda: next(stream)


def test_cache_reuse_passes_with_same_value():
    result = run_cache_reuse(reads(FIRST_READ, REPEAT_READ))

    assert result.status == "PASS"
    assert result.reason is None
    assert result.expected["repeat"] == {"http": 200, "cache": "HIT"}
    assert result.actual == {
        "first": asdict(FIRST_READ),
        "repeat": asdict(REPEAT_READ),
        "value_unchanged": True,
    }


@pytest.mark.parametrize("repeat", [
    CacheObservation(200, "HIT", 1),
    CacheObservation(200, "MISS", 0),
    CacheObservation(503, None, None),
    CacheObservation(200, None, 1),
])
def test_cache_reuse_fails_on_observed_mismatch(repeat):
    result = run_cache_reuse(reads(FIRST_READ, repeat))

    assert result.status == "FAIL"
    assert result.actual["repeat"] == asdict(repeat)


@pytest.mark.parametrize(("first", "repeat"), [
    (CacheObservation(200, None, 0), REPEAT_READ),
    (FIRST_READ, CacheObservation(200, None, 0)),
    (FIRST_READ, CacheObservation(200, "HIT", None)),
])
def test_cache_reuse_needs_required_observations(first, repeat):
    result = run_cache_reuse(reads(first, repeat))

    assert result.status == "NOT_EVALUATED"
    assert result.reason == "missing_observation"


def test_cache_reuse_treats_an_unknown_signal_as_missing():
    result = run_cache_reuse(reads(FIRST_READ, CacheObservation(200, "unknown", 0)))

    assert result.status == "NOT_EVALUATED"
    assert result.reason == "missing_observation"
    assert result.actual["repeat"]["cache"] is None


@pytest.mark.parametrize("observations", [(None,), (FIRST_READ, None)])
def test_cache_reuse_handles_unavailable_play_observations(observations):
    result = run_cache_reuse(reads(*observations))

    assert (result.status, result.reason) == ("NOT_EVALUATED", "missing_observation")
    expected_actual = {"first": asdict(FIRST_READ)} if len(observations) == 2 else {}
    assert result.actual == expected_actual


def test_cache_reuse_reports_first_http_error_without_repeating():
    first = CacheObservation(503, None, None)
    result = run_cache_reuse(reads(first))

    assert result.status == "FAIL"
    assert result.actual["first"] == asdict(first)
    assert "repeat" not in result.actual


def test_cache_reuse_preserves_observations_before_connection_error():
    observations = reads(FIRST_READ)

    def observe():
        try:
            return observations()
        except StopIteration:
            raise ConnectionError("internal connection details") from None

    result = run_cache_reuse(observe)

    assert result.status == "NOT_EVALUATED"
    assert result.reason == "connection_error"
    assert result.actual == {"first": asdict(FIRST_READ)}
    assert "internal connection details" not in repr(result)


def test_cache_reuse_requires_cold_start():
    result = run_cache_reuse(reads(REPEAT_READ))

    assert result.status == "NOT_EVALUATED"
    assert result.reason == "fixture_not_cold"
    assert "repeat" not in result.actual


@pytest.mark.parametrize(("seconds", "expected_status"), [(2.99, "PASS"), (3, "NOT_EVALUATED")])
def test_cache_reuse_checks_observation_window(monkeypatch, seconds, expected_status):
    clock = iter([10, 10 + seconds])
    monkeypatch.setattr(core, "monotonic", lambda: next(clock))

    result = run_cache_reuse(reads(FIRST_READ, REPEAT_READ), window_seconds=3)

    assert result.status == expected_status
    if expected_status == "NOT_EVALUATED":
        assert result.reason == "observation_window_elapsed"
        assert result.actual["repeat"] == asdict(REPEAT_READ)


def test_rejection_preserves_counter():
    result = evaluate_rejection({"example": RejectionObservation(400, True, 0, 0)})

    assert result.status == "PASS"
    assert result.actual["example"] == {
        "http": 400, "error_reported": True, "wins_before": 0,
        "wins_after": 0, "wins_unchanged": True,
    }


@pytest.mark.parametrize("observation", [
    RejectionObservation(400, True, 0, 1),
    RejectionObservation(200, True, None, None),
    RejectionObservation(400, False, 0, 0),
])
def test_rejection_fails_on_observed_mismatch(observation):
    result = evaluate_rejection({"example": observation})

    assert result.status == "FAIL"


@pytest.mark.parametrize("observations", [
    {},
    {"example": RejectionObservation(400, True, 0, None)},
    {"example": RejectionObservation(400, True, None, 0)},
    {"example": RejectionObservation(400, None, 0, 0)},
])
def test_rejection_needs_evidence_of_each_required_condition(observations):
    result = evaluate_rejection(observations)

    assert result.status == "NOT_EVALUATED"
    assert result.reason == "missing_observation"


def test_known_rejection_mismatch_is_retained_with_missing_observations_elsewhere():
    result = evaluate_rejection({
        "first": RejectionObservation(400, True, 0, None),
        "second": RejectionObservation(400, True, 0, 1),
    })

    assert result.status == "FAIL"
    assert result.actual["first"]["wins_unchanged"] is None
    assert result.actual["second"]["wins_unchanged"] is False
