"""Integration tests for PostingService orchestration (Module 4)."""

import pytest
from ats_fakes import FakeAdapter, posting

from findrr.db.connection import get_connection, init_db
from findrr.db.repository import (
    BoardRepository,
    PostingRepository,
    ProfileRepository,
    SearchConfigRepository,
    TitleRepository,
)
from findrr.models.board import BoardStatus
from findrr.models.profile import UserProfile
from findrr.models.search_config import (
    RemotePreference,
    SearchConfiguration,
    SeniorityLevel,
)
from findrr.models.title import GeneralizedTitle
from findrr.search.engine import AtsDiscoveryEngine
from findrr.services.posting_service import PostingService

BOARDS = {
    "acmecloud": [
        posting(
            "Software Developer",
            board="acmecloud",
            company="Acme Cloud",
            location="Johannesburg, South Africa",
            pid="1",
            description="Develop backend microservices with Python, SQL, and Docker.",
        )
    ],
    "betasys": [
        posting(
            "Python Software Developer",
            board="betasys",
            company="Beta Systems",
            location="Remote - South Africa",
            remote=True,
            pid="2",
            description="Looking for a developer proficient in Django and AWS.",
        ),
        posting(
            "Software Developer",
            board="betasys",
            company="Beta Systems",
            location="London",
            za=False,
            pid="3",
        ),
    ],
}


@pytest.fixture
def service_fixture(tmp_path):
    db_file = tmp_path / "posting_service_test.db"
    conn = get_connection(str(db_file))
    init_db(conn)

    profile_repo = ProfileRepository(conn)
    title_repo = TitleRepository(conn)
    config_repo = SearchConfigRepository(conn)
    posting_repo = PostingRepository(conn)

    boards = BoardRepository(conn)
    boards.add_candidates("greenhouse", list(BOARDS), "test")
    for name in BOARDS:
        boards.record_check("greenhouse", name, BoardStatus.ACTIVE, local_postings=1)
    engine = AtsDiscoveryEngine(boards, {"greenhouse": FakeAdapter(boards=BOARDS)})
    service = PostingService(
        posting_repo=posting_repo,
        profile_repo=profile_repo,
        title_repo=title_repo,
        config_repo=config_repo,
        discovery_engine=engine,
    )
    return {
        "service": service,
        "profile_repo": profile_repo,
        "title_repo": title_repo,
        "config_repo": config_repo,
        "posting_repo": posting_repo,
    }


def test_discover_for_profile_workflow(service_fixture):
    service = service_fixture["service"]
    profile_repo = service_fixture["profile_repo"]
    title_repo = service_fixture["title_repo"]
    config_repo = service_fixture["config_repo"]
    posting_repo = service_fixture["posting_repo"]

    # 1. Create Profile
    prof = profile_repo.save_profile(
        UserProfile(
            full_name="Alice Walker",
            email="alice@example.com",
            location="Johannesburg",
        )
    )

    # 2. Add Active Title
    title_repo.save_title(
        GeneralizedTitle(
            profile_id=prof.id,
            primary_title="Software Developer",
            rationale="Suitability based on Python experience",
            supporting_skills=["Python", "Docker"],
        )
    )

    # 3. Add Search Config
    config_repo.save_configuration(
        SearchConfiguration(
            profile_id=prof.id,
            target_locations=["Johannesburg"],
            remote_preference=RemotePreference.REMOTE,
            seniority_level=SeniorityLevel.MID,
            min_results_per_title=2,
            max_results_per_title=5,
        )
    )

    # 4. Run Discovery
    result = service.discover_for_profile(prof.id)

    assert result["title"] == "Software Developer"
    postings = result["postings"]
    metrics = result["metrics"]

    assert len(postings) == 2
    assert metrics.unique_postings_retained == 2
    assert posting_repo.count_postings() == 2

    # Employer-direct ATS link and extracted skills for job 1; London posting excluded
    p1 = next(p for p in postings if p.company == "Acme Cloud")
    assert p1.direct_apply_url == "https://job-boards.greenhouse.io/acmecloud/jobs/1"
    assert p1.status.value == "ACTIVE" and p1.availability_evidence
    assert "python" in p1.requirements_extracted

    # 5. Run Discovery Again -> All results are detected as existing DB duplicates
    result_second = service.discover_for_profile(prof.id)
    assert len(result_second["postings"]) == 0
    assert result_second["metrics"].duplicates_detected == 2
    assert posting_repo.count_postings() == 2
