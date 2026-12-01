"""Record functional observations from a local challenge lab."""

import argparse
from datetime import datetime, timedelta, timezone
from http.client import HTTPException
from http.cookiejar import CookieJar
import json
from pathlib import Path
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPCookieProcessor, HTTPRedirectHandler, ProxyHandler, build_opener


PLAY_LINK = re.compile(
    r'''href=["'](/check\?uuid=[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})["']''',
    re.IGNORECASE,
)
REMAINING_WINS = re.compile(r"Congrats! You have won! Only (\d{1,3}) more wins to go\.")
VIETNAM_TIME = timezone(timedelta(hours=7))
FIRST_WIN = {"http": 200, "x_cached": "MISS", "remaining_wins": 99}
REJECTED = {"http": 400, "error_reported": True, "wins_unchanged": True}
EXPECTED = {
    "F01": {"home_http": [200, 200, 200], "distinct_accounts": True, "account_retained": True},
    "F02": {"home_http": 200, "first": FIRST_WIN, "repeat": {**FIRST_WIN, "x_cached": "HIT"}},
    "F03": {"missing": REJECTED, "malformed": REJECTED},
    "F04": {"home_http": [200, 200], "distinct_accounts": True, "a_first": FIRST_WIN,
            "b_first_after_a": FIRST_WIN},
}


class NoRedirect(HTTPRedirectHandler):
    def http_error_302(self, req, fp, code, msg, headers):
        raise HTTPError(req.full_url, code, msg, headers, fp)

    http_error_301 = http_error_302
    http_error_303 = http_error_302
    http_error_307 = http_error_302
    http_error_308 = http_error_302


class LabSession:
    def __init__(self, base_url):
        self.base_url = base_url
        self.opener = build_opener(ProxyHandler({}), NoRedirect(), HTTPCookieProcessor(CookieJar()))

    def get(self, path):
        try:
            response = self.opener.open(self.base_url + path, timeout=5)
        except HTTPError as error:
            response = error
        with response:
            cache_header = response.headers.get("X-Cached")
            cache = cache_header if cache_header in {"HIT", "MISS"} else None
            return response.status, cache, response.read(65536).decode("utf-8", errors="replace")

    def home(self):
        status, _, body = self.get("/")
        match = PLAY_LINK.search(body) if status == 200 else None
        return status, match.group(1) if match else None

    def play(self, path):
        status, cache, body = self.get(path)
        wins = REMAINING_WINS.search(body)
        return {"http": status, "x_cached": cache, "remaining_wins": int(wins[1]) if wins else None}


def read_f03(path, commit):
    if path is None:
        return {}, "missing_observations"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}, "invalid_observations"
    if not isinstance(data, dict) or data.get("commit") != commit:
        return {}, "invalid_observations"

    actual = {}
    for name in EXPECTED["F03"]:
        entry = data.get(name)
        if not isinstance(entry, dict):
            return actual, "invalid_observations"
        http = entry.get("http")
        error = entry.get("error_reported")
        before, after = entry.get("wins_before"), entry.get("wins_after")
        if type(http) is not int or not 100 <= http <= 599 or type(error) is not bool:
            return actual, "invalid_observations"
        if any(type(count) is not int or count < 0 for count in (before, after)):
            return actual, "invalid_observations"
        actual[name] = {"http": http, "error_reported": error, "wins_unchanged": before == after}
    return actual, None


def observe_live(case, base_url, actual):
    a = LabSession(base_url)
    a_http, a_link = a.home()
    if case == "F02":
        actual["home_http"] = a_http
        if a_link:
            actual["first"] = a.play(a_link)
            actual["repeat"] = a.play(a_link)
        return

    b = LabSession(base_url)
    b_http, b_link = b.home()
    actual["home_http"] = [a_http, b_http]
    actual["distinct_accounts"] = bool(a_link and b_link and a_link != b_link)
    if case == "F01":
        repeat_http, repeat_link = a.home()
        actual["home_http"].append(repeat_http)
        actual["account_retained"] = bool(a_link and a_link == repeat_link)
    elif actual["distinct_accounts"]:
        actual["a_first"] = a.play(a_link)
        actual["b_first_after_a"] = b.play(b_link)


def check(case, base_url, commit, observations):
    actual = {}
    reason = None
    if case == "F03":
        actual, reason = read_f03(observations, commit)
    else:
        try:
            observe_live(case, base_url, actual)
        except (URLError, OSError, HTTPException):
            reason = "connection_error"

    expected = EXPECTED[case]
    status = "NOT_EVALUATED" if reason else "PASS" if actual == expected else "FAIL"
    record = {
        "case": case,
        "commit": commit,
        "time": datetime.now(VIETNAM_TIME).isoformat(timespec="seconds"),
        "source": "recorded" if case == "F03" else "http",
        "expected": expected,
        "actual": actual,
        "status": status,
    }
    if reason:
        record["reason"] = reason
    return record


def local_url(value):
    if not re.fullmatch(r"http://(?:127\.0\.0\.1|\[::1\])(?::[0-9]{1,5})?/?", value):
        raise argparse.ArgumentTypeError("use an HTTP loopback URL such as http://127.0.0.1:5000")
    try:
        port = urlsplit(value).port
    except ValueError:
        port = 0
    if port == 0:
        raise argparse.ArgumentTypeError("port must be between 1 and 65535")
    return value.rstrip("/")


def source_commit(value):
    if not re.fullmatch(r"[0-9a-fA-F]{40}", value):
        raise argparse.ArgumentTypeError("provide the full 40-character Git commit")
    return value.lower()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", type=local_url, required=True)
    parser.add_argument("--commit", type=source_commit, required=True)
    parser.add_argument("--cases", choices=EXPECTED, nargs="+", required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--f03-observations", type=Path)
    args = parser.parse_args(argv)
    exit_codes = {"PASS": 0, "FAIL": 1, "NOT_EVALUATED": 2}
    outcomes = []
    try:
        args.output_dir.mkdir(parents=True, exist_ok=True)
        with (args.output_dir / "results.jsonl").open("x", encoding="utf-8") as output:
            for case in dict.fromkeys(args.cases):
                result = check(case, args.url, args.commit, args.f03_observations)
                output.write(json.dumps(result) + "\n")
                outcomes.append(exit_codes[result["status"]])
                print(f'{case} {result["status"]}')
    except OSError:
        parser.exit(2, "Cannot write results.jsonl. Use a writable directory without an existing report.\n")
    return max(outcomes)


if __name__ == "__main__":
    raise SystemExit(main())
