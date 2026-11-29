"""Evidence that a posting is located in South Africa (D-013: the registry's market)."""

import re
from typing import Iterable, Optional

COUNTRY_CODE = "ZA"

# Country name and major South African cities and provinces, matched as whole words.
_ZA_PLACES = (
    "south africa",
    "johannesburg",
    "cape town",
    "durban",
    "pretoria",
    "tshwane",
    "sandton",
    "centurion",
    "midrand",
    "stellenbosch",
    "gqeberha",
    "port elizabeth",
    "bloemfontein",
    "east london",
    "polokwane",
    "nelspruit",
    "mbombela",
    "kimberley",
    "pietermaritzburg",
    "rosebank",
    "gauteng",
    "western cape",
    "kwazulu-natal",
    "kwazulu natal",
    "eastern cape",
)
_ZA_RE = re.compile(r"\b(" + "|".join(re.escape(p) for p in _ZA_PLACES) + r")\b", re.I)


def mentions_south_africa(texts: Iterable[Optional[str]]) -> bool:
    """True if any location text names South Africa or a South African place."""
    return any(bool(t) and bool(_ZA_RE.search(t)) for t in texts)  # type: ignore[arg-type]


def location_matches_targets(location_text: str, targets: Iterable[str]) -> bool:
    """True if the location text contains any of the user's target locations (whole words)."""
    for target in targets:
        t = target.strip()
        if t and re.search(r"\b" + re.escape(t) + r"\b", location_text, re.I):
            return True
    return False
