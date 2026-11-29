"""Runtime configuration values read from the environment (and `.env`, loaded by the CLI).

Numeric thresholds here are PROVISIONAL (BR-006): they ship as configuration defaults
until evaluated and approved, and can be overridden without code changes.
"""

import logging
import os
from typing import Optional

logger = logging.getLogger(__name__)

# PROVISIONAL (FR-010): minimum cosine similarity for a generated title to be accepted.
DEFAULT_RELEVANCE_THRESHOLD = 0.70
# PROVISIONAL (FR-011): similarity at or above which a title is a near-duplicate.
DEFAULT_DEDUP_THRESHOLD = 0.88


def _float_env(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        value = float(raw)
    except ValueError:
        logger.error("Invalid %s=%r (not a number); using default %s", name, raw, default)
        return default
    if not 0.0 <= value <= 1.0:
        logger.error("Invalid %s=%r (must be 0-1); using default %s", name, raw, default)
        return default
    return value


def relevance_threshold() -> float:
    """Return the configured relevance threshold (env FINDRR_RELEVANCE_THRESHOLD)."""
    return _float_env("FINDRR_RELEVANCE_THRESHOLD", DEFAULT_RELEVANCE_THRESHOLD)


def dedup_threshold() -> float:
    """Return the configured near-duplicate threshold (env FINDRR_DEDUP_THRESHOLD)."""
    return _float_env("FINDRR_DEDUP_THRESHOLD", DEFAULT_DEDUP_THRESHOLD)


def max_accepted_terms() -> Optional[int]:
    """Optional cap on accepted search terms per run (env FINDRR_MAX_ACCEPTED_TERMS).

    No default: the Module 3 spec requires a maximum, but no value has been evaluated or
    approved, so none is invented. Unset means no cap beyond what Model 1 returns.
    """
    raw = os.getenv("FINDRR_MAX_ACCEPTED_TERMS")
    if raw is None or raw.strip() == "":
        return None
    try:
        value = int(raw)
    except ValueError:
        logger.error("Invalid FINDRR_MAX_ACCEPTED_TERMS=%r (not an integer); no cap applied", raw)
        return None
    if value < 1:
        logger.error("Invalid FINDRR_MAX_ACCEPTED_TERMS=%r (must be >= 1); no cap applied", raw)
        return None
    return value


# --- Job-board discovery (US-025, ADR 0005, D-013) ---------------------------------
# PROVISIONAL (BR-006): politeness and freshness values, not yet evaluated or approved.
DEFAULT_HTTP_MIN_INTERVAL_SECONDS = 1.0  # minimum gap between requests to the same host
DEFAULT_HTTP_TIMEOUT_SECONDS = 30.0
DEFAULT_BOARD_RECHECK_DAYS = 7.0  # re-check a registered board after this many days
DEFAULT_HTTP_USER_AGENT = "Findrr/0.1 (job-search client; respects robots.txt)"


def _positive_float_env(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        value = float(raw)
    except ValueError:
        logger.error("Invalid %s=%r (not a number); using default %s", name, raw, default)
        return default
    if value <= 0:
        logger.error("Invalid %s=%r (must be > 0); using default %s", name, raw, default)
        return default
    return value


def http_min_interval() -> float:
    """Seconds between requests to one host (env FINDRR_HTTP_MIN_INTERVAL). PROVISIONAL."""
    return _positive_float_env("FINDRR_HTTP_MIN_INTERVAL", DEFAULT_HTTP_MIN_INTERVAL_SECONDS)


def http_timeout() -> float:
    """Per-request timeout in seconds (env FINDRR_HTTP_TIMEOUT). PROVISIONAL."""
    return _positive_float_env("FINDRR_HTTP_TIMEOUT", DEFAULT_HTTP_TIMEOUT_SECONDS)


def board_recheck_days() -> float:
    """Days before a registered board is re-checked (env FINDRR_BOARD_RECHECK_DAYS). PROVISIONAL."""
    return _positive_float_env("FINDRR_BOARD_RECHECK_DAYS", DEFAULT_BOARD_RECHECK_DAYS)


def http_user_agent() -> str:
    """Plain, honest client identity (env FINDRR_HTTP_USER_AGENT). Never a browser disguise."""
    raw = os.getenv("FINDRR_HTTP_USER_AGENT", "").strip()
    return raw or DEFAULT_HTTP_USER_AGENT
