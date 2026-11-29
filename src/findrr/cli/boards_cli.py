"""CLI for the autonomous ATS job-board registry (US-025, D-013)."""

import argparse
import sys
from typing import Optional

from findrr.db.repository import BoardRepository
from findrr.models.board import BoardStatus
from findrr.search.ats import build_adapters
from findrr.search.commoncrawl import CommonCrawlIndex
from findrr.search.http_client import HttpError, PoliteHttpClient
from findrr.services.board_registry_service import BoardRegistryService

ATS_CHOICES = ("greenhouse", "workable")


def register_boards_subparsers(subparsers: argparse._SubParsersAction) -> None:
    parser = subparsers.add_parser(
        "boards", help="Build and check the registry of employer job boards (no input needed)"
    )
    sub = parser.add_subparsers(dest="boards_cmd", required=True)

    refresh = sub.add_parser(
        "refresh", help="Find candidate boards in the latest Common Crawl index files"
    )
    refresh.add_argument("--ats", choices=ATS_CHOICES, action="append", help="Limit to one ATS")
    refresh.add_argument("--crawl", help="Common Crawl crawl ID (default: the latest)")

    verify = sub.add_parser(
        "verify", help="Check boards that are due, and keep those with South African postings"
    )
    verify.add_argument("--ats", choices=ATS_CHOICES, action="append", help="Limit to one ATS")
    verify.add_argument("--limit", type=int, default=None, help="At most N boards per ATS")

    lst = sub.add_parser("list", help="Show registry counts and the verified boards")
    lst.add_argument("--all-statuses", action="store_true", help="Counts only, every status")


def handle_boards_cli(
    args: argparse.Namespace,
    board_repo: BoardRepository,
    service: Optional[BoardRegistryService] = None,
) -> int:
    if service is None:
        client = PoliteHttpClient()
        index = CommonCrawlIndex(client, crawl=getattr(args, "crawl", None))
        service = BoardRegistryService(board_repo, build_adapters(client), index)

    if args.boards_cmd == "refresh":
        try:
            result = service.refresh(args.ats)
        except (HttpError, ValueError) as err:
            print(f"Error: Common Crawl index could not be read: {err}", file=sys.stderr)
            return 1
        for ats, counts in result.items():
            print(f"{ats}: {counts['found']} boards found, {counts['new']} new candidates")
        print("Next: 'findrr boards verify' checks the new candidates.")
        return 0

    if args.boards_cmd == "verify":
        if args.limit is not None and args.limit < 1:
            print("Error: --limit must be at least 1", file=sys.stderr)
            return 1

        def progress(ats: str, done: int, total: int) -> None:
            if done == total or done % 100 == 0:
                print(f"  {ats}: {done}/{total} checked", flush=True)

        results = service.verify(args.ats, limit=args.limit, progress=progress)
        for ats, counts in results.items():
            summary = ", ".join(f"{k} {v}" for k, v in sorted(counts.items())) or "nothing due"
            print(f"{ats}: {summary}")
        return 0

    if args.boards_cmd == "list":
        by_ats = board_repo.count_by_status()
        if not by_ats:
            print("The registry is empty. Run 'findrr boards refresh' to build it.")
            return 0
        for ats, by_status in sorted(by_ats.items()):
            line = ", ".join(f"{k} {v}" for k, v in sorted(by_status.items()))
            print(f"{ats}: {line}")
        if not args.all_statuses:
            active = board_repo.list_by_status(BoardStatus.ACTIVE)
            print(f"\nVerified boards with South African postings ({len(active)}):")
            for b in active:
                checked = b.last_checked_at.strftime("%Y-%m-%d") if b.last_checked_at else "-"
                name = b.company_name or b.board
                print(
                    f"  {b.ats:10s} {b.board:30s} {name[:30]:30s} {b.local_postings:4d} SA / "
                    f"{b.total_postings} total, checked {checked}"
                )
        return 0

    print(f"Unknown boards subcommand: {args.boards_cmd}", file=sys.stderr)
    return 1
