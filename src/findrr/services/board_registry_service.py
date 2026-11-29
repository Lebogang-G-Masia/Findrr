"""Autonomous ATS job-board registry (US-025, D-013 option B, ADR 0005).

- refresh: add board names found in Common Crawl's URL index files as CANDIDATE.
- verify: check every board that is due with one call to its official endpoint, and store
  the result as evidence. A board is ACTIVE only if it had South African postings.

Board names are never guessed. Each ATS host is checked by its own worker, so the
per-host minimum interval of the HTTP client holds.
"""

import logging
import queue
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Callable, Dict, List, Optional, Tuple

from findrr import config
from findrr.db.repository import BoardRepository
from findrr.models.board import AtsBoard, BoardStatus
from findrr.search.ats import AtsAdapter, BoardNotFound, BoardSnapshot
from findrr.search.commoncrawl import CommonCrawlIndex
from findrr.search.http_client import HttpError, RateLimited, RobotsDisallowed

logger = logging.getLogger(__name__)

ProgressHook = Callable[[str, int, int], None]


@dataclass
class CheckOutcome:
    """Result of one live board check; stored by the caller as evidence."""

    status: BoardStatus
    company_name: Optional[str] = None
    total_postings: Optional[int] = None
    local_postings: Optional[int] = None
    error: Optional[str] = None
    snapshot: Optional[BoardSnapshot] = None
    rate_limited: bool = False  # not evidence about the board: never stored


def outcome_from_snapshot(snapshot: BoardSnapshot) -> CheckOutcome:
    local = len(snapshot.za_postings)
    return CheckOutcome(
        status=BoardStatus.ACTIVE if local > 0 else BoardStatus.NO_LOCAL_POSTINGS,
        company_name=snapshot.company_name,
        total_postings=len(snapshot.postings),
        local_postings=local,
        snapshot=snapshot,
    )


def fetch_outcome(adapter: AtsAdapter, board: str) -> CheckOutcome:
    """One live check of one board. Network only; safe to run in a worker thread."""
    try:
        return outcome_from_snapshot(adapter.fetch_board(board))
    except BoardNotFound:
        return CheckOutcome(BoardStatus.NOT_FOUND, error="HTTP 404")
    except RateLimited as err:
        return CheckOutcome(BoardStatus.ERROR, error=str(err)[:300], rate_limited=True)
    except RobotsDisallowed:
        return CheckOutcome(BoardStatus.ERROR, error="robots.txt disallows")
    except HttpError as err:
        return CheckOutcome(BoardStatus.ERROR, error=str(err)[:300])
    except Exception as err:  # never let one malformed board stop the run
        logger.warning("Unexpected error checking %s/%s: %s", adapter.name, board, err)
        return CheckOutcome(BoardStatus.ERROR, error=f"unexpected: {type(err).__name__}")


def store_outcome(repo: BoardRepository, ats: str, board: str, outcome: CheckOutcome) -> None:
    if outcome.rate_limited:
        return  # the board keeps its last evidence and stays due
    repo.record_check(
        ats,
        board,
        outcome.status,
        company_name=outcome.company_name,
        total_postings=outcome.total_postings,
        local_postings=outcome.local_postings,
        error=outcome.error,
    )


class BoardRegistryService:
    def __init__(
        self,
        repo: BoardRepository,
        adapters: Dict[str, AtsAdapter],
        index: Optional[CommonCrawlIndex] = None,
    ):
        self.repo = repo
        self.adapters = adapters
        self.index = index

    def refresh(self, ats_names: Optional[List[str]] = None) -> Dict[str, Dict[str, int]]:
        """Add candidate boards from the latest Common Crawl index. Network: data files only."""
        if self.index is None:
            raise ValueError("refresh needs a Common Crawl index reader")
        source = f"commoncrawl:{self.index.crawl}"
        result: Dict[str, Dict[str, int]] = {}
        for name in dict.fromkeys(ats_names or self.adapters):
            adapter = self.adapters[name]
            found = set()
            for prefix in adapter.surt_prefixes:
                found |= self.index.board_names(prefix, adapter.reserved_segments)
            valid = sorted(b for b in found if adapter.valid_board_name(b))
            added = self.repo.add_candidates(name, valid, source)
            result[name] = {"found": len(valid), "new": added}
            logger.info(
                "Registry refresh %s: %d found, %d new (%s)", name, len(valid), added, source
            )
        return result

    def verify(
        self,
        ats_names: Optional[List[str]] = None,
        limit: Optional[int] = None,
        progress: Optional[ProgressHook] = None,
        now: Optional[datetime] = None,
    ) -> Dict[str, Counter]:
        """Check boards that are due (never checked, or older than the re-check interval)."""
        cutoff = (now or datetime.now(timezone.utc)) - timedelta(days=config.board_recheck_days())
        names = list(dict.fromkeys(ats_names or self.adapters))  # dedupe, keep order
        due: Dict[str, List[AtsBoard]] = {n: self.repo.list_due(cutoff, ats=n) for n in names}
        if limit is not None:
            due = {n: boards[:limit] for n, boards in due.items()}

        results: Dict[str, Counter] = {n: Counter() for n in names}
        done: Dict[str, int] = {n: 0 for n in names}
        outcomes: "queue.Queue[Optional[Tuple[str, str, CheckOutcome]]]" = queue.Queue()

        def run(name: str) -> None:
            adapter = self.adapters[name]
            try:
                for board in due[name]:
                    outcome = fetch_outcome(adapter, board.board)
                    outcomes.put((name, board.board, outcome))
                    if outcome.rate_limited:
                        break  # stop this ATS for the run; the rest stay due
            finally:
                outcomes.put(None)

        with ThreadPoolExecutor(max_workers=max(1, len(names))) as pool:
            futures = [pool.submit(run, n) for n in names]
            finished = 0
            while finished < len(names):  # the SQLite connection is only used on this thread
                item = outcomes.get()
                if item is None:
                    finished += 1
                    continue
                name, board_name, outcome = item
                if outcome.rate_limited:
                    left = len(due[name]) - done[name]
                    results[name]["RATE_LIMITED_LEFT_DUE"] += left
                    logger.warning(
                        "%s rate-limited Findrr; %d boards left for the next run", name, left
                    )
                    continue
                store_outcome(self.repo, name, board_name, outcome)
                results[name][outcome.status.value] += 1
                done[name] += 1
                if progress:
                    progress(name, done[name], len(due[name]))
            for f in futures:
                f.result()
        for name, counts in results.items():
            logger.info("Registry verify %s: %s", name, dict(counts))
        return results
