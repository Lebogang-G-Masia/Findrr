"""Unit tests for search logging, URL cleaning, link extraction, and snapshot dumping."""

import logging
from pathlib import Path

from findrr.cli.main import build_parser, configure_logging
from findrr.search.posting_parser import PostingParser


def test_posting_parser_extracts_company_from_meta():
    """Verify PostingParser falls back to og:site_name and author meta tags for company."""
    html = """
    <html>
      <head>
        <meta property="og:site_name" content="Acme Cloud Innovations" />
      </head>
      <body>
        <h1>Lead Infrastructure Engineer</h1>
        <div class="description">
          We are seeking a senior cloud architect to build multi-region AWS services.
        </div>
      </body>
    </html>
    """
    posting = PostingParser.parse_html(html, source_url="https://acme.org/careers/lead")
    assert posting is not None
    assert posting.company == "Acme Cloud Innovations"
    assert posting.title == "Lead Infrastructure Engineer"


def test_configure_logging(tmp_path: Path):
    """Verify configure_logging sets up both console and file handlers without crashing."""
    log_file = tmp_path / "findrr_test.log"
    configure_logging(verbose=True, log_file=str(log_file))

    logger = logging.getLogger("test_logger")
    logger.debug("Debug message from unit test")
    logger.info("Info message from unit test")

    assert log_file.exists()
    content = log_file.read_text(encoding="utf-8")
    assert "Debug message from unit test" in content
    assert "Info message from unit test" in content


def test_search_run_parser_accepts_limit_alias():
    """Verify that findrr search run accepts --limit as an alias for --max."""
    parser = build_parser()
    parsed = parser.parse_args(["search", "run", "--limit", "5"])
    assert parsed.max == 5
