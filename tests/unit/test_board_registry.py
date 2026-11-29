"""Autonomous board registry: evidence-based admission and re-checks (D-013)."""

from datetime import datetime, timedelta, timezone

from ats_fakes import FakeAdapter, http_error, posting

from findrr.db.connection import get_connection, init_db
from findrr.db.repository import BoardRepository
from findrr.models.board import BoardStatus
from findrr.services.board_registry_service import BoardRegistryService


class FakeIndex:
    crawl = "CC-TEST"

    def __init__(self, names):
        self.names = names

    def board_names(self, prefix, reserved=()):
        return set(self.names)


def _repo(tmp_path):
    conn = get_connection(str(tmp_path / "b.db"))
    init_db(conn)
    return BoardRepository(conn)


def test_refresh_adds_only_new_valid_candidates(tmp_path):
    repo = _repo(tmp_path)
    svc = BoardRegistryService(
        repo, {"greenhouse": FakeAdapter()}, FakeIndex(["acme", "beta", "../x"])
    )
    assert svc.refresh()["greenhouse"] == {"found": 2, "new": 2}
    assert svc.refresh()["greenhouse"] == {"found": 2, "new": 0}
    board = repo.get("greenhouse", "acme")
    assert board.status == BoardStatus.CANDIDATE and board.source == "commoncrawl:CC-TEST"


def test_verify_stores_evidence_per_outcome(tmp_path):
    repo = _repo(tmp_path)
    repo.add_candidates("greenhouse", ["za", "uk", "gone", "flaky"], "test")
    adapter = FakeAdapter(
        boards={
            "za": [posting("Data Analyst"), posting("Engineer", za=False, pid="2")],
            "uk": [posting("Engineer", za=False)],
            "flaky": http_error(503),
        }
    )
    result = BoardRegistryService(repo, {"greenhouse": adapter}).verify()
    assert dict(result["greenhouse"]) == {
        "ACTIVE": 1,
        "NO_LOCAL_POSTINGS": 1,
        "NOT_FOUND": 1,
        "ERROR": 1,
    }
    za = repo.get("greenhouse", "za")
    assert (za.status, za.local_postings, za.total_postings) == (BoardStatus.ACTIVE, 1, 2)
    assert za.last_checked_at is not None
    assert "503" in repo.get("greenhouse", "flaky").last_error


def test_recheck_only_when_due_and_not_found_is_dropped(tmp_path):
    repo = _repo(tmp_path)
    repo.add_candidates("greenhouse", ["za", "gone"], "test")
    adapter = FakeAdapter(boards={"za": [posting("Data Analyst")]})
    svc = BoardRegistryService(repo, {"greenhouse": adapter})
    svc.verify()
    adapter.calls.clear()
    svc.verify()  # nothing due yet
    assert adapter.calls == []
    svc.verify(now=datetime.now(timezone.utc) + timedelta(days=30))
    assert adapter.calls == ["za"]  # NOT_FOUND board is not checked again


def test_verify_limit_caps_work_per_ats(tmp_path):
    repo = _repo(tmp_path)
    repo.add_candidates("greenhouse", [f"b{i}" for i in range(5)], "test")
    adapter = FakeAdapter()
    BoardRegistryService(repo, {"greenhouse": adapter}).verify(limit=2)
    assert len(adapter.calls) == 2


def test_unexpected_adapter_error_is_recorded_not_raised(tmp_path):
    repo = _repo(tmp_path)
    repo.add_candidates("greenhouse", ["odd"], "test")
    adapter = FakeAdapter(boards={"odd": KeyError("boom")})
    BoardRegistryService(repo, {"greenhouse": adapter}).verify()
    assert repo.get("greenhouse", "odd").status == BoardStatus.ERROR


def test_rate_limit_stops_that_ats_and_leaves_boards_due(tmp_path):
    from findrr.search.http_client import RateLimited

    repo = _repo(tmp_path)
    repo.add_candidates("greenhouse", ["a1", "a2", "a3"], "test")
    repo.add_candidates("workable", ["w1"], "test")
    gh = FakeAdapter(
        boards={"a1": [posting("Analyst")], "a2": RateLimited("u", 429, "HTTP 429"), "a3": []}
    )
    wk = FakeAdapter(name="workable", boards={"w1": [posting("Analyst", ats="workable")]})
    result = BoardRegistryService(repo, {"greenhouse": gh, "workable": wk}).verify()
    assert gh.calls == ["a1", "a2"]  # stopped at the 429
    assert result["greenhouse"]["ACTIVE"] == 1
    assert result["greenhouse"]["RATE_LIMITED_LEFT_DUE"] == 2
    assert result["workable"]["ACTIVE"] == 1  # the other ATS carries on
    assert repo.get("greenhouse", "a2").status == BoardStatus.CANDIDATE  # not stored as evidence
    assert repo.get("greenhouse", "a2").last_checked_at is None
