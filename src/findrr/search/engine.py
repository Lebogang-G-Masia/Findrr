"""Job discovery engines (Module 4, NFR-010).

`AtsDiscoveryEngine` discovers postings from the verified ATS job boards in the registry
(ADR 0005, D-013). Google Search via Selenium was withdrawn by D-002.
"""

import logging
from abc import ABC, abstractmethod
from datetime import date, datetime, timezone
from typing import Dict, List, Optional, Tuple

from findrr.db.repository import BoardRepository
from findrr.models.board import BoardStatus
from findrr.models.posting import DiscoveryMetrics, JobPostingCreate, PostingAvailability
from findrr.search.ats import AtsAdapter, AtsPosting, BoardSnapshot
from findrr.search.location import location_matches_targets
from findrr.search.posting_parser import compute_content_hash, extract_skills_keywords
from findrr.search.title_match import title_matches

logger = logging.getLogger(__name__)

NO_BOARDS_MESSAGE = (
    "No verified job boards are in the registry yet. Run 'findrr boards refresh' and then "
    "'findrr boards verify' to build it."
)


class IJobDiscoveryEngine(ABC):
    """Abstract interface for job discovery engines (NFR-010)."""

    @abstractmethod
    def discover(
        self,
        title: str,
        target_locations: Optional[List[str]] = None,
        remote_preference: Optional[str] = None,
        seniority_level: Optional[str] = None,
        search_term_id: Optional[str] = None,
        min_results: int = 2,
        max_results: int = 10,
    ) -> Tuple[List[JobPostingCreate], DiscoveryMetrics]:
        """Execute discovery workflow for a single job title."""


def _availability(posting: AtsPosting, checked_at: datetime) -> Tuple[PostingAvailability, str]:
    """Evidence-based availability. Listing on the employer's own ATS board is the evidence."""
    stamp = checked_at.strftime("%Y-%m-%d %H:%M UTC")
    source = f"the employer's {posting.ats.capitalize()} job board ({posting.board})"
    if posting.deadline:
        try:
            if date.fromisoformat(posting.deadline) < checked_at.date():
                return (
                    PostingAvailability.EXPIRED,
                    f"Application deadline {posting.deadline} has passed; listed on {source} "
                    f"at {stamp}.",
                )
        except ValueError:
            pass
    return (
        PostingAvailability.ACTIVE,
        f"Published as open on {source}, read through its official API at {stamp}.",
    )


def _to_create(
    posting: AtsPosting, search_term_id: Optional[str], checked_at: datetime
) -> Optional[JobPostingCreate]:
    if not posting.title or not posting.company or not posting.description:
        return None
    status, evidence = _availability(posting, checked_at)
    return JobPostingCreate(
        search_term_id=search_term_id,
        title=posting.title,
        company=posting.company,
        location=posting.location or None,
        description=posting.description,
        requirements_extracted=extract_skills_keywords(posting.description),
        source_url=posting.public_url,
        direct_apply_url=posting.apply_url,
        content_hash=compute_content_hash(posting.company, posting.title, posting.description),
        status=status,
        posting_date=posting.posted_date,
        availability_evidence=evidence,
        availability_checked_at=checked_at,
    )


class AtsDiscoveryEngine(IJobDiscoveryEngine):
    """Discovery over the registry's ACTIVE boards (verified South African postings).

    Each board is fetched at most once per engine instance (one `findrr search run`), and
    every fetch is stored back into the registry as fresh evidence.
    """

    def __init__(self, board_repo: BoardRepository, adapters: Dict[str, AtsAdapter]):
        self.board_repo = board_repo
        self.adapters = adapters
        self._cache: Dict[Tuple[str, str], Tuple[BoardSnapshot, datetime]] = {}
        self._failed: set = set()

    def _load_postings(self) -> Tuple[List[Tuple[AtsPosting, datetime]], int]:
        from findrr.services.board_registry_service import (  # local: avoid import cycle
            fetch_outcome,
            store_outcome,
        )

        boards = [
            b for b in self.board_repo.list_by_status(BoardStatus.ACTIVE) if b.ats in self.adapters
        ]
        out: List[Tuple[AtsPosting, datetime]] = []
        for b in boards:
            key = (b.ats, b.board)
            if key not in self._cache and key not in self._failed:
                outcome = fetch_outcome(self.adapters[b.ats], b.board)
                store_outcome(self.board_repo, b.ats, b.board, outcome)
                if outcome.snapshot is None:
                    logger.warning("Board %s/%s unavailable: %s", b.ats, b.board, outcome.error)
                    self._failed.add(key)
                    continue
                self._cache[key] = (outcome.snapshot, datetime.now(timezone.utc))
            if key in self._cache:
                snapshot, checked = self._cache[key]
                out.extend((p, checked) for p in snapshot.za_postings)
        return out, len(boards)

    def discover(
        self,
        title: str,
        target_locations: Optional[List[str]] = None,
        remote_preference: Optional[str] = None,
        seniority_level: Optional[str] = None,
        search_term_id: Optional[str] = None,
        min_results: int = 2,
        max_results: int = 10,
    ) -> Tuple[List[JobPostingCreate], DiscoveryMetrics]:
        """Match postings to `title`; bounds 2-10 (FR-013); never fabricates (FR-017)."""
        eff_min = max(2, min_results)
        eff_max = min(10, max_results)
        if eff_min > eff_max:
            eff_min = eff_max

        postings, board_count = self._load_postings()
        targets = [t for t in (target_locations or []) if t.strip()]
        remote_ok = (remote_preference or "ANY").upper() in ("REMOTE", "HYBRID", "ANY")
        query = f'"{title}" across {board_count} verified job boards'
        metrics = DiscoveryMetrics(query=query)
        if board_count == 0:
            metrics.halted_reason = NO_BOARDS_MESSAGE
            return [], metrics

        matches = [
            (p, checked)
            for p, checked in postings
            if title_matches(title, p.title)
            and (
                not targets
                or location_matches_targets(" ".join([p.location, *p.extra_locations]), targets)
                or (remote_ok and p.is_remote)
            )
        ]
        matches.sort(key=lambda pc: pc[0].posted_date or "", reverse=True)
        metrics.results_retrieved = len(matches)

        retained: List[JobPostingCreate] = []
        seen = set()
        for posting, checked in matches:
            if len(retained) >= eff_max:
                break
            create = _to_create(posting, search_term_id, checked)
            if create is None:
                continue
            metrics.postings_extracted += 1
            if create.content_hash in seen:
                metrics.duplicates_detected += 1
                continue
            seen.add(create.content_hash)
            retained.append(create)

        metrics.unique_postings_retained = len(retained)
        logger.info(
            "Discovery for '%s': %d matched, %d extracted, %d retained (min %d, max %d)",
            title,
            metrics.results_retrieved,
            metrics.postings_extracted,
            metrics.unique_postings_retained,
            eff_min,
            eff_max,
        )
        return retained, metrics
