"""Minimal RFC 9309 robots.txt matcher.

Python's urllib.robotparser applies the first matching rule and ignores `*` and `$`.
RFC 9309 requires the longest match to win (allow on a tie) and supports both, and the
sites Findrr reads rely on that (e.g. `Allow: /collinfo.json$` after `Disallow: /`).
"""

import re
from typing import List, Optional, Tuple
from urllib.parse import unquote, urlsplit

Rule = Tuple[bool, str, "re.Pattern[str]"]  # (allow, raw pattern, compiled)


def _compile(pattern: str) -> "re.Pattern[str]":
    anchored = pattern.endswith("$")
    body = pattern[:-1] if anchored else pattern
    regex = ".*".join(re.escape(part) for part in body.split("*"))
    return re.compile("^" + regex + ("$" if anchored else ""))


class RobotsRules:
    def __init__(self, rules: Optional[List[Rule]] = None):
        self.rules = rules or []

    @classmethod
    def allow_all(cls) -> "RobotsRules":
        return cls([])

    @classmethod
    def parse(cls, text: str, product: str) -> "RobotsRules":
        """Rules of the group naming `product` (case-insensitive), else the `*` group."""
        groups: List[Tuple[List[str], List[Rule]]] = []
        agents: List[str] = []
        rules: List[Rule] = []
        in_rules = False
        for raw in text.splitlines():
            line = raw.split("#", 1)[0].strip()
            if ":" not in line:
                continue
            key, value = (s.strip() for s in line.split(":", 1))
            key = key.lower()
            if key == "user-agent":
                if in_rules:
                    groups.append((agents, rules))
                    agents, rules, in_rules = [], [], False
                agents.append(value.lower())
            elif key in ("allow", "disallow") and agents:
                in_rules = True
                if value:
                    rules.append((key == "allow", value, _compile(value)))
        if agents:
            groups.append((agents, rules))
        product = product.lower()
        chosen: List[Rule] = []
        for names, grp in groups:
            if product in names:
                chosen.extend(grp)
        if not chosen and not any(product in names for names, _ in groups):
            for names, grp in groups:
                if "*" in names:
                    chosen.extend(grp)
        return cls(chosen)

    def can_fetch(self, url: str) -> bool:
        parts = urlsplit(url)
        target = unquote(parts.path or "/") + (("?" + parts.query) if parts.query else "")
        best: Optional[Tuple[int, bool]] = None
        for allow, raw, pattern in self.rules:
            if pattern.match(target):
                length = len(raw)
                if best is None or length > best[0] or (length == best[0] and allow):
                    best = (length, allow)
        return True if best is None else best[1]
