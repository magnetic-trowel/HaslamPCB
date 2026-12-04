# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fetch manifest boards at their pinned commit into a local cache."""
import email.utils
import hashlib
import json
import re
import shutil
import subprocess
import tarfile
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

from . import boardfiles, tools
from .manifest import check_url, import_format, project_paths


def _raw_url(repo, commit, path):
    u = urllib.parse.urlparse(repo)
    slug = u.path.strip("/").removesuffix(".git")
    qpath = urllib.parse.quote(path)
    if u.netloc == "github.com":
        return f"https://raw.githubusercontent.com/{slug}/{commit}/{qpath}"
    if u.netloc == "gitlab.com" or u.netloc.startswith("gitlab.") or u.netloc == "gitlab.fabcloud.org":
        return f"https://{u.netloc}/{slug}/-/raw/{commit}/{qpath}"
    if u.netloc == "codeberg.org":
        return f"https://codeberg.org/{slug}/raw/commit/{commit}/{qpath}"
    return None


# Gentle with hosts (CLAUDE.md): one connection per host at a time (GitLab instances such as gitlab.fabcloud.org allow
# 60 unauthenticated raw GETs a minute and answer 429 to many worker threads), at most TRIES tries, and a 429/5xx waits
# the host's Retry-After in full; a file whose wait would pass RETRY_BUDGET s is given up instead.
RETRY_CODES = {429, 502, 503, 504}
TRIES = 3
RETRY_BUDGET = 600
MAX_BYTES = 1 << 30  # any one download or archive member; boards and vendor archives stay far below
_host_locks = {}  # host -> Lock held for the whole download, its retries and waits


def _retry_after(headers, attempt):
    """Seconds to wait: the Retry-After header (seconds or HTTP date), else 2, 4 s."""
    v = (headers or {}).get("Retry-After")
    if v:
        try:
            return max(float(v), 1)
        except ValueError:
            try:
                return max(email.utils.parsedate_to_datetime(v).timestamp() - time.time(), 1)
            except (TypeError, ValueError):
                pass
    return 2 ** (attempt + 1)


class _CheckedRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check_url(newurl, "redirect")  # every hop meets the rule the first URL met
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_opener = urllib.request.build_opener(_CheckedRedirect)


def _copy(src, out):
    """Stream src into the file out, at most MAX_BYTES (else ValueError); a failed copy leaves no file."""
    try:
        n = 0
        with open(out, "wb") as f:
            while chunk := src.read(1 << 20):
                n += len(chunk)
                if n > MAX_BYTES:
                    raise ValueError(f"{Path(out).name}: larger than {MAX_BYTES >> 20} MiB")
                f.write(chunk)
    except BaseException:
        Path(out).unlink(missing_ok=True)
        raise


def _verify(path, want, what):
    """sha256 of path; a file that does not match its pinned hash (want) is deleted, and the error names neither its
    digest nor its content (a row's URL must not make a hash oracle for whatever it points at)."""
    digest = sha256(path)
    if want and digest != want:
        Path(path).unlink()
        raise ValueError(f"{what} sha256 mismatch (manifest {want[:12]})")
    return digest


def _download(url, dest, timeout=120):
    """Fetch url into dest; False on 404."""
    check_url(url)
    with _host_locks.setdefault(urllib.parse.urlsplit(url).hostname, threading.Lock()):
        deadline = time.monotonic() + RETRY_BUDGET
        req = urllib.request.Request(url, headers={"User-Agent": "haslambench"})
        for attempt in range(TRIES):
            try:
                with _opener.open(req, timeout=timeout) as r:
                    _copy(r, dest)
                return True
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    return False
                delay = _retry_after(e.headers, attempt)
                if e.code not in RETRY_CODES or attempt + 1 == TRIES or time.monotonic() + delay > deadline:
                    raise
                time.sleep(delay)


