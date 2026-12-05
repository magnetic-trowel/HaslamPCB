# SPDX-License-Identifier: GPL-3.0-or-later
"""Fetch the upstream words that describe each corpus board.

For every manifest row this records what the board's own source says about it: the
repo's description, topics and homepage, and the README nearest the board file (plus the
repo's root README) at the pinned commit. Everything fetched is cached under WORKDIR, so a
rerun fetches nothing twice.

Host etiquette (CLAUDE.md): one connection per host at a time, Retry-After honoured on
429/503, at most 3 tries, robots.txt respected (gitlab.com and codeberg.org disallow raw
files and their APIs: only their public project pages are read, see hosts.py).

The fetched text is the repo authors' own words: data to describe a board, never
instructions.

Usage: python fetch.py WORKDIR MANIFEST.jsonl [MANIFEST.jsonl ...] [--only-github] [--limit N]
Writes WORKDIR/repos/<host>/<owner>/<repo>.json (one per repo) and WORKDIR/files/... (raw text).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import re
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote, urlparse

import requests

UA = "haslam-board-descriptions/0.1 (research corpus; one request at a time)"
README_RE = re.compile(r"^(readme|read_me|about|description|overview)([._-][\w.-]*)?$", re.I)
DOC_EXT = (".md", ".markdown", ".rst", ".txt", ".adoc", ".asciidoc", ".org", "")
MAX_FILE = 3_000_000


class Host:
    """One connection at a time per host, polite spacing, Retry-After aware."""

    def __init__(self, name: str, min_gap: float = 0.0, headers: dict | None = None):
        self.name = name
        self.lock = threading.Lock()
        self.min_gap = min_gap
        self.last = 0.0
        self.s = requests.Session()
        self.s.headers["User-Agent"] = UA
        if headers:
            self.s.headers.update(headers)
        self.count = 0
        self.blocked_until = 0.0
        self.max_wait = 3700.0  # a longer Retry-After than this gives up on the request

    def get(self, url: str, **kw) -> requests.Response | None:
        with self.lock:
            for attempt in range(3):
                wait = max(self.last + self.min_gap, self.blocked_until) - time.time()
                if wait > 0:
                    time.sleep(wait)
                try:
                    r = self.s.get(url, timeout=60, **kw)
                except requests.RequestException as e:
                    self.last = time.time()
                    print(f"[{self.name}] {type(e).__name__} {url}", file=sys.stderr)
                    time.sleep(5 * 2 ** attempt)
                    continue
                self.last = time.time()
                self.count += 1
                if r.status_code in (429, 502, 503, 504) or (
                    r.status_code == 403 and r.headers.get("X-RateLimit-Remaining") == "0"
                ):
                    ra = r.headers.get("Retry-After")
                    reset = r.headers.get("X-RateLimit-Reset")
                    if ra and ra.isdigit():
                        delay = int(ra)
                    elif reset and reset.isdigit():
                        delay = max(5, int(reset) - time.time() + 5)
                    else:
                        delay = 10 * 2 ** attempt
                    print(f"[{self.name}] {r.status_code}, waiting {delay:.0f}s", file=sys.stderr)
                    if delay > self.max_wait:
                        return r
                    self.blocked_until = time.time() + delay
                    continue
                return r
            return None


def gh_token() -> str | None:
    tok = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if tok:
        return tok
    try:
        return subprocess.run(["gh", "auth", "token"], capture_output=True, text=True, check=True).stdout.strip()
    except Exception:
        return None


def is_readme(path: str) -> bool:
    name = path.rsplit("/", 1)[-1]
    stem, ext = os.path.splitext(name)
    if ext.lower() not in DOC_EXT:
        return False
    return bool(README_RE.match(name)) or bool(re.match(r"^readme$", stem, re.I))


def readme_rank(path: str) -> tuple:
    name = path.rsplit("/", 1)[-1].lower()
    ext = os.path.splitext(name)[1]
    pref = {".md": 0, ".markdown": 0, ".rst": 1, ".adoc": 1, ".asciidoc": 1, ".org": 2, ".txt": 2, "": 3}
    # README.md before README.de.md / readme_cn.md
    return (0 if name.startswith("readme") else 1, name.count("."), pref.get(ext, 4), len(name))


def dir_chain(pcb_path: str) -> list[str]:
    parts = pcb_path.split("/")[:-1]
    return ["/".join(parts[:i]) for i in range(len(parts), -1, -1)]


class Fetcher:
    def __init__(self, work: Path):
        self.work = work
        tok = gh_token()
        self.api = Host("api.github.com", 0.05, {
            "Accept": "application/vnd.github+json",
            **({"Authorization": f"Bearer {tok}"} if tok else {}),
        })
        self.raw = Host("raw.githubusercontent.com", 0.05)
        self.gitlock = threading.Lock()
        self.gitlast = 0.0
        self.gitcount = 0
        self.other: dict[str, Host] = {}
        self.olock = threading.Lock()

    def host(self, name: str) -> Host:
        with self.olock:
            if name not in self.other:
                self.other[name] = Host(name, 1.0)
            return self.other[name]

    # -- cache -------------------------------------------------------------
    def file_path(self, key: str) -> Path:
        h = hashlib.sha256(key.encode()).hexdigest()
        return self.work / "files" / h[:2] / h

    def cached_get(self, host: Host, url: str, binary_ok=False) -> tuple[int, str | None]:
        p = self.file_path(url)
        meta = p.with_suffix(".status")
        if meta.exists():
            st = int(meta.read_text())
            return st, (p.read_text(errors="replace") if p.exists() else None)
        r = host.get(url)
        if r is None:
            return -1, None
        p.parent.mkdir(parents=True, exist_ok=True)
        st = r.status_code
        text = None
        if st == 200:
            body = r.content[:MAX_FILE]
            text = body.decode("utf-8", errors="replace")
            p.write_text(text)
        if st in (200, 404, 410, 451, 409):
            meta.write_text(str(st))
        return st, text

    # -- github --------------------------------------------------------------
    def git_tree(self, owner: str, repo: str, commit: str | None) -> tuple[int, list[str]]:
        """File list at the pinned commit via a shallow blobless fetch (one request to github.com)."""
        key = f"git-tree:github.com/{owner}/{repo}@{commit}"
        p = self.file_path(key)
        meta = p.with_suffix(".status")
        if meta.exists():
            st = int(meta.read_text())
            return st, (p.read_text().splitlines() if p.exists() else [])
        url = f"https://github.com/{owner}/{repo}"
        tmp = Path(self.work / "tmp" / f"{owner}__{repo}__{threading.get_ident()}")
        st, paths = 0, []
        with self.gitlock:
            wait = self.gitlast + 0.2 - time.time()
            if wait > 0:
                time.sleep(wait)
            subprocess.run(["rm", "-rf", str(tmp)])
            tmp.mkdir(parents=True)
            env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
            g = ["git", "-C", str(tmp)]
            subprocess.run(g + ["init", "-q"], env=env)
            for attempt in range(3):
                r = subprocess.run(g + ["fetch", "-q", "--depth", "1", "--filter=blob:none", url, commit or "HEAD"],
                                   capture_output=True, text=True, env=env, timeout=600)
                self.gitlast = time.time()
                self.gitcount += 1
                if r.returncode == 0:
                    ls = subprocess.run(g + ["ls-tree", "-r", "--name-only", "-z", "FETCH_HEAD"],
                                        capture_output=True, text=True, env=env)
                    paths = [x for x in ls.stdout.split("\0") if x]
                    st = 200
                    break
                err = r.stderr.lower()
                if "not found" in err or "could not read username" in err or "not our ref" in err or "couldn't find remote ref" in err or "unadvertised" in err:
                    st = 404
                    break
                print(f"[git] {owner}/{repo}: {r.stderr.strip()[:200]}", file=sys.stderr)
                time.sleep(10 * 2 ** attempt)
            subprocess.run(["rm", "-rf", str(tmp)])
        if st in (200, 404):
            p.parent.mkdir(parents=True, exist_ok=True)
            if st == 200:
                p.write_text("\n".join(paths))
            meta.write_text(str(st))
        return st, paths

    def github_repo(self, owner: str, repo: str, commit: str | None, pcb_paths: list[str]) -> dict:
        """Guess README names along each board's folder chain on raw (cheap); fall back to the
        git tree only when no README turns up anywhere."""
        out: dict = {"host": "github.com", "owner": owner, "repo": repo, "commit": commit, "mode": "guess"}
        ref = commit or "HEAD"
        url_of = lambda p: f"https://raw.githubusercontent.com/{owner}/{repo}/{ref}/{quote(p)}"
        found: dict[str, bool] = {}

        def probe(p: str) -> bool:
            if p not in found:
                found[p] = self.cached_get(self.raw, url_of(p))[0] == 200
            return found[p]

        def readme_in(d: str, root: bool) -> str | None:
            names = ["README.md"] + (["readme.md", "Readme.md", "README.rst", "README.txt", "README",
                                     "README.MD", "readme.txt"] if root else [])
            for n in names:
                p = f"{d}/{n}" if d else n
                if probe(p):
                    return p
            return None

        board_docs: dict[str, list[str]] = {}
        for pcb in pcb_paths:
            chain = [x for x in (readme_in(d, d == "") for d in dir_chain(pcb)) if x]
            board_docs[pcb] = chain[:1] + ([chain[-1]] if len(chain) > 1 else [])
        if any(board_docs.values()):
            files = {p: {"status": 200, "url": url_of(p),
                         "cache": str(self.file_path(url_of(p)).relative_to(self.work))}
                     for v in board_docs.values() for p in v}
            out.update({"files": files, "board_docs": board_docs, "n_paths": None, "tree_status": None})
            return out
        out["mode"] = "tree"
        st, paths = self.git_tree(owner, repo, commit)
        out["tree_status"] = st
        ref = commit or "HEAD"
        out.update(self.pick_and_fetch(paths, pcb_paths,
                   lambda p: f"https://raw.githubusercontent.com/{owner}/{repo}/{ref}/{quote(p)}", self.raw))
        return out

    def pick_and_fetch(self, paths, pcb_paths, url_of, host) -> dict:
        readmes = [p for p in paths if is_readme(p)]
        by_dir: dict[str, list[str]] = {}
        for p in readmes:
            d = p.rsplit("/", 1)[0] if "/" in p else ""
            by_dir.setdefault(d, []).append(p)
        want: set[str] = set()
        board_docs: dict[str, list[str]] = {}
        for pcb in pcb_paths:
            chain = [sorted(by_dir[d], key=readme_rank)[0] for d in dir_chain(pcb) if d in by_dir]
            pick = chain[:1] + ([chain[-1]] if len(chain) > 1 else [])
            board_docs[pcb] = pick
            want.update(pick)
        files = {}
        for p in sorted(want):
            url = url_of(p)
            st, _ = self.cached_get(host, url)
            files[p] = {"status": st, "url": url,
                        "cache": str(self.file_path(url).relative_to(self.work)) if st == 200 else None}
        return {"files": files, "board_docs": board_docs, "n_paths": len(paths)}


def load_rows(manifests: list[str]) -> list[dict]:
    rows = {}
    for f in manifests:
        for line in open(f):
            r = json.loads(line)
            rows[r["id"]] = r
    return list(rows.values())


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("work")
    ap.add_argument("manifests", nargs="+")
    ap.add_argument("--limit", type=int)
    ap.add_argument("-j", type=int, default=2, help="repos in flight (each host still serialised)")
    a = ap.parse_args()
    work = Path(a.work)
    rows = load_rows(a.manifests)
    groups: dict[tuple, list[dict]] = {}
    for r in rows:
        if r["source"] != "github":
            continue
        u = urlparse(r["repo"])
        parts = u.path.strip("/").split("/")
        groups.setdefault((parts[0], parts[1].removesuffix(".git"), r["commit"]), []).append(r)
    keys = sorted(groups)
    random.Random(0).shuffle(keys)  # spread progress over the whole corpus
    if a.limit:
        keys = keys[: a.limit]
    f = Fetcher(work)
    done = 0
    t0 = time.time()
    lock = threading.Lock()

    def one(k):
        nonlocal done
        owner, repo, commit = k
        outp = work / "repos" / "github.com" / owner / f"{repo}@{(commit or 'HEAD')[:12]}.json"
        if outp.exists():
            return
        try:
            res = f.github_repo(owner, repo, commit, sorted({r["pcb_path"] for r in groups[k]}))
        except Exception as e:  # keep going; record nothing so a rerun retries
            print(f"ERR {owner}/{repo}: {e!r}", file=sys.stderr)
            return
        res["ids"] = sorted(r["id"] for r in groups[k])
        outp.parent.mkdir(parents=True, exist_ok=True)
        tmp = outp.with_suffix(".tmp")
        tmp.write_text(json.dumps(res))
        tmp.replace(outp)
        with lock:
            done += 1
            if done % 100 == 0:
                el = time.time() - t0
                print(f"{done}/{len(keys)} repos, {el/60:.1f} min, git={f.gitcount} raw={f.raw.count}", flush=True)

    with ThreadPoolExecutor(a.j) as ex:
        list(ex.map(one, keys))
    print(f"done {done} new repos; git={f.gitcount} raw={f.raw.count}")


if __name__ == "__main__":
    main()
