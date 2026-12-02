from collections.abc import Callable, Mapping
from dataclasses import dataclass
from time import monotonic
from typing import Literal


@dataclass(frozen=True)
class CacheObservation:
    http: int
    cache: Literal["HIT", "MISS"] | None
    value: int | None


@dataclass(frozen=True)
class RejectionObservation:
    http: int | None
    error_reported: bool | None
    wins_before: int | None
    wins_after: int | None


@dataclass(frozen=True)
class CaseResult:
    status: Literal["PASS", "FAIL", "NOT_EVALUATED"]
    expected: dict[str, object]
    actual: dict[str, object]
    reason: str | None = None


def _cache_fields(observation: CacheObservation) -> dict[str, object]:
    cache = observation.cache if observation.cache in ("HIT", "MISS") else None
    return {"http": observation.http, "cache": cache, "value": observation.value}


def run_cache_reuse(
    observe: Callable[[], CacheObservation | None], *, window_seconds: float | None = None,
) -> CaseResult:
    expected = {
        "first": {"http": 200, "cache": "MISS"},
        "repeat": {"http": 200, "cache": "HIT"},
        "value_unchanged": True,
    }
    actual = {}
    started = monotonic()
    try:
        first = observe()
        if first is None:
            return CaseResult("NOT_EVALUATED", expected, actual, "missing_observation")
        first_fields = _cache_fields(first)
        actual["first"] = first_fields
        if first.http != 200:
            return CaseResult("FAIL", expected, actual)
        if first.cache == "HIT":
            return CaseResult("NOT_EVALUATED", expected, actual, "fixture_not_cold")
        if first_fields["cache"] is None or first.value is None:
            return CaseResult("NOT_EVALUATED", expected, actual, "missing_observation")
        repeat = observe()
    except ConnectionError:
        return CaseResult("NOT_EVALUATED", expected, actual, "connection_error")

    if repeat is None:
        return CaseResult("NOT_EVALUATED", expected, actual, "missing_observation")
    same_value = None if repeat.value is None else first.value == repeat.value
    repeat_fields = _cache_fields(repeat)
    actual["repeat"] = repeat_fields
    actual["value_unchanged"] = same_value
    if repeat.http != 200:
        return CaseResult("FAIL", expected, actual)
    if window_seconds is not None and monotonic() - started >= window_seconds:
        return CaseResult("NOT_EVALUATED", expected, actual, "observation_window_elapsed")
    if repeat.cache == "MISS" or same_value is False:
        return CaseResult("FAIL", expected, actual)
    if repeat_fields["cache"] is None or same_value is None:
        return CaseResult("NOT_EVALUATED", expected, actual, "missing_observation")
    return CaseResult("PASS", expected, actual)


def evaluate_rejection(observations: Mapping[str, RejectionObservation]) -> CaseResult:
    expected = {"http": 400, "error_reported": True, "wins_unchanged": True}
    actual = {}
    for name, observation in observations.items():
        before, after = observation.wins_before, observation.wins_after
        unchanged = None if before is None or after is None else before == after
        actual[name] = {
            "http": observation.http,
            "error_reported": observation.error_reported,
            "wins_before": before,
            "wins_after": after,
            "wins_unchanged": unchanged,
        }

    missing = not actual
    for observation in actual.values():
        for field, required in expected.items():
            value = observation[field]
            if value is None:
                missing = True
            elif value != required:
                return CaseResult("FAIL", expected, actual)

    if missing:
        return CaseResult("NOT_EVALUATED", expected, actual, "missing_observation")
    return CaseResult("PASS", expected, actual)
