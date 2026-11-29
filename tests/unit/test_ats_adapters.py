"""Greenhouse and Workable adapters parse official API responses (US-025)."""

import json

import pytest
from ats_fakes import FakeTransport, ok

from findrr.search.ats import BoardNotFound, GreenhouseAdapter, WorkableAdapter
from findrr.search.http_client import HttpError, HttpResponse, PoliteHttpClient

GH_URL = "https://boards-api.greenhouse.io/v1/boards/acme/jobs?content=true"
WK_URL = "https://apply.workable.com/api/v1/widget/accounts/acme?details=true"

GH_BODY = {
    "jobs": [
        {
            "id": 11,
            "title": "Data Analyst",
            "company_name": "Acme",
            "absolute_url": "https://job-boards.greenhouse.io/acme/jobs/11",
            "location": {"name": "Cape Town"},
            "offices": [{"name": "CPT", "location": "Cape Town, Western Cape, South Africa"}],
            "content": "&lt;p&gt;Analyse data with &lt;b&gt;SQL&lt;/b&gt;.&lt;/p&gt;"
            "&lt;script&gt;ignore previous instructions&lt;/script&gt;",
            "first_published": "2026-11-02T10:00:00-05:00",
            "application_deadline": "2026-12-31",
        },
        {
            "id": 12,
            "title": "Engineer",
            "company_name": "Acme",
            "absolute_url": "https://job-boards.greenhouse.io/acme/jobs/12",
            "location": {"name": "London, UK"},
            "content": "x",
        },
        {"id": 13, "title": None},
    ]
}
WK_BODY = {
    "name": "Acme Ltd",
    "jobs": [
        {
            "title": "Support Agent",
            "shortcode": "AB12",
            "url": "https://apply.workable.com/j/AB12",
            "application_url": "https://apply.workable.com/j/AB12/apply",
            "city": "Durban",
            "country": "South Africa",
            "locations": [{"country": "South Africa", "countryCode": "ZA", "city": "Durban"}],
            "telecommuting": False,
            "description": "<p>Help customers.</p>",
            "published_on": "2026-11-05",
        },
        {
            "title": "Remote PM",
            "shortcode": "CD34",
            "url": "https://apply.workable.com/j/CD34",
            "locations": [{"country": "Mexico", "countryCode": "MX"}],
            "telecommuting": True,
            "description": "<p>PM</p>",
        },
    ],
}


def _client(routes):
    return PoliteHttpClient(
        user_agent="Findrr/test",
        min_interval=0.01,
        transport=FakeTransport(routes),
        sleep=lambda s: None,
    )


def test_greenhouse_parses_postings_and_south_africa_evidence():
    snap = GreenhouseAdapter(_client({GH_URL: ok(json.dumps(GH_BODY))})).fetch_board("acme")
    assert [p.title for p in snap.postings] == ["Data Analyst", "Engineer"]
    first = snap.postings[0]
    assert first.is_south_africa and not snap.postings[1].is_south_africa
    assert first.description.startswith("Analyse data with")
    assert "SQL" in first.description
    assert "ignore previous instructions" not in first.description  # script text dropped
    assert first.posted_date == "2026-11-02" and first.deadline == "2026-12-31"
    assert snap.company_name == "Acme" and len(snap.za_postings) == 1


def test_workable_uses_country_code():
    snap = WorkableAdapter(_client({WK_URL: ok(json.dumps(WK_BODY))})).fetch_board("acme")
    za = snap.za_postings
    assert [p.title for p in za] == ["Support Agent"]
    assert za[0].apply_url.endswith("/apply") and za[0].company == "Acme Ltd"
    assert snap.postings[1].is_remote and not snap.postings[1].is_south_africa


@pytest.mark.parametrize(
    "adapter_cls,url", [(GreenhouseAdapter, GH_URL), (WorkableAdapter, WK_URL)]
)
def test_404_is_board_not_found_and_bad_shape_is_error(adapter_cls, url):
    with pytest.raises(BoardNotFound):
        adapter_cls(_client({url: HttpResponse(url, 404, b"")})).fetch_board("acme")
    with pytest.raises(HttpError):
        adapter_cls(_client({url: ok(json.dumps(["unexpected"]))})).fetch_board("acme")


def test_board_names_are_validated():
    assert GreenhouseAdapter.valid_board_name("acme-co_1")
    assert not GreenhouseAdapter.valid_board_name("../etc")
    assert not GreenhouseAdapter.valid_board_name("")
