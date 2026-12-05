# SPDX-License-Identifier: GPL-3.0-or-later
"""Follow a board README's link to its product or project page and fetch that page.

Vendor repos (Adafruit, SparkFun, Olimex, Soldered, ...) keep the board's description on the
shop page, and hobby boards on hackaday.io, Crowd Supply, Tindie or OSHWA's certification
page; the README only links there. For each board this takes the first such link in the
README nearest the board (else the root README), checks the host's robots.txt (and its
Crawl-delay), and fetches the page once.

Usage: python fetch_links.py WORKDIR MANIFEST.jsonl [...]   (after fetch.py; reads WORKDIR/repos)
Writes WORKDIR/links/<id>.json: {"url", "host_kind", "status", "cache"}.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import threading
import urllib.robotparser
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).parent))
from fetch import Fetcher, load_rows  # noqa: E402

# (kind, pattern, canonical url builder)
LINKS = [
    ("adafruit", re.compile(r"https?://(?:www\.)?adafruit\.com/products?/(\d+)"), lambda m: f"https://www.adafruit.com/product/{m.group(1)}"),
    ("sparkfun", re.compile(r"https?://(?:www\.)?sparkfun\.com/products/(\d+)"), lambda m: f"https://www.sparkfun.com/products/{m.group(1)}"),
    ("sparkfun", re.compile(r"https?://(?:www\.)?sparkfun\.com/([a-z0-9][a-z0-9-]+\.html)"), lambda m: f"https://www.sparkfun.com/{m.group(1)}"),
    ("hackaday", re.compile(r"https?://(?:www\.)?hackaday\.io/project/(\d+)(-[\w-]+)?"), lambda m: f"https://hackaday.io/project/{m.group(1)}{m.group(2) or ''}"),
    ("oshwa", re.compile(r"https?://certification\.oshwa\.org/([a-z]{2}\d{6})\.html", re.I), lambda m: f"https://certification.oshwa.org/{m.group(1).lower()}.html"),
    ("crowdsupply", re.compile(r"https?://(?:www\.)?crowdsupply\.com/([\w-]+/[\w-]+)"), lambda m: f"https://www.crowdsupply.com/{m.group(1)}"),
    ("tindie", re.compile(r"https?://(?:www\.)?tindie\.com/products/([\w-]+/[\w-]+)"), lambda m: f"https://www.tindie.com/products/{m.group(1)}/"),
    ("olimex", re.compile(r"https?://(?:www\.)?olimex\.com/Products/([\w/.-]+)", re.I), lambda m: f"https://www.olimex.com/Products/{m.group(1).rstrip('/.')}"),
    ("soldered", re.compile(r"https?://(?:www\.)?soldered\.com/(?:[a-z]{2}/)?product/([\w-]+)"), lambda m: f"https://soldered.com/product/{m.group(1)}/"),
    ("tinkerforge", re.compile(r"https?://(?:www\.)?tinkerforge\.com/(en/doc/Hardware/[\w/.-]+\.html)"), lambda m: f"https://www.tinkerforge.com/{m.group(1)}"),
    ("pimoroni", re.compile(r"https?://shop\.pimoroni\.com/products/([\w-]+)"), lambda m: f"https://shop.pimoroni.com/products/{m.group(1)}"),
    ("oshwlab", re.compile(r"https?://oshwlab\.com/([\w.-]+/[\w.-]+)"), lambda m: f"https://oshwlab.com/{m.group(1)}"),
]
SKIP_PATH = re.compile(r"/(category|categories|search|blog|collections|cart|account)/", re.I)


def first_link(text: str) -> tuple[str, str] | None:
    best = None
    for kind, rx, build in LINKS:
        for m in rx.finditer(text):
            if SKIP_PATH.search(m.group(0)):
                continue
            if best is None or m.start() < best[0]:
                best = (m.start(), kind, build(m))
            break
    return (best[1], best[2]) if best else None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("work")
    ap.add_argument("manifests", nargs="+")
    ap.add_argument("--only-host", action="append", default=[])
    a = ap.parse_args()
    work = Path(a.work)
    f = Fetcher(work)
    ids_of: dict[tuple, list[str]] = {}
    for r in load_rows(a.manifests):
        if r["source"] == "github":
            o, n = urlparse(r["repo"]).path.strip("/").split("/")[:2]
            ids_of.setdefault((o.lower(), n.removesuffix(".git").lower(), r["commit"], r["pcb_path"]), []).append(r["id"])
    jobs: dict[str, list[tuple[str, str, str]]] = {}  # host -> [(id, kind, url)]
    for p in sorted((work / "repos" / "github.com").glob("*/*.json")):
        d = json.loads(p.read_text())
        for pcb, docs in d.get("board_docs", {}).items():
            hit = None
            for path in docs:
                c = d["files"].get(path, {}).get("cache")
                if c and (work / c).exists():
                    hit = first_link((work / c).read_text(errors="replace"))
                    if hit:
                        break
            if not hit:
                continue
            for bid in ids_of.get((d["owner"].lower(), d["repo"].lower(), d["commit"], pcb), []):
                jobs.setdefault(urlparse(hit[1]).netloc, []).append((bid, pcb, hit[0], hit[1]))
    # OSHWA certification pages named in the manifest notes (any host), kept beside the README link
    for r in load_rows(a.manifests):
        m = re.search(r"OSHWA ([A-Z]{2}\d{6})", r.get("notes") or "")
        if m:
            jobs.setdefault("certification.oshwa.org", []).append(
                (r["id"] + ".oshwa", r["pcb_path"], "oshwa", f"https://certification.oshwa.org/{m.group(1).lower()}.html"))
    if a.only_host:
        jobs = {h: v for h, v in jobs.items() if h in a.only_host}
    print({h: len(v) for h, v in jobs.items()}, flush=True)
    robots: dict[str, urllib.robotparser.RobotFileParser] = {}

    def do_host(h: str) -> None:
        rp = urllib.robotparser.RobotFileParser()
        st, txt = f.cached_get(f.host(h), f"https://{h}/robots.txt")
        rp.parse((txt or "").splitlines() if st == 200 else [])
        host = f.host(h)
        host.min_gap = max(2.0, float(rp.crawl_delay("*") or 0))
        robots[h] = rp
        for bid, pcb, kind, url in jobs[h]:
            outp = work / "links" / f"{bid}.json"
            if outp.exists():
                continue
            res = {"id": bid, "pcb_path": pcb, "url": url, "host_kind": kind, "status": None, "cache": None}
            if not rp.can_fetch("*", url):
                res["status"] = "robots-disallowed"
            else:
                st, _ = f.cached_get(host, url)
                res["status"] = st
                if st == 200:
                    res["cache"] = str(f.file_path(url).relative_to(work))
            outp.parent.mkdir(parents=True, exist_ok=True)
            outp.write_text(json.dumps(res))
        print(f"{h}: {len(jobs[h])} done", flush=True)

    with ThreadPoolExecutor(8) as ex:
        list(ex.map(do_host, sorted(jobs)))


if __name__ == "__main__":
    main()
