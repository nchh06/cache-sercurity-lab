import json

from .core import CacheObservation, CaseResult, run_cache_reuse
from .http import HttpSession


CACHE_SIGNAL = "response_json_source"
_CACHE_STATES = {"database": "MISS", "cache": "HIT"}
_WINDOW_SECONDS = 3


def check_cache_reuse(origin: str) -> CaseResult:
    session = HttpSession(origin)

    def observe() -> CacheObservation:
        response = session.get("/status")
        if response.status != 200:
            return CacheObservation(response.status, None, None)
        try:
            body = json.loads(response.body)
        except (ValueError, RecursionError):
            return CacheObservation(response.status, None, None)
        if not isinstance(body, dict):
            return CacheObservation(response.status, None, None)

        source, count = body.get("source"), body.get("count")
        cache = _CACHE_STATES.get(source) if isinstance(source, str) else None
        if cache is None:
            return CacheObservation(response.status, None, None)
        return CacheObservation(response.status, cache, count if type(count) is int else None)

    return run_cache_reuse(observe, window_seconds=_WINDOW_SECONDS)
