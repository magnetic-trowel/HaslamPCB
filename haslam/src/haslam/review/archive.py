# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Immutable editor checkpoints. The caller supplies trusted verification evidence."""
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3

from .summary import digest

SUFFIXES = (".kicad_pcb", ".kicad_pro", ".kicad_dru", ".haslam_intent.json")


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _name(key):
    if not isinstance(key, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", key):
        raise ValueError("invalid checkpoint name")
    return key


class Archive:
    """One database per brief. Failed attempts are separate from saved geometry."""

    def __init__(self, path, brief):
        self.db = sqlite3.connect(path)
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS meta(id INTEGER PRIMARY KEY, brief TEXT);
            CREATE TABLE IF NOT EXISTS blobs(hash TEXT PRIMARY KEY, data BLOB);
            CREATE TABLE IF NOT EXISTS revisions(name TEXT PRIMARY KEY, record TEXT);
            CREATE TABLE IF NOT EXISTS failures(id INTEGER PRIMARY KEY, record TEXT);
        """)
        key = digest(brief)
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO meta VALUES(1,?)", (key,))
            stored = self.db.execute("SELECT brief FROM meta WHERE id=1").fetchone()[0]
        if stored != key:
            self.db.close()
            raise ValueError("archive belongs to a different brief")

    def get(self, name):
        row = self.db.execute("SELECT record FROM revisions WHERE name=?", (_name(name),)).fetchone()
        if not row:
            raise ValueError("unknown parent")
        result = json.loads(row[0])
        files = result["files"]
        if (result["name"] != name or SUFFIXES[0] not in files or files.keys()-set(SUFFIXES)
                or digest(files) != result["snapshot"]):
            raise ValueError("invalid checkpoint")
        return result

    def matches(self, name, path):
        """Require the exact board and sidecars before reusing an editor directory."""
        files = self.get(name)["files"]
        path = Path(path)
        if path.suffix != SUFFIXES[0]:
            return False
        for suffix in SUFFIXES:
            item = path.with_suffix(suffix)
            if item.is_symlink():
                return False
            if suffix in files:
                if not item.is_file() or _sha(item.read_bytes()) != files[suffix]:
                    return False
            elif item.exists():
                return False
        return True

    def failed(self, parent, request, reason):
        if parent is not None:
            self.get(parent)
        with self.db:
            self.db.execute("INSERT INTO failures(record) VALUES(?)",
                            (json.dumps(dict(parent=parent, request=request, reason=str(reason))),))

    def save(self, name, path, *, parent=None, request=None, evidence=None):
        _name(name)
        path = Path(path)
        if path.suffix != SUFFIXES[0]:
            raise ValueError("expected .kicad_pcb")
        data = {s: path.with_suffix(s).read_bytes() for s in SUFFIXES if path.with_suffix(s).is_file()}
        hashes = {s: _sha(b) for s, b in data.items()}
        if SUFFIXES[0] not in hashes:
            raise FileNotFoundError(path)
        board = hashes[SUFFIXES[0]]
        evidence = {} if evidence is None else evidence
        if not isinstance(evidence, dict) or not isinstance(evidence.get("violations", []), list):
            raise ValueError("expected evidence with optional violations array")
        if evidence and evidence.get("board_sha256") != board:
            raise ValueError("evidence for another board")
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            if parent is None and self.db.execute("SELECT 1 FROM revisions LIMIT 1").fetchone():
                raise ValueError("parent required")
            previous = self.get(parent) if parent is not None else {}
            if parent and any(hashes.get(s) != previous["files"].get(s) for s in SUFFIXES[1:]):
                raise ValueError("project sidecars changed")
            old = previous.get("evidence", {}).get("violations")
            new = evidence.get("violations")
            added = cleared = None
            if old is not None and new is not None:
                added = [item for item in new if item not in old]
                cleared = [item for item in old if item not in new]
            row = dict(name=name, parent=parent, files=hashes, request=request,
                       evidence=evidence, added=added, cleared=cleared, snapshot=digest(hashes))
            for s, blob in data.items():
                self.db.execute("INSERT OR IGNORE INTO blobs VALUES(?,?)", (hashes[s], blob))
            self.db.execute("INSERT INTO revisions VALUES(?,?)",
                            (name, json.dumps(row, allow_nan=False)))
        return row

    def checkout(self, name, path):
        """Branch or roll back into a fresh editor directory without overwriting files."""
        row = self.get(name)
        path = Path(path)
        if path.suffix != SUFFIXES[0]:
            raise ValueError("invalid checkpoint")
        if any(path.with_suffix(s).exists() or path.with_suffix(s).is_symlink() for s in SUFFIXES):
            raise FileExistsError(path)
        blobs = {}
        for suffix, key in row["files"].items():
            found = self.db.execute("SELECT data FROM blobs WHERE hash=?", (key,)).fetchone()
            if not found or _sha(found[0]) != key:
                raise ValueError("checkpoint damaged")
            blobs[suffix] = found[0]
        path.parent.mkdir(parents=True, exist_ok=True)
        # Create the board last. A restart must still check matches() after
        # an interrupted write. Roll back only files created by this call.
        created = {}
        try:
            for suffix in reversed(SUFFIXES):
                if suffix in blobs:
                    target = path.with_suffix(suffix)
                    with target.open("xb") as out:
                        created[target] = os.fstat(out.fileno())
                        out.write(blobs[suffix])
            if not self.matches(name, path):
                raise ValueError("checkout changed during restore")
        except BaseException:
            for target, identity in reversed(created.items()):
                try:
                    if os.path.samestat(identity, target.lstat()):
                        target.unlink()
                except OSError:
                    pass
            raise
        return row

    def close(self):
        self.db.close()
