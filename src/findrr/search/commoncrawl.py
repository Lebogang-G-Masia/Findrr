"""Candidate ATS board names from Common Crawl's URL index files (D-013, ADR 0005).

Uses only routes that Common Crawl permits for automated clients:
- the crawl list `index.commoncrawl.org/collinfo.json` (explicitly allowed by its robots.txt);
- the index files on `data.commoncrawl.org`, read with HTTP range requests. Its robots.txt
  says "this disallow is for crawlers. of course you are welcome to download our data".

The URL-index query API on index.commoncrawl.org is disallowed by robots.txt and is never
called. `cluster.idx` is sorted by SURT key, so a binary search over byte ranges finds the
few compressed index blocks that hold an ATS host's URLs without downloading whole files.
"""

import gzip
import logging
from dataclasses import dataclass
from typing import Iterable, List, Optional, Set, Tuple

from findrr.search.http_client import PoliteHttpClient

logger = logging.getLogger(__name__)

COLLINFO_URL = "https://index.commoncrawl.org/collinfo.json"
INDEX_BASE = "https://data.commoncrawl.org/cc-index/collections/{crawl}/indexes/"
PROBE_BYTES = 8192
WINDOW_BYTES = 262_144
MAX_BLOCKS_PER_PREFIX = 2000


@dataclass(frozen=True)
class IndexBlock:
    key: str
    shard: str
    offset: int
    length: int


def parse_cluster_line(line: str) -> Optional[IndexBlock]:
    parts = line.rstrip("\r").split("\t")
    if len(parts) < 4:
        return None
    try:
        return IndexBlock(parts[0].split(" ", 1)[0], parts[1], int(parts[2]), int(parts[3]))
    except ValueError:
        return None


def board_names_from_cdx(
    lines: Iterable[str], prefix: str, reserved: Iterable[str] = ()
) -> Set[str]:
    """First path segment after the SURT prefix, for every CDX line under it."""
    skip = {r.lower() for r in reserved}
    names: Set[str] = set()
    for line in lines:
        key = line.split(" ", 1)[0]
        if not key.startswith(prefix):
            continue
        segment = key[len(prefix) :].split("/", 1)[0].split("?", 1)[0].lower()
        if segment and segment not in skip:
            names.add(segment)
    return names


class CommonCrawlIndex:
    def __init__(self, client: PoliteHttpClient, crawl: Optional[str] = None):
        self.client = client
        self._crawl = crawl
        self._size: Optional[int] = None

    @property
    def crawl(self) -> str:
        if self._crawl is None:
            crawls = self.client.get_json(COLLINFO_URL)
            if not isinstance(crawls, list) or not crawls or "id" not in crawls[0]:
                raise ValueError("Common Crawl collinfo.json has an unexpected shape")
            self._crawl = str(crawls[0]["id"])
            logger.info("Latest Common Crawl crawl: %s", self._crawl)
        return self._crawl

    @property
    def _cluster_url(self) -> str:
        return INDEX_BASE.format(crawl=self.crawl) + "cluster.idx"

    def _cluster_size(self) -> int:
        if self._size is None:
            self._size = self.client.get_total_size(self._cluster_url)
        return self._size

    def _line_starting_after(self, pos: int) -> Tuple[int, str]:
        """(offset, text) of the first complete line starting at or after `pos`."""
        chunk = self.client.get_bytes(self._cluster_url, (pos, pos + PROBE_BYTES - 1))
        if pos == 0:
            start = 0
        else:
            nl = chunk.find(b"\n")
            if nl < 0:
                return pos + len(chunk), ""
            start = nl + 1
        end = chunk.find(b"\n", start)
        line = chunk[start : end if end >= 0 else None].decode("utf-8", "replace")
        return pos + start, line

    def blocks_for_prefix(self, prefix: str) -> List[IndexBlock]:
        size = self._cluster_size()
        lo, hi = 0, size
        while hi - lo > PROBE_BYTES:
            mid = (lo + hi) // 2
            _, line = self._line_starting_after(mid)
            block = parse_cluster_line(line)
            if block is not None and block.key < prefix:
                lo = mid
            else:
                hi = mid
        blocks: List[IndexBlock] = []
        previous: Optional[IndexBlock] = None
        pos = lo
        done = False
        while not done and pos < size:
            chunk = self.client.get_bytes(self._cluster_url, (pos, pos + WINDOW_BYTES - 1))
            if not chunk:
                break
            cut = chunk.rfind(b"\n")
            usable = chunk if cut < 0 or pos + len(chunk) >= size else chunk[: cut + 1]
            lines = usable.decode("utf-8", "replace").split("\n")
            if pos == lo and lo != 0:
                lines = lines[1:]  # first line may be partial
            for line in lines:
                block = parse_cluster_line(line)
                if block is None:
                    continue
                if block.key < prefix:
                    previous = block
                    continue
                if not block.key.startswith(prefix):
                    done = True
                    break
                if previous is not None and not blocks:
                    blocks.append(previous)  # the block before may hold the first rows
                blocks.append(block)
                if len(blocks) >= MAX_BLOCKS_PER_PREFIX:
                    done = True
                    break
            pos += len(usable)
        if not blocks and previous is not None:
            blocks.append(previous)
        return blocks

    def board_names(self, prefix: str, reserved: Iterable[str] = ()) -> Set[str]:
        names: Set[str] = set()
        base = INDEX_BASE.format(crawl=self.crawl)
        for block in self.blocks_for_prefix(prefix):
            raw = self.client.get_bytes(
                base + block.shard, (block.offset, block.offset + block.length - 1)
            )
            try:
                text = gzip.decompress(raw).decode("utf-8", "replace")
            except (OSError, EOFError) as err:
                logger.warning(
                    "Skipping unreadable index block %s@%d: %s", block.shard, block.offset, err
                )
                continue
            names |= board_names_from_cdx(text.splitlines(), prefix, reserved)
        logger.info("Common Crawl %s: %d candidate boards under %s", self.crawl, len(names), prefix)
        return names
