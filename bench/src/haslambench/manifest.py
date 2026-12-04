# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Board manifests: one JSON object per line pointing at a board in a public repo.

Boards are never redistributed; the harness fetches them at a pinned commit.
"""
import ipaddress
import json
import re
import socket
import urllib.parse
from pathlib import Path

REQUIRED = ("id", "repo", "pcb_path", "license")
KEYS = REQUIRED + ("source", "sch_path", "pcb_sha256", "license_evidence", "license_tier",
                   "kicad_file_version", "layers", "footprints", "nets", "tracks", "vias", "zones",
                   "board_mm", "routed", "tags", "dataset", "notes", "archive_sha256", "file_urls")
# Least to most restrictive. noncommercial rows are for private,
# non-commercial evaluation only and never feed redistributed data products.
TIERS = ("permissive", "weak-copyleft", "copyleft", "reciprocal-hardware", "noncommercial")
# Non-KiCad board formats that `kicad-cli pcb import` converts at fetch time.
# .brd is Eagle XML or Cadence Allegro binary; kicad-cli detects which.
IMPORT_FORMATS = {".brd": "auto", ".pcbdoc": "altium", ".asc": "pads", ".cpa": "cadstar"}


def import_format(pcb_path):
    """kicad-cli import format for a non-KiCad board path, or None for .kicad_pcb."""
    return IMPORT_FORMATS.get(Path(pcb_path).suffix.lower())


class ManifestError(ValueError):
    pass


TEST_HOSTS = set()  # loopback hosts the tests serve from (over http too); nothing else adds to it


def check_url(url, where="url"):
    """url, if it is https:// to a public host name or a global IP literal; else ManifestError.

    Every URL fetched (manifest rows, redirect hops, git remotes) meets this rule: no file://, http://, loopback,
    private or link-local hosts. Only the literal host is checked: a public name that resolves to a private address
    (DNS rebinding) is out of scope."""
    u = urllib.parse.urlsplit(url)
    host = (u.hostname or "").rstrip(".")
    if host in TEST_HOSTS:
        return url
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        try:  # 127.1, 0x7f.1 and 2130706433 reach an IPv4 address too
            ip = ipaddress.ip_address(socket.inet_aton(host))
        except OSError:
            ip = None
    public = ip.is_global and not ip.is_multicast if ip else "." in host and not host.endswith(".localhost")
    if u.scheme != "https" or not public:
        raise ManifestError(f"{where}: {url!r} is not an https:// URL on a public host")
    return url


def validate(entry, lineno=0):
    where = f"line {lineno} ({entry.get('id', '?')})"
    missing = [k for k in REQUIRED if not entry.get(k)]
    if missing:
        raise ManifestError(f"{where}: missing {missing}")
    # ids name directories (cache, tasks, results, corpus) and land on command lines: no ".", "..", hidden names or "-x"
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", entry["id"]):
        raise ManifestError(f"{where}: id must be a slug starting with a letter or digit")
    if entry.get("archive_sha256"):
        # zip download (vendor design-file archives): pinned by the archive hash instead of a commit
        if not re.fullmatch(r"[0-9a-f]{64}", entry["archive_sha256"]) or entry.get("commit"):
            raise ManifestError(f"{where}: archive rows need a 64-hex archive_sha256 and commit null")
    elif not re.fullmatch(r"[0-9a-f]{40}", entry.get("commit") or ""):
        raise ManifestError(f"{where}: commit must be a full 40-hex SHA")
    for key, f in (entry.get("file_urls") or {}).items():
        # project files of a single-file download row, each pinned by its own hash
        if not entry.get("archive_sha256") or not isinstance(f, dict) or not f.get("url") \
                or not re.fullmatch(r"[0-9a-f]{64}", f.get("sha256") or ""):
            raise ManifestError(f"{where}: file_urls[{key}] needs url and 64-hex sha256 on an archive row")
        check_url(f["url"], f"{where}: file_urls[{key}]")
    check_url(entry["repo"], where)
    if not entry["pcb_path"].endswith(".kicad_pcb") and not import_format(entry["pcb_path"]):
        raise ManifestError(f"{where}: pcb_path must be a .kicad_pcb file or one of {sorted(IMPORT_FORMATS)}")
    tier = entry.get("license_tier")
    if tier is not None and tier not in TIERS:
        raise ManifestError(f"{where}: license_tier must be one of {TIERS}")
    return entry


def load(path, only=None, tiers=None, tags=None, limit=None):
    """Load and validate a manifest; optional filters by id, license tier and tag."""
    entries, seen = [], set()
    with open(path) as f:
        for i, line in enumerate(f, 1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            e = validate(json.loads(line), i)
            if e["id"] in seen:
                raise ManifestError(f"line {i}: duplicate id {e['id']}")
            seen.add(e["id"])
            if only and e["id"] not in only:
                continue
            if tiers and e.get("license_tier") not in tiers:
                continue
            if tags and not set(tags) & set(e.get("tags") or []):
                continue
            entries.append(e)
    return entries[:limit] if limit else entries


def project_paths(entry):
    """Sibling project files with the same stem as the board (may not exist upstream)."""
    pcb = Path(entry["pcb_path"])
    if import_format(pcb):
        return {}
    return {"kicad_pro": str(pcb.with_suffix(".kicad_pro")),
            "kicad_dru": str(pcb.with_suffix(".kicad_dru"))}
