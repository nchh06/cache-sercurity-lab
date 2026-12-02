import re
from dataclasses import dataclass
from email.message import Message
from http.client import HTTPException
from http.cookiejar import CookieJar
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPCookieProcessor, HTTPRedirectHandler, ProxyHandler, build_opener


_LOCAL_ORIGIN = re.compile(r"http://(?:127\.0\.0\.1|\[::1\])(?::[0-9]{1,5})?/?")


def local_origin(value: str) -> str:
    if not _LOCAL_ORIGIN.fullmatch(value):
        raise ValueError("Use a loopback HTTP origin such as http://127.0.0.1:5000")
    port = urlsplit(value).port
    if port == 0:
        raise ValueError("Port must be between 1 and 65535")
    return value.rstrip("/")


class _NoRedirect(HTTPRedirectHandler):
    def http_error_302(self, request, response, status, message, headers):
        raise HTTPError(request.full_url, status, message, headers, response)

    http_error_301 = http_error_302
    http_error_303 = http_error_302
    http_error_307 = http_error_302
    http_error_308 = http_error_302


@dataclass(frozen=True)
class HttpResponse:
    status: int
    headers: Message
    body: str


class HttpSession:
    def __init__(self, origin: str):
        self._origin = local_origin(origin)
        self._opener = build_opener(ProxyHandler({}), _NoRedirect(), HTTPCookieProcessor(CookieJar()))

    def get(self, path: str) -> HttpResponse:
        if not path.startswith("/") or path.startswith("//"):
            raise ValueError("Use an origin-relative path")
        try:
            try:
                response = self._opener.open(self._origin + path, timeout=5)
            except HTTPError as error:
                response = error
            with response:
                body = response.read(65536).decode("utf-8", errors="replace")
                return HttpResponse(response.status, response.headers, body)
        except (OSError, HTTPException):
            raise ConnectionError("Unable to read the lab HTTP response") from None
