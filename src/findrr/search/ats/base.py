"""Common types for official ATS job-board adapters (ADR 0005)."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

from findrr.search.http_client import PoliteHttpClient

MAX_DESCRIPTION_CHARS = 20_000
MAX_FIELD_CHARS = 500


@dataclass
class AtsPosting:
    """One posting as published on an employer's ATS board. All fields are untrusted data."""

    ats: str
    board: str
    posting_id: str
    title: str
    company: str
    location: str
    is_south_africa: bool
    is_remote: bool
    description: str
    public_url: str
    apply_url: Optional[str]
    posted_date: Optional[str]
    deadline: Optional[str] = None
    extra_locations: List[str] = field(default_factory=list)


@dataclass
class BoardSnapshot:
    """Result of one fetch of a board: the evidence the registry stores."""

    company_name: Optional[str]
    postings: List[AtsPosting]
    api_url: str

    @property
    def za_postings(self) -> List[AtsPosting]:
        return [p for p in self.postings if p.is_south_africa]


class BoardNotFound(Exception):
    """The ATS reports that the board does not exist (HTTP 404)."""


def clip(value: Optional[str], limit: int = MAX_FIELD_CHARS) -> str:
    return (value or "").strip()[:limit]


class AtsAdapter(ABC):
    """Reads one ATS's official public job-board endpoint."""

    name: str
    # Common Crawl SURT prefixes whose first path segment is a board name.
    surt_prefixes: Tuple[str, ...]
    # First path segments under those prefixes that are not board names.
    reserved_segments: Tuple[str, ...] = ()

    def __init__(self, client: PoliteHttpClient):
        self.client = client

    @abstractmethod
    def fetch_board(self, board: str) -> BoardSnapshot:
        """Fetch every published posting on the board. Raises BoardNotFound on 404."""

    @staticmethod
    def valid_board_name(board: str) -> bool:
        return bool(board) and len(board) <= 100 and all(c.isalnum() or c in "-_" for c in board)
