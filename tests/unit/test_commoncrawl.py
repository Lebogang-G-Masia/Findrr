"""Candidate boards from Common Crawl index files via range requests (D-013)."""

import gzip
import json

from ats_fakes import FakeTransport, ok

from findrr.search.commoncrawl import CommonCrawlIndex, board_names_from_cdx, parse_cluster_line
from findrr.search.http_client import HttpResponse, PoliteHttpClient

CRAWL = "CC-TEST"
BASE = f"https://data.commoncrawl.org/cc-index/collections/{CRAWL}/indexes/"


def _cdx(keys):
    return gzip.compress("\n".join(f"{k} 20261101 {{}}" for k in keys).encode())


def _fixture():
    block_a = _cdx(["io,greenhouse,api)/x", "io,greenhouse,boards)/acme/jobs/1"])
    block_b = _cdx(
        [
            "io,greenhouse,boards)/acme/jobs/2",
            "io,greenhouse,boards)/beta?gh_src=x",
            "io,greenhouse,boards)/embed/job_board",
        ]
    )
    block_c = _cdx(["io,greenhouse,boards)/gamma/jobs/9", "io,zzz)/"])
    shard = block_a + block_b + block_c
    offs = [0, len(block_a), len(block_a) + len(block_b)]
    lines = [
        "com,aaa)/ 1\tcdx-00000.gz\t0\t10\t1",
        f"io,greenhouse,api)/x 1\tcdx-00001.gz\t{offs[0]}\t{len(block_a)}\t2",
        f"io,greenhouse,boards)/acme/jobs/2 1\tcdx-00001.gz\t{offs[1]}\t{len(block_b)}\t3",
        f"io,greenhouse,boards)/gamma/jobs/9 1\tcdx-00001.gz\t{offs[2]}\t{len(block_c)}\t4",
        "org,zzz)/ 1\tcdx-00002.gz\t0\t10\t5",
    ]
    cluster = ("\n".join(lines) + "\n").encode()

    def ranged(data):
        def serve(url, headers):
            a, b = headers["Range"].split("=")[1].split("-")
            a, b = int(a), int(b)
            if a >= len(data):
                return HttpResponse(url, 416, b"")
            hdr = {"content-range": f"bytes {a}-{min(b, len(data) - 1)}/{len(data)}"}
            return HttpResponse(url, 206, data[a : b + 1], hdr)

        return serve

    routes = {
        "https://index.commoncrawl.org/robots.txt": ok(
            "User-agent: *\nDisallow: /\nAllow: /collinfo.json$\n"
        ),
        "https://index.commoncrawl.org/collinfo.json": ok(json.dumps([{"id": CRAWL}])),
        BASE + "cluster.idx": ranged(cluster),
        BASE + "cdx-00001.gz": ranged(shard),
    }
    return routes


def _index(routes):
    t = FakeTransport(routes)
    client = PoliteHttpClient(
        user_agent="Findrr/test", min_interval=0.01, transport=t, sleep=lambda s: None
    )
    return CommonCrawlIndex(client), t


def test_board_names_found_across_blocks_and_reserved_skipped():
    idx, t = _index(_fixture())
    names = idx.board_names("io,greenhouse,boards)/", reserved=("embed",))
    assert names == {"acme", "beta", "gamma"}
    assert idx.crawl == CRAWL
    # never calls the disallowed URL-index query API
    assert not any("-index?" in u for u, _ in t.requests)


def test_helpers():
    assert parse_cluster_line("k 1\ts.gz\t5\t7\t1").offset == 5
    assert parse_cluster_line("bad") is None
    assert board_names_from_cdx(["io,x)/A/b 1 {}", "io,y)/c 1 {}"], "io,x)/") == {"a"}
