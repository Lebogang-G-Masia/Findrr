"""AtsDiscoveryEngine: limits [2, 10], zero fabrication, matching and evidence (FR-012-017)."""

import pytest
from ats_fakes import FakeAdapter, http_error, posting

from findrr.db.connection import get_connection, init_db
from findrr.db.repository import BoardRepository
from findrr.models.board import BoardStatus
from findrr.models.posting import PostingAvailability
from findrr.search.engine import AtsDiscoveryEngine


def _engine(tmp_path, boards):
    conn = get_connection(str(tmp_path / "e.db"))
    init_db(conn)
    repo = BoardRepository(conn)
    repo.add_candidates("greenhouse", list(boards), "test")
    for name in boards:
        repo.record_check("greenhouse", name, BoardStatus.ACTIVE, local_postings=1)
    adapter = FakeAdapter(boards=boards)
    return AtsDiscoveryEngine(repo, {"greenhouse": adapter}), adapter, repo


def _many(n, title="Data Analyst"):
    return [posting(title, pid=str(i), description=f"Role number {i} with SQL.") for i in range(n)]


def test_upper_bound_enforced(tmp_path):
    engine, _, _ = _engine(tmp_path, {"acme": _many(15)})
    postings, metrics = engine.discover("Data Analyst", max_results=10)
    assert len(postings) == 10 and metrics.results_retrieved == 15


def test_bounds_clamped_to_canonical_range(tmp_path):
    engine, _, _ = _engine(tmp_path, {"acme": _many(15)})
    postings, _ = engine.discover("Data Analyst", min_results=0, max_results=50)
    assert len(postings) == 10
    postings, _ = engine.discover("Data Analyst", min_results=5, max_results=1)
    assert len(postings) <= 2


@pytest.mark.parametrize("n", [0, 1])
def test_zero_fabrication_below_minimum(tmp_path, n):
    engine, _, _ = _engine(tmp_path, {"acme": _many(n)})
    postings, metrics = engine.discover("Data Analyst", min_results=2)
    assert len(postings) == n and metrics.unique_postings_retained == n


def test_duplicates_rejected_by_content_hash(tmp_path):
    dup = [posting("Data Analyst", pid="1"), posting("Data Analyst", pid="2")]
    engine, _, _ = _engine(tmp_path, {"acme": dup})
    postings, metrics = engine.discover("Data Analyst")
    assert len(postings) == 1 and metrics.duplicates_detected == 1


def test_only_south_african_title_matches_are_returned(tmp_path):
    boards = {
        "acme": [
            posting("Senior Data Analyst", pid="1"),
            posting("Data Analysts Intern", pid="2", description="Intern role."),
            posting("Data Engineer", pid="3"),
            posting("Data Analyst", pid="4", za=False, location="London"),
        ]
    }
    engine, _, _ = _engine(tmp_path, boards)
    postings, _ = engine.discover("Data Analyst")
    assert sorted(p.title for p in postings) == ["Data Analysts Intern", "Senior Data Analyst"]


def test_target_locations_and_remote(tmp_path):
    boards = {
        "acme": [
            posting("Data Analyst", pid="1", location="Cape Town, South Africa"),
            posting(
                "Data Analyst",
                pid="2",
                location="Johannesburg, South Africa",
                description="JHB role.",
            ),
            posting(
                "Data Analyst",
                pid="3",
                location="Remote - South Africa",
                remote=True,
                description="Remote role.",
            ),
        ]
    }
    engine, _, _ = _engine(tmp_path, boards)
    got, _ = engine.discover(
        "Data Analyst", target_locations=["Cape Town"], remote_preference="ONSITE"
    )
    assert [p.location for p in got] == ["Cape Town, South Africa"]
    got, _ = engine.discover(
        "Data Analyst", target_locations=["Cape Town"], remote_preference="REMOTE"
    )
    assert len(got) == 2


def test_evidence_active_and_expired(tmp_path):
    boards = {
        "acme": [
            posting("Data Analyst", pid="1"),
            posting("Data Analyst", pid="2", deadline="2020-01-01", description="Old role."),
        ]
    }
    engine, _, _ = _engine(tmp_path, boards)
    got, _ = engine.discover("Data Analyst")
    by_status = {p.status: p for p in got}
    active = by_status[PostingAvailability.ACTIVE]
    assert "official API" in active.availability_evidence and active.availability_checked_at
    assert (
        "deadline 2020-01-01 has passed"
        in by_status[PostingAvailability.EXPIRED].availability_evidence
    )


def test_each_board_fetched_once_per_run_and_evidence_refreshed(tmp_path):
    engine, adapter, repo = _engine(tmp_path, {"acme": _many(3), "beta": http_error(500)})
    engine.discover("Data Analyst")
    engine.discover("Data Analyst")
    assert adapter.calls.count("acme") == 1 and adapter.calls.count("beta") == 1
    assert repo.get("greenhouse", "acme").total_postings == 3
    assert repo.get("greenhouse", "beta").status == BoardStatus.ERROR


def test_empty_registry_halts_with_guidance(tmp_path):
    engine, _, _ = _engine(tmp_path, {})
    postings, metrics = engine.discover("Data Analyst")
    assert postings == [] and "findrr boards refresh" in metrics.halted_reason
