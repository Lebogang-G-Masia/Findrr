"""Deterministic matching of posting titles to an accepted search title (US-025).

A posting matches when every significant word of the search title appears in the posting
title, after lower-casing and simple plural folding. Synonyms are covered by the accepted
alternative titles from Module 3, which are searched separately. No numeric threshold.
"""

import re
from typing import Set

_STOPWORDS = {"a", "an", "and", "of", "the", "for", "in", "to", "with", "or", "at"}


def significant_tokens(title: str) -> Set[str]:
    tokens = re.findall(r"[a-z0-9+#]+", title.lower())
    out = set()
    for tok in tokens:
        if tok in _STOPWORDS:
            continue
        if len(tok) > 3 and tok.endswith("s") and not tok.endswith("ss"):
            tok = tok[:-1]
        out.add(tok)
    return out


def title_matches(search_title: str, posting_title: str) -> bool:
    wanted = significant_tokens(search_title)
    if not wanted:
        return False
    return wanted <= significant_tokens(posting_title)
