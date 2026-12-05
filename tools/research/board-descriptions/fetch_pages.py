# SPDX-License-Identifier: GPL-3.0-or-later
"""Fetch the public project page of each non-GitHub corpus board.

Gitea/Forgejo hosts (codeberg.org, hub.allspice.io, ...) render the repo description and the
root README into the project page; GitLab hosts give the project description in a meta tag;
Zenodo record pages hold the record description; docs.arduino.cc product pages describe the
board. Raw files and APIs on those hosts are disallowed by robots.txt and are not fetched.
Each URL is checked against the host's robots.txt first; hosts whose policy forbids feeding
machine-learning datasets (git.sr.ht) are skipped outright.

Usage: python fetch_pages.py WORKDIR MANIFEST.jsonl [...]
Writes WORKDIR/pages/<id>.json per board: {"url", "status", "kind", "cache"}.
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
from fetch import Host, Fetcher, load_rows  # noqa: E402

GITEA = {"codeberg.org", "hub.allspice.io", "git.frzn.dev", "gitea.osmocom.org", "gogs.zenerdio.de",
         "git.defproc.co.uk"}
GITLAB = {"gitlab.com", "gitlab.cern.ch", "gitlab.cba.mit.edu", "source.mnt.re", "source.puri.sm",
          "openbeagle.org", "gitlab.kit.edu", "gitlab.awi.de", "gitlab.postmarketos.org"}
SKIP_HOSTS = {"git.sr.ht", "openbeagle.org"}  # sr.ht robots.txt: no ML datasets; openbeagle: Anubis anti-AI-scraper wall
DELAY = {"zenodo.org": 10.0, "gitlab.com": 15.0}
GIVE_UP_ON_429 = {"gitlab.com"}  # refused us twice for ~1 h: stop at its first 429


def landing(r: dict) -> tuple[str | None, str]:
    u = urlparse(r["repo"])
    h = u.netloc
    if h in SKIP_HOSTS:
        return None, "skipped-policy"
    if h in GITEA or h in GITLAB:
        path = u.path.rstrip("/").removesuffix(".git")
        return f"https://{h}{path}", "gitea" if h in GITEA else "gitlab"
    if h == "zenodo.org":
        m = re.search(r"/records/(\d+)", r["repo"])
        return (f"https://zenodo.org/records/{m.group(1)}", "zenodo") if m else (None, "none")
    m = re.search(r"https?://docs\.arduino\.cc/hardware/[\w./-]+", r.get("notes") or "")
    if m or h == "docs.arduino.cc":
        if m:
            return m.group(0).rstrip(".;,"), "arduino"
        m2 = re.search(r"docs\.arduino\.cc/hardware/([\w-]+)", r.get("notes") or "")
        return (f"https://docs.arduino.cc/hardware/{m2.group(1)}", "arduino") if m2 else (None, "none")
    if h == "fabacademy.org":
        m = re.search(r"(https://fabacademy\.org/\d{4}/labs/[^/]+/students/[^/]+/)", r["repo"])
        return (m.group(1), "fabacademy") if m else (None, "none")
    return None, "none"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("work")
    ap.add_argument("manifests", nargs="+")
    ap.add_argument("--skip-host", action="append", default=[], help="host that refused us (429): leave it for a later run")
    a = ap.parse_args()
    work = Path(a.work)
    f = Fetcher(work)
    robots: dict[str, urllib.robotparser.RobotFileParser] = {}
    rlock = threading.Lock()
    by_host: dict[str, list[dict]] = {}
    for r in load_rows(a.manifests):
        if r["source"] == "github":
            continue
        by_host.setdefault(urlparse(r["repo"]).netloc, []).append(r)

    def allowed(url: str) -> bool:
        h = urlparse(url).netloc
        with rlock:
            if h not in robots:
                rp = urllib.robotparser.RobotFileParser()
                st, txt = f.cached_get(f.host(h), f"https://{h}/robots.txt")
                rp.parse((txt or "").splitlines() if st == 200 else [])
                robots[h] = rp
        return robots[h].can_fetch("*", url)

    def do_host(h: str) -> None:
        for r in by_host[h]:
            outp = work / "pages" / f"{r['id']}.json"
            if outp.exists():
                continue
            url, kind = landing(r)
            res = {"id": r["id"], "url": url, "kind": kind, "status": None, "cache": None}
            if url and not allowed(url):
                res["kind"] = "robots-disallowed"
            elif url:
                host = f.host(urlparse(url).netloc)
                host.min_gap = DELAY.get(urlparse(url).netloc, 1.0)
                if urlparse(url).netloc in GIVE_UP_ON_429:
                    host.max_wait = 0
                st, _ = f.cached_get(host, url)
                if st == 429:
                    print(f"{h}: 429, stopping this host", flush=True)
                    return
                res["status"] = st
                if st == 200:
                    res["cache"] = str(f.file_path(url).relative_to(work))
            outp.parent.mkdir(parents=True, exist_ok=True)
            outp.write_text(json.dumps(res))
        print(f"{h}: {len(by_host[h])} rows done", flush=True)

    with ThreadPoolExecutor(6) as ex:  # different hosts in parallel; each host serialised
        list(ex.map(do_host, sorted(h for h in by_host if h not in a.skip_host)))


if __name__ == "__main__":
    main()
