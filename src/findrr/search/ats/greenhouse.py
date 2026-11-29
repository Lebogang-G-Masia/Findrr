"""Greenhouse Job Board API adapter (docs.greenhouse.io/job-board.html; GET needs no auth)."""

from typing import Any, Dict, List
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
from findrr.search.location import mentions_south_africa

API = "https://boards-api.greenhouse.io/v1/boards/{board}/jobs?content=true"


class GreenhouseAdapter(AtsAdapter):
    name = "greenhouse"
    # US and EU board hosts; boards-api.greenhouse.io serves boards from both.
    surt_prefixes = (
        "io,greenhouse,boards)/",
        "io,greenhouse,job-boards)/",
        "io,greenhouse,eu,boards)/",
        "io,greenhouse,eu,job-boards)/",
    )
    reserved_segments = ("embed", "v1", "api", "static", "assets", "favicon.ico", "robots.txt")

    def fetch_board(self, board: str) -> BoardSnapshot:
        url = API.format(board=quote(board, safe=""))
        try:
            data = self.client.get_json(url)
        except HttpError as err:
            if err.status == 404:
                raise BoardNotFound(board) from err
            raise
        jobs = data.get("jobs") if isinstance(data, dict) else None
        if not isinstance(jobs, list):
            raise HttpError(url, 200, "unexpected Greenhouse response shape")
        postings = [p for p in (self._posting(board, j) for j in jobs) if p is not None]
        company = next((p.company for p in postings if p.company), None)
        return BoardSnapshot(company_name=company, postings=postings, api_url=url)

    def _posting(self, board: str, job: Dict[str, Any]) -> Any:
        if not isinstance(job, dict) or not job.get("title") or not job.get("absolute_url"):
            return None
        loc = clip((job.get("location") or {}).get("name"))
        offices: List[str] = [
            clip(o.get("location") or o.get("name"))
            for o in (job.get("offices") or [])
            if isinstance(o, dict)
        ]
        texts = [loc, *offices]
        published = job.get("first_published") or job.get("updated_at") or ""
        return AtsPosting(
            ats=self.name,
            board=board,
            posting_id=str(job.get("id", "")),
            title=clip(job.get("title")),
            company=clip(job.get("company_name")) or board,
            location=loc or (offices[0] if offices else ""),
            is_south_africa=mentions_south_africa(texts),
            is_remote="remote" in " ".join(texts).lower(),
            description=html_to_text(job.get("content") or "", escaped=True)[
                :MAX_DESCRIPTION_CHARS
            ],
            public_url=clip(job.get("absolute_url"), 2000),
            apply_url=clip(job.get("absolute_url"), 2000),
            posted_date=str(published)[:10] or None,
            deadline=(
                str(job["application_deadline"])[:10] if job.get("application_deadline") else None
            ),
            extra_locations=[o for o in offices if o],
        )
