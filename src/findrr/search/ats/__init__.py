"""Official ATS job-board adapters (ADR 0005): Greenhouse and Workable."""

from typing import Dict

from findrr.search.ats.base import AtsAdapter, AtsPosting, BoardNotFound, BoardSnapshot
from findrr.search.ats.greenhouse import GreenhouseAdapter
from findrr.search.ats.workable import WorkableAdapter
from findrr.search.http_client import PoliteHttpClient

ADAPTER_CLASSES = (GreenhouseAdapter, WorkableAdapter)


def build_adapters(client: PoliteHttpClient) -> Dict[str, AtsAdapter]:
    return {cls.name: cls(client) for cls in ADAPTER_CLASSES}


__all__ = [
    "AtsAdapter",
    "AtsPosting",
    "BoardNotFound",
    "BoardSnapshot",
    "GreenhouseAdapter",
    "WorkableAdapter",
    "build_adapters",
]
