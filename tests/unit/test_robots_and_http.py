"""RFC 9309 robots matching and the polite HTTP client (US-025, BR-004)."""

import json

import pytest
from ats_fakes import FakeTransport, ok

from findrr.search.http_client import HttpError, HttpResponse, PoliteHttpClient, RobotsDisallowed
from findrr.search.robots import RobotsRules

CC_ROBOTS = "User-agent: *\nDisallow: /\n\nAllow: /$\nAllow: /collinfo.json$\n"


def test_longest_match_and_end_anchor():
    rules = RobotsRules.parse(CC_ROBOTS, "Findrr")
    assert rules.can_fetch("https://index.commoncrawl.org/collinfo.json")
    assert rules.can_fetch("https://index.commoncrawl.org/")
    assert not rules.can_fetch("https://index.commoncrawl.org/collinfo.jsonx")
    assert not rules.can_fetch("https://index.commoncrawl.org/CC-MAIN-2026-47-index?url=x")


def test_wildcards_and_allow_wins_tie():
    rules = RobotsRules.parse("User-agent: *\nDisallow: /a*b\nAllow: /a*b\n", "Findrr")
    assert rules.can_fetch("https://h/axxb")
    rules = RobotsRules.parse("User-agent: *\nDisallow: /*.json$\n", "Findrr")
    assert not rules.can_fetch("https://h/x/y.json")
    assert rules.can_fetch("https://h/x/y.json?z=1")


def test_specific_group_overrides_star():
    text = "User-agent: *\nDisallow: /\n\nUser-agent: findrr\nDisallow: /private\n"
    rules = RobotsRules.parse(text, "Findrr")
    assert rules.can_fetch("https://h/jobs")
    assert not rules.can_fetch("https://h/private/x")


def test_empty_disallow_allows_all():
    assert RobotsRules.parse("User-agent: *\nDisallow:\n", "Findrr").can_fetch("https://h/x")


def _client(routes, **kw):
    t = FakeTransport(routes)
    sleeps = []
    clock = iter(range(0, 10_000))
    c = PoliteHttpClient(
        user_agent="Findrr/0.1 (test)",
        min_interval=1.0,
        timeout=5,
        transport=t,
        sleep=sleeps.append,
        clock=lambda: float(next(clock)) * 0.25,
        **kw,
    )
    return c, t, sleeps


def test_robots_checked_before_fetch_and_disallow_blocks():
    c, t, _ = _client({"https://h.example/robots.txt": ok("User-agent: *\nDisallow: /api/")})
    with pytest.raises(RobotsDisallowed):
        c.get_json("https://h.example/api/x")
    assert [u for u, _ in t.requests] == ["https://h.example/robots.txt"]


def test_missing_robots_allows_and_identity_is_plain():
    c, t, _ = _client({"https://h.example/data": ok(json.dumps({"a": 1}))})
    assert c.get_json("https://h.example/data") == {"a": 1}
    ua = t.requests[-1][1]["User-Agent"]
    assert ua == "Findrr/0.1 (test)" and "Mozilla" not in ua


def test_unreachable_or_5xx_robots_blocks_host():
    c, _, _ = _client({"https://h.example/robots.txt": HttpResponse("u", 503, b"")})
    with pytest.raises(RobotsDisallowed):
        c.get_json("https://h.example/data")
    c, _, _ = _client({"https://h.example/robots.txt": HttpError("u", None, "network")})
    with pytest.raises(RobotsDisallowed):
        c.get_json("https://h.example/data")


def test_min_interval_between_requests_to_one_host():
    c, _, sleeps = _client({"https://h.example/a": ok("{}"), "https://h.example/b": ok("{}")})
    c.get_json("https://h.example/a")
    c.get_json("https://h.example/b")
    assert sleeps and all(s > 0 for s in sleeps)


def test_only_https_and_http_errors_raise():
    c, _, _ = _client({"https://h.example/x": HttpResponse("u", 500, b"")})
    with pytest.raises(HttpError):
        c.get_json("http://h.example/x")
    with pytest.raises(HttpError) as err:
        c.get_json("https://h.example/x")
    assert err.value.status == 500


def test_redirect_to_disallowed_path_is_discarded():
    routes = {
        "https://h.example/robots.txt": ok("User-agent: *\nDisallow: /secret"),
        "https://h.example/open": ok("{}", url="https://h.example/secret/x"),
    }
    c, _, _ = _client(routes)
    with pytest.raises(RobotsDisallowed):
        c.get_json("https://h.example/open")


def test_commoncrawl_data_exception_is_narrow():
    routes = {"https://data.commoncrawl.org/robots.txt": ok("User-agent: *\nDisallow: /")}
    c, _, _ = _client(routes)
    assert c.is_allowed("https://data.commoncrawl.org/cc-index/collections/X/indexes/cluster.idx")
    assert not c.is_allowed("https://data.commoncrawl.org/crawl-data/X/warc.gz")


def test_total_size_from_content_range():
    url = "https://data.commoncrawl.org/cc-index/f"
    routes = {url: ok(b"x", status=206, headers={"content-range": "bytes 0-0/12345"})}
    c, t, _ = _client(routes)
    assert c.get_total_size(url) == 12345
    assert t.requests[-1][1]["Range"] == "bytes=0-0"


def test_429_stops_all_requests_to_that_host_for_the_run():
    from findrr.search.http_client import RateLimited

    routes = {
        "https://h.example/a": HttpResponse("u", 429, b""),
        "https://h.example/b": ok("{}"),
        "https://other.example/c": ok("{}"),
    }
    c, t, _ = _client(routes)
    with pytest.raises(RateLimited):
        c.get_json("https://h.example/a")
    sent = len(t.requests)
    with pytest.raises(RateLimited):
        c.get_json("https://h.example/b")
    assert len(t.requests) == sent  # nothing more sent to the rate-limited host
    assert c.get_json("https://other.example/c") == {}
