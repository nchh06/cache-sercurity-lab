import re
from dataclasses import replace
from html.parser import HTMLParser

from .core import CacheObservation, CaseResult, run_cache_reuse
from .http import HttpSession


CACHE_SIGNAL = "x_cached_header"
_PLAY_PATH = re.compile(r"/check\?uuid=[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}")
_REMAINING_WINS = re.compile(r"Congrats! You have won! Only ([0-9]{1,3}) more wins to go\.")
_INACTIVE_TAGS = {"script", "style", "template", "noscript"}


class _ChallengePage(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links: set[str] = set()
        self.wins: list[int] = []
        self._inactive: list[str] = []
        self._paragraph: list[str] | None = None

    def handle_starttag(self, tag, attrs):
        if tag in _INACTIVE_TAGS:
            self._inactive.append(tag)
        self._paragraph = None
        if self._inactive:
            return
        if tag == "a":
            for name, value in attrs:
                if name == "href" and value and _PLAY_PATH.fullmatch(value):
                    self.links.add(value)
        elif tag == "p" and not attrs:
            self._paragraph = []

    def handle_data(self, data):
        if self._paragraph is not None:
            self._paragraph.append(data)

    def handle_endtag(self, tag):
        if self._inactive:
            if tag == self._inactive[-1]:
                self._inactive.pop()
            return
        if tag == "p" and self._paragraph is not None:
            remaining = _REMAINING_WINS.fullmatch("".join(self._paragraph).strip())
            if remaining:
                self.wins.append(int(remaining[1]))
        self._paragraph = None


def check_cache_reuse(origin: str) -> CaseResult:
    session = HttpSession(origin)
    play_path = None
    home_http = None

    def observe() -> CacheObservation | None:
        nonlocal play_path, home_http
        if play_path is None:
            home = session.get("/")
            home_http = home.status
            if home.status != 200:
                return None
            page = _ChallengePage()
            page.feed(home.body)
            if len(page.links) != 1:
                return None
            play_path = next(iter(page.links))

        response = session.get(play_path)
        cache = response.headers.get("X-Cached")
        page = _ChallengePage()
        page.feed(response.body)
        return CacheObservation(
            response.status,
            cache if cache in ("HIT", "MISS") else None,
            page.wins[0] if len(page.wins) == 1 else None,
        )

    result = run_cache_reuse(observe)
    if play_path is None and home_http is not None:
        reason = "homepage_http_error" if home_http != 200 else result.reason
        return replace(result, actual={"home_http": home_http}, reason=reason)
    return result
