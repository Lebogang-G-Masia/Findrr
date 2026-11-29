"""Polite HTTP client for official job-board APIs and open data (US-025, BR-004).

Every request:
- is checked against the host's robots.txt first (RFC 9309: a 4xx robots.txt allows all;
  a 5xx or unreachable robots.txt blocks the host for this run);
- carries a plain client identity (never a browser disguise);
- waits a minimum interval since the previous request to the same host;
- reads at most a fixed number of bytes.

Responses are untrusted data. They are parsed, never executed or followed as instructions.
"""

import json
import logging
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Optional, Tuple

from findrr import config
from findrr.search.robots import RobotsRules

logger = logging.getLogger(__name__)

MAX_RESPONSE_BYTES = 20_000_000

# Narrow, documented robots.txt exceptions. Each one cites the site's own statement.
# data.commoncrawl.org's robots.txt reads: "this disallow is for crawlers. of course you
# are welcome to download our data via https." Findrr only downloads index files there.
ROBOTS_EXCEPTIONS: Dict[str, Tuple[str, ...]] = {
    "data.commoncrawl.org": ("/cc-index/",),
}


class RobotsDisallowed(Exception):
    """The host's robots.txt does not allow this URL for Findrr's user agent."""


class HttpError(Exception):
    """A request failed (network error or HTTP error status)."""

    def __init__(self, url: str, status: Optional[int], message: str):
        super().__init__(f"{message} ({url})")
        self.url = url
        self.status = status


class RateLimited(HttpError):
    """The host answered 429. Findrr stops sending to that host for the rest of the run."""


@dataclass
class HttpResponse:
    url: str
    status: int
    body: bytes
    headers: Dict[str, str] = field(default_factory=dict)


Transport = Callable[[str, Dict[str, str], float], HttpResponse]


def _urllib_transport(url: str, headers: Dict[str, str], timeout: float) -> HttpResponse:
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read(MAX_RESPONSE_BYTES + 1)
            hdrs = {k.lower(): v for k, v in resp.headers.items()}
            return HttpResponse(url=resp.geturl(), status=resp.status, body=body, headers=hdrs)
    except urllib.error.HTTPError as err:
        return HttpResponse(url=url, status=err.code, body=b"")
    except (urllib.error.URLError, TimeoutError, OSError) as err:
        raise HttpError(url, None, f"network error: {type(err).__name__}") from err


class PoliteHttpClient:
    """Robots-respecting, rate-limited HTTP client. Thread-safe."""

    def __init__(
        self,
        user_agent: Optional[str] = None,
        min_interval: Optional[float] = None,
        timeout: Optional[float] = None,
        transport: Optional[Transport] = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.user_agent = user_agent or config.http_user_agent()
        self.min_interval = config.http_min_interval() if min_interval is None else min_interval
        self.timeout = timeout or config.http_timeout()
        self._transport = transport or _urllib_transport
        self._sleep = sleep
        self._clock = clock
        self._robots: Dict[str, Optional[RobotsRules]] = {}
        self._last_request: Dict[str, float] = {}
        self._host_locks: Dict[str, threading.Lock] = {}
        self._lock = threading.Lock()
        self._rate_limited_hosts: set = set()

    # -- public API -------------------------------------------------------------------
    def get_json(self, url: str) -> Any:
        resp = self._get(url, {"Accept": "application/json"})
        try:
            return json.loads(resp.body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as err:
            raise HttpError(url, resp.status, "response is not valid JSON") from err

    def get_bytes(self, url: str, byte_range: Optional[Tuple[int, int]] = None) -> bytes:
        headers = {}
        if byte_range is not None:
            headers["Range"] = f"bytes={byte_range[0]}-{byte_range[1]}"
        return self._get(url, headers).body

    def get_total_size(self, url: str) -> int:
        """Total size of a resource, from the Content-Range of a one-byte range request."""
        resp = self._get(url, {"Range": "bytes=0-0"})
        content_range = resp.headers.get("content-range", "")
        total = content_range.rsplit("/", 1)[-1]
        if not total.isdigit():
            raise HttpError(url, resp.status, "server did not report a total size")
        return int(total)

    def is_allowed(self, url: str) -> bool:
        parts = urllib.parse.urlsplit(url)
        host = (parts.hostname or "").lower()
        path = parts.path or "/"
        if any(path.startswith(p) for p in ROBOTS_EXCEPTIONS.get(host, ())):
            return True
        parser = self._robots_for(parts.scheme, parts.netloc)
        if parser is None:
            return False
        return parser.can_fetch(url)

    # -- internals --------------------------------------------------------------------
    def is_rate_limited(self, url: str) -> bool:
        return (urllib.parse.urlsplit(url).hostname or "").lower() in self._rate_limited_hosts

    def _get(self, url: str, extra_headers: Dict[str, str]) -> HttpResponse:
        if not url.startswith("https://"):
            raise HttpError(url, None, "only https URLs are fetched")
        if self.is_rate_limited(url):
            raise RateLimited(url, 429, "host rate-limited Findrr earlier in this run; not sent")
        if not self.is_allowed(url):
            logger.warning("robots.txt disallows %s; not fetched", url)
            raise RobotsDisallowed(url)
        resp = self._send(url, extra_headers)
        if resp.url != url and not self.is_allowed(resp.url):
            logger.warning("redirect target %s is disallowed by robots.txt; discarded", resp.url)
            raise RobotsDisallowed(resp.url)
        if len(resp.body) > MAX_RESPONSE_BYTES:
            raise HttpError(url, resp.status, "response exceeds the size limit")
        if resp.status == 429:
            host = (urllib.parse.urlsplit(url).hostname or "").lower()
            with self._lock:
                self._rate_limited_hosts.add(host)
            logger.warning("%s returned 429; no further requests to it in this run", host)
            raise RateLimited(url, 429, "HTTP 429 (rate limited)")
        if resp.status not in (200, 206):
            raise HttpError(url, resp.status, f"HTTP {resp.status}")
        return resp

    def _send(self, url: str, extra_headers: Dict[str, str]) -> HttpResponse:
        host = (urllib.parse.urlsplit(url).hostname or "").lower()
        with self._lock:
            host_lock = self._host_locks.setdefault(host, threading.Lock())
        with host_lock:
            last = self._last_request.get(host)
            if last is not None:
                wait = self.min_interval - (self._clock() - last)
                if wait > 0:
                    self._sleep(wait)
            headers = {"User-Agent": self.user_agent, **extra_headers}
            try:
                return self._transport(url, headers, self.timeout)
            finally:
                self._last_request[host] = self._clock()

    def _robots_for(self, scheme: str, netloc: str) -> Optional[RobotsRules]:
        key = f"{scheme}://{netloc}".lower()
        with self._lock:
            if key in self._robots:
                return self._robots[key]
        robots_url = key + "/robots.txt"
        product = self.user_agent.split("/", 1)[0].strip()
        rules: Optional[RobotsRules]
        try:
            resp = self._send(robots_url, {})
            if resp.status == 200:
                rules = RobotsRules.parse(resp.body.decode("utf-8", "replace"), product)
            elif 400 <= resp.status < 500:
                rules = RobotsRules.allow_all()  # RFC 9309: unavailable robots.txt allows all
            else:
                logger.warning(
                    "robots.txt at %s returned %d; host blocked", robots_url, resp.status
                )
                rules = None
        except HttpError as err:
            logger.warning("robots.txt at %s unreachable (%s); host blocked", robots_url, err)
            rules = None
        with self._lock:
            self._robots[key] = rules
        return rules
