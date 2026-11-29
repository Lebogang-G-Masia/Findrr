"""Turn untrusted posting HTML into plain text (data only; never rendered or followed)."""

import html

from bs4 import BeautifulSoup


def html_to_text(raw: str, escaped: bool = False) -> str:
    if not raw:
        return ""
    markup = html.unescape(raw) if escaped else raw
    soup = BeautifulSoup(markup, "html.parser")
    for tag in soup(["script", "style", "noscript", "template"]):
        tag.decompose()
    text = soup.get_text("\n")
    lines = [line.strip() for line in text.splitlines()]
    return "\n".join(line for line in lines if line)