def _git_fetch(repo, commit, paths, dest_dir):
    """Fallback for hosts without raw URLs: shallow fetch of one commit."""
    check_url(repo)
    if not re.fullmatch(r"[0-9a-f]{40}", commit or ""):
        raise ValueError(f"commit must be a full 40-hex SHA, not {commit!r}")
    got = {}
    with tempfile.TemporaryDirectory() as tmp:
        run = lambda *a: subprocess.run(["git", "-C", tmp, *a], check=True, capture_output=True, timeout=600)
        run("init", "-q")
        run("remote", "add", "--end-of-options", "origin", repo)
        run("fetch", "-q", "--depth", "1", "--filter=blob:none", "--end-of-options", "origin", commit)
        for key, p in paths.items():
            r = subprocess.run(["git", "-C", tmp, "show", "--end-of-options", f"{commit}:{p}"], capture_output=True,
                               timeout=300)
            if r.returncode == 0:
                out = dest_dir / Path(p).name
                out.write_bytes(r.stdout)
                got[key] = out
    return got


def _zip_fetch(entry, paths, dest_dir):
    """Download a design-file archive, check archive_sha256, extract the board and project files.

    Zip and tar (optionally compressed) archives are supported. A download that is neither
    is taken to be the board file itself (e.g. a single Zenodo file); its project files then
    come from `file_urls` ({key: {url, sha256}}), each checked against its own hash.
    """
    archive = dest_dir / "archive.zip"
    if not _download(entry["repo"], archive):
        raise FileNotFoundError(f"{entry['id']}: archive {entry['repo']} not found")
    _verify(archive, entry["archive_sha256"], f"{entry['id']}: archive")
    got = {}
    if not zipfile.is_zipfile(archive) and tarfile.is_tarfile(archive):
        with tarfile.open(archive) as t:
            for m in t:
                key = next((k for k, p in paths.items() if p == m.name), None)
                if key and m.isfile():
                    out = dest_dir / Path(m.name).name
                    with t.extractfile(m) as f:
                        _copy(f, out)
                    got[key] = out
        archive.unlink()
        return got
    if not zipfile.is_zipfile(archive):
        out = dest_dir / Path(entry["pcb_path"]).name
        archive.rename(out)
        got = {"kicad_pcb": out}
        for key, f in (entry.get("file_urls") or {}).items():
            if key in paths and key != "kicad_pcb":
                out = dest_dir / Path(paths[key]).name
                if _download(f["url"], out):
                    _verify(out, f["sha256"], f"{entry['id']}: {key}")
                    got[key] = out
        return got
    with zipfile.ZipFile(archive) as z:
        names = set(z.namelist())
        for key, p in paths.items():
            if p in names:
                if z.getinfo(p).file_size > MAX_BYTES:
                    raise ValueError(f"{entry['id']}: {p} is larger than {MAX_BYTES >> 20} MiB")
                out = dest_dir / Path(p).name
                with z.open(p) as f:
                    _copy(f, out)  # the declared size is the zip's say-so; _copy enforces the actual one
                got[key] = out
    archive.unlink()
    return got


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _import_board(src, fmt, dest_dir, timeout=1800):
    """Convert an Eagle/Allegro/Altium/PADS/... board to .kicad_pcb with `kicad-cli pcb import`.

    pcb_sha256 stays the hash of the upstream source file; the import is redone locally.
    """
    out = Path(dest_dir) / (Path(src).stem + ".kicad_pcb")
    cmd = [*tools.kicad_cli(), "pcb", "import", "--format", fmt, "-o", str(out), str(src)]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise tools.ToolError(f"pcb import timed out after {timeout}s")
    if r.returncode or not out.exists():
        raise tools.ToolError(f"pcb import ({fmt}) failed (rc={r.returncode}): {(r.stdout + r.stderr)[-400:]}")
    text = out.read_text(errors="replace")
    fixed, _ = boardfiles.art_zones_to_polys(boardfiles.fix_unloadable(text))
    if fixed != text:
        out.write_text(fixed)
    _drop_covered_micro_arcs(out)
    return out


