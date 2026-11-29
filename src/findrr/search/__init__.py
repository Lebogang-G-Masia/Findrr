"""Job discovery subsystem (Module 4): official ATS job-board APIs (ADR 0005)."""

from findrr.search.driver import (
    WebDriverFactory,
    check_display_server_available,
    polite_delay,
)
from findrr.search.engine import AtsDiscoveryEngine, IJobDiscoveryEngine
from findrr.search.http_client import HttpError, PoliteHttpClient, RobotsDisallowed
from findrr.search.link_resolver import (
    LinkResolver,
    classify_url_destination,
    extract_candidate_links_from_html,
)
from findrr.search.posting_parser import (
    PostingParser,
    compute_content_hash,
    detect_availability,
    extract_skills_keywords,
)

__all__ = [
    "AtsDiscoveryEngine",
    "HttpError",
    "IJobDiscoveryEngine",
    "PoliteHttpClient",
    "RobotsDisallowed",
    "WebDriverFactory",
    "check_display_server_available",
    "polite_delay",
    "LinkResolver",
    "classify_url_destination",
    "extract_candidate_links_from_html",
    "PostingParser",
    "compute_content_hash",
    "detect_availability",
    "extract_skills_keywords",
]
