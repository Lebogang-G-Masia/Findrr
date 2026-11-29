"""ATS job-board registry models (US-025, D-013)."""

from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel


class BoardStatus(str, Enum):
    """Registry status of a board, set only from a live check (the evidence)."""

    CANDIDATE = "CANDIDATE"  # listed by Common Crawl; not yet checked
    ACTIVE = "ACTIVE"  # live, and had South African postings when last checked
    NO_LOCAL_POSTINGS = "NO_LOCAL_POSTINGS"  # live, but no South African postings
    NOT_FOUND = "NOT_FOUND"  # the ATS reported the board does not exist; dropped
    ERROR = "ERROR"  # the last check failed; retried at the next check


class AtsBoard(BaseModel):
    ats: str
    board: str
    status: BoardStatus = BoardStatus.CANDIDATE
    company_name: Optional[str] = None
    source: str  # where the board name came from, e.g. "commoncrawl:CC-MAIN-2026-47"
    first_seen_at: datetime
    last_checked_at: Optional[datetime] = None
    total_postings: Optional[int] = None
    local_postings: Optional[int] = None
    last_error: Optional[str] = None
