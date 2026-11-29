"""Workable public jobs endpoint adapter.

Workable documents `www.workable.com/api/accounts/:subdomain` as a public endpoint
(workable.readme.io, "Public Endpoints"). It redirects to the widget endpoint used here,
which apply.workable.com's robots.txt allows. Workable's robots.txt also signals
`ai-train=no`: postings must never be used to train or fine-tune models.
"""

from typing import Any, Dict
from urllib.parse import quote

from findrr.search.ats._html import html_to_text
from findrr.search.ats.base import (
    MAX_DESCRIPTION_CHARS,
    AtsAdapter,
    AtsPosting,
    BoardNotFound,
    BoardSnapshot,
    clip,
)
from findrr.search.http_client import HttpError
from findrr.search.location import COUNTRY_CODE, mentions_south_africa

API = "https://apply.workable.com/api/v1/widget/accounts/{board}?details=true"


class WorkableAdapter(AtsAdapter):
    name = "workable"
    surt_prefixes = ("com,workable,apply)/",)
    reserved_segments = ("api", "j", "static", "assets", "oauth", "favicon.ico", "robots.txt")

    def fetch_board(self, board: str) -> BoardSnapshot:
        url = API.format(board=quote(board, safe=""))
        try:
            data = self.client.get_json(url)
        except HttpError as err:
            if err.status == 404:
                raise BoardNotFound(board) from err
            raise
        if not isinstance(data, dict) or not isinstance(data.get("jobs", []), list):
            raise HttpError(url, 200, "unexpected Workable response shape")
        company = clip(data.get("name")) or None
        postings = [
            p for p in (self._posting(board, company, j) for j in data.get("jobs") or []) if p
        ]
        return BoardSnapshot(company_name=company, postings=postings, api_url=url)

    def _posting(self, board: str, company: Any, job: Dict[str, Any]) -> Any:
        if not isinstance(job, dict) or not job.get("title") or not job.get("url"):
            return None
        locs = [loc for loc in (job.get("locations") or []) if isinstance(loc, dict)]
        codes = {str(loc.get("countryCode") or "").upper() for loc in locs}
        parts = [job.get("city"), job.get("state"), job.get("country")]
        location = ", ".join(clip(p) for p in parts if p)
        extra = [
            ", ".join(clip(loc.get(k)) for k in ("city", "region", "country") if loc.get(k))
            for loc in locs
        ]
        return AtsPosting(
            ats=self.name,
            board=board,
            posting_id=clip(job.get("shortcode")),
            title=clip(job.get("title")),
            company=company or board,
            location=location,
            is_south_africa=COUNTRY_CODE in codes or mentions_south_africa([location, *extra]),
            is_remote=bool(job.get("telecommuting")),
            description=html_to_text(job.get("description") or "")[:MAX_DESCRIPTION_CHARS],
            public_url=clip(job.get("url"), 2000),
            apply_url=clip(job.get("application_url"), 2000) or None,
            posted_date=clip(job.get("published_on") or job.get("created_at"), 10) or None,
            extra_locations=[e for e in extra if e],
        )
