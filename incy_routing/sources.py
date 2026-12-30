"""Constrain remote config dependencies and redirects before issuing a request."""

from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

PROVIDERS = frozenset(
    {
        "github.com",
        "raw.githubusercontent.com",
        "cdn.jsdelivr.net",
        "fastly.jsdelivr.net",
        "gcore.jsdelivr.net",
    }
)


def check_url(url: str, origin: str, *, redirect: bool = False) -> None:
    parts = urlsplit(url)
    host = parts.netloc.lower()
    allowed = host in PROVIDERS or host == origin.lower()
    if redirect and host == "release-assets.githubusercontent.com":
        allowed = True
    if parts.scheme != "https" or not parts.hostname or parts.username is not None or not allowed:
        raise ValueError("untrusted upstream URL")


class CheckedRedirect(HTTPRedirectHandler):
    def __init__(self, origin: str):
        self.origin = origin

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check_url(newurl, self.origin, redirect=True)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def open_url(url: str, timeout: int, config_origin: str = ""):
    origin = urlsplit(url).netloc
    check_url(url, origin)
    opener = build_opener(CheckedRedirect(config_origin or origin))
    return opener.open(Request(url, headers={"User-Agent": "incy-routing"}), timeout=timeout)
