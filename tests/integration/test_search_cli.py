"""Integration tests for Findrr search CLI subcommands (Module 4)."""

from io import StringIO
from unittest.mock import patch

import pytest
from ats_fakes import FakeAdapter, posting

from findrr.cli.main import main
from findrr.db.connection import get_connection, init_db
from findrr.db.repository import (
    BoardRepository,
    PostingRepository,
    ProfileRepository,
    TitleRepository,
)
from findrr.models.board import BoardStatus
from findrr.models.posting import JobPosting, PostingAvailability
from findrr.models.profile import UserProfile
from findrr.models.title import GeneralizedTitle


@pytest.fixture
def test_db_path(tmp_path):
    db_file = tmp_path / "findrr_search_cli_test.db"
    conn = get_connection(str(db_file))
    init_db(conn)
    return str(db_file)


def test_cli_search_list_empty(test_db_path):
    captured_out = StringIO()
    with patch("sys.stdout", captured_out):
        exit_code = main(["--db-path", test_db_path, "search", "list"])
    assert exit_code == 0
    output = captured_out.getvalue()
    assert "Discovered Job Postings (0)" in output
    assert "No job postings found in database" in output


def test_cli_search_inspect_not_found(test_db_path):
    captured_err = StringIO()
    with patch("sys.stderr", captured_err):
        exit_code = main(["--db-path", test_db_path, "search", "inspect", "nonexistent-id"])
    assert exit_code == 1
    assert "not found" in captured_err.getvalue()


def test_cli_search_inspect_success(test_db_path):
    conn = get_connection(test_db_path)
    posting_repo = PostingRepository(conn)
    p = JobPosting(
        id="test-post-42",
        title="Lead Platform Architect",
        company="HyperScale Corp",
        location="Johannesburg",
        description="Lead our distributed infrastructure across AWS and Kubernetes.",
        requirements_extracted=["aws", "kubernetes", "python", "terraform"],
        source_url="https://google.com/search?q=hyperscale",
        direct_apply_url="https://jobs.lever.co/hyperscale/42",
        content_hash="d" * 64,
        status=PostingAvailability.ACTIVE,
    )
    posting_repo.save_posting(p)

    captured_out = StringIO()
    with patch("sys.stdout", captured_out):
        exit_code = main(["--db-path", test_db_path, "search", "inspect", "test-post-42"])
    assert exit_code == 0
    output = captured_out.getvalue()
    assert "Lead Platform Architect" in output
    assert "HyperScale Corp" in output
    assert "https://jobs.lever.co/hyperscale/42" in output
    assert "kubernetes" in output


def test_cli_search_run_with_mocked_engine(test_db_path):
    conn = get_connection(test_db_path)
    profile_repo = ProfileRepository(conn)
    title_repo = TitleRepository(conn)

    prof = profile_repo.save_profile(
        UserProfile(
            full_name="Bob Searcher",
            email="bob@example.com",
            location="Cape Town",
        )
    )
    title_repo.save_title(
        GeneralizedTitle(
            profile_id=prof.id,
            primary_title="DevOps Specialist",
            rationale="Automated systems background",
            supporting_skills=["Linux", "Docker"],
        )
    )

    boards = {
        "target": [
            posting(
                "DevOps Specialist",
                board="target",
                company="Target Technologies",
                location="Cape Town, South Africa",
                pid="1",
                description="Managing Kubernetes and Linux servers.",
            )
        ]
    }
    board_repo = BoardRepository(conn)
    board_repo.add_candidates("greenhouse", ["target"], "test")
    board_repo.record_check("greenhouse", "target", BoardStatus.ACTIVE, local_postings=1)

    with patch(
        "findrr.cli.search_cli.build_adapters",
        return_value={"greenhouse": FakeAdapter(boards=boards)},
    ):
        captured_out = StringIO()
        with patch("sys.stdout", captured_out):
            exit_code = main(
                [
                    "--db-path",
                    test_db_path,
                    "search",
                    "run",
                    "--profile-id",
                    prof.id,
                    "--min",
                    "2",
                    "--max",
                    "5",
                ]
            )

        assert exit_code == 0
        output = captured_out.getvalue()
        assert "Discovery Session Metrics" in output
        assert "DevOps Specialist at Target Technologies" in output
        assert "https://job-boards.greenhouse.io/target/jobs/1" in output


def test_cli_search_run_with_empty_registry_explains(test_db_path):
    conn = get_connection(test_db_path)
    prof = ProfileRepository(conn).save_profile(UserProfile(full_name="A B", email="a@b.co"))
    TitleRepository(conn).save_title(
        GeneralizedTitle(
            profile_id=prof.id, primary_title="Analyst", rationale="r", supporting_skills=[]
        )
    )
    err = StringIO()
    with patch("sys.stderr", err), patch("sys.stdout", StringIO()):
        code = main(["--db-path", test_db_path, "search", "run", "--profile-id", prof.id])
    assert code == 2 and "findrr boards refresh" in err.getvalue()


def test_cli_boards_list_and_verify(test_db_path):
    conn = get_connection(test_db_path)
    repo = BoardRepository(conn)
    out = StringIO()
    with patch("sys.stdout", out):
        assert main(["--db-path", test_db_path, "boards", "list"]) == 0
    assert "registry is empty" in out.getvalue()

    repo.add_candidates("greenhouse", ["target"], "test")
    adapter = FakeAdapter(boards={"target": [posting("Analyst", board="target")]})
    with patch("findrr.cli.boards_cli.build_adapters", return_value={"greenhouse": adapter}):
        out = StringIO()
        with patch("sys.stdout", out):
            assert main(["--db-path", test_db_path, "boards", "verify", "--ats", "greenhouse"]) == 0
    assert "ACTIVE 1" in out.getvalue()
    out = StringIO()
    with patch("sys.stdout", out):
        assert main(["--db-path", test_db_path, "boards", "list"]) == 0
    assert "target" in out.getvalue() and "1 SA / 1 total" in out.getvalue()
