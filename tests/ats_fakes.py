"""Shared fakes for ATS discovery tests (no network)."""

from typing import Dict, List, Optional

from findrr.search.ats import AtsAdapter, AtsPosting, BoardNotFound, BoardSnapshot
from findrr.search.http_client import HttpError, HttpResponse


def posting(
    title: str,
    board: str = "acme",
    company: str = "Acme",
    location: str = "Cape Town, South Africa",
    za: bool = True,
    remote: bool = False,
    pid: str = "1",
    posted: Optional[str] = "2026-11-01",
    deadline: Optional[str] = None,
    description: str = "Build services with Python and SQL.",
    ats: str = "greenhouse",
) -> AtsPosting:
    return AtsPosting(
        ats=ats,
        board=board,
        posting_id=pid,
        title=title,
        company=company,
        location=location,
        is_south_africa=za,
        is_remote=remote,
        description=description,
        public_url=f"https://job-boards.greenhouse.io/{board}/jobs/{pid}",
        apply_url=f"https://job-boards.greenhouse.io/{board}/jobs/{pid}",
        posted_date=posted,
        deadline=deadline,
    )


class FakeAdapter(AtsAdapter):
    """Serves fixed boards. `boards[name]` is a list of postings, BoardNotFound or HttpError."""

    surt_prefixes = ("io,greenhouse,boards)/",)

    def __init__(self, name: str = "greenhouse", boards: Optional[Dict[str, object]] = None):
        self.name = name
        self.boards = boards or {}
        self.calls: List[str] = []

    def fetch_board(self, board: str) -> BoardSnapshot:
        self.calls.append(board)
        value = self.boards.get(board, BoardNotFound(board))
        if isinstance(value, Exception):
            raise value
        return BoardSnapshot(company_name=board.title(), postings=list(value), api_url="x")


def http_error(status: int = 500) -> HttpError:
    return HttpError("https://x", status, f"HTTP {status}")


class FakeTransport:
    """Maps URL -> HttpResponse (or a callable). Records requests and headers."""

    def __init__(self, routes: Dict[str, object]):
        self.routes = routes
        self.requests: List[tuple] = []

    def __call__(self, url, headers, timeout):
        self.requests.append((url, dict(headers)))
        value = self.routes.get(url)
        if callable(value):
            value = value(url, headers)
        if value is None:
            return HttpResponse(url=url, status=404, body=b"")
        if isinstance(value, Exception):
            raise value
        if not value.url:
            value = HttpResponse(
                url=url, status=value.status, body=value.body, headers=value.headers
            )
        return value


def ok(body, url: str = "", status: int = 200, headers: Optional[dict] = None) -> HttpResponse:
    data = body if isinstance(body, bytes) else body.encode()
    return HttpResponse(url=url, status=status, body=data, headers=headers or {})
