import json
import os
import time
from urllib.request import urlopen


def read_status():
    url = os.environ.get("DEMO_URL", "http://web:8080/status")
    with urlopen(url, timeout=2) as response:
        return json.load(response)


def main():
    try:
        first = read_status()
    except OSError as exc:
        raise SystemExit(f"Could not read status from the demo: {exc}") from exc
    assert first == {"count": 3, "source": "database"}, first
    print(f"First read: {first}", flush=True)

    # A delayed client can miss the first cache window. Each miss refills it.
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        cached = read_status()
        if cached == {"count": 3, "source": "cache"}:
            break
        assert cached == first, cached
    else:
        raise AssertionError("No cache hit observed")
    print(f"Cache hit: {cached}", flush=True)

    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        result = read_status()
        if result == first:
            print(f"After TTL: {result}", flush=True)
            return
        assert result == cached, result
        time.sleep(0.25)
    raise AssertionError("Cache did not expire")


if __name__ == "__main__":
    main()