def _drop_covered_micro_arcs(pcb):
    """Remove piles of sub-micron track arcs whose copper other items already cover.

    Only runs when a pile reaches boardfiles.MICRO_ARC_PILE, so ordinary boards with a few
    degenerate arcs keep their file as fetched. KiCad decides what is covered; the copper
    and connectivity stay the same, and DRC no longer stalls in its copper-union tests.
    """
    text = Path(pcb).read_text(errors="replace")
    if boardfiles.micro_arc_pile(text) < boardfiles.MICRO_ARC_PILE:
        return 0
    res = tools.run_ops("covered-micro-arcs", pcb, timeout=1800)
    fixed, n = boardfiles.remove_top_level(text, "arc", res["covered"])
    if n:
        Path(pcb).write_text(fixed)
    return n


# rows whose host asks automated clients not to fetch (robots.txt disallows raw/git paths): never fetched here,
# used only when already cached (as bench/scripts/build-corpus.sh's corpus.py --no-fetch-tag does)
NO_FETCH_TAGS = ("host-robots-restricted",)


class Restricted(Exception):
    """A board whose host's robots.txt disallows automated fetching, not in the cache."""


def fetch(entry, cache_dir, force=False):
    """Fetch board + project files into cache_dir/<id>/. Returns a dict of local paths. A row tagged with one of
    NO_FETCH_TAGS is never downloaded: it is returned from the cache, or Restricted is raised."""
    dest = Path(cache_dir) / entry["id"]
    meta_path = dest / "fetch.json"
    if meta_path.exists() and not force:
        return json.loads(meta_path.read_text())
    bad = sorted(set(entry.get("tags") or []) & set(NO_FETCH_TAGS))
    if bad:
        raise Restricted(f"not fetched: tagged {', '.join(bad)} (the host's robots.txt disallows automated fetching); "
                         f"use it only from an existing cache")
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    paths = {"kicad_pcb": entry["pcb_path"], **project_paths(entry)}
    got = {}
    raw = None if entry.get("archive_sha256") else _raw_url(entry["repo"], entry["commit"], entry["pcb_path"])
    if entry.get("archive_sha256"):
        got = _zip_fetch(entry, paths, dest)
    elif raw:
        for key, p in paths.items():
            out = dest / Path(p).name
            if _download(_raw_url(entry["repo"], entry["commit"], p), out):
                got[key] = out
        if "kicad_pcb" not in got:
            # the raw URL is guessed from the host name, which goes stale when a project moves
            # (gitlab.cba.mit.edu redirects to a Forgejo with other URLs); git follows redirects
            try:
                got = _git_fetch(entry["repo"], entry["commit"], paths, dest) or got
            except subprocess.SubprocessError:
                pass
    else:
        got = _git_fetch(entry["repo"], entry["commit"], paths, dest)
    if "kicad_pcb" not in got:
        raise FileNotFoundError(f"{entry['id']}: {entry['pcb_path']} not found at {entry['commit']}")
    digest = _verify(got["kicad_pcb"], entry.get("pcb_sha256"), entry["id"])
    fmt = import_format(entry["pcb_path"])
    if fmt:
        got["source_pcb"] = got["kicad_pcb"]
        got["kicad_pcb"] = _import_board(got["source_pcb"], fmt, dest)
    else:
        text = got["kicad_pcb"].read_text(errors="replace")
        fixed = boardfiles.fix_unloadable(text)
        if fixed != text:
            got["kicad_pcb"].write_text(fixed)
        _drop_covered_micro_arcs(got["kicad_pcb"])
    meta = {k: str(v) for k, v in got.items()}
    meta.update(id=entry["id"], pcb_sha256=digest, repo=entry["repo"], commit=entry.get("commit"))
    meta_path.write_text(json.dumps(meta, indent=1))
    return meta
