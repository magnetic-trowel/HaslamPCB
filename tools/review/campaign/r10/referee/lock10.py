# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Seal matched fixtures, rules, candidate, edit requests and before-images.

File paths stay in the private audit manifest. Published receipts use digests.
"""
from __future__ import annotations

from hashlib import sha256
import json
import math
from pathlib import Path

PCB = ".kicad_pcb"
SIDES = (".kicad_pro", ".kicad_dru")
REQUIRED = ("fixed", "roles", "loads", "checks")
OPTIONAL = ("operating", "switching", "observations", "thermal")
SCHEMA = "haslam.referee/10"


def read(path):
    def unique(pairs):
        if len(dict(pairs)) != len(pairs):
            raise ValueError("duplicate JSON key")
        return dict(pairs)
    def bad(_):
        raise ValueError("non-finite input")
    return json.loads(Path(path).read_text(encoding="utf-8-sig"),
                      object_pairs_hook=unique, parse_constant=bad)


def sha(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def digest(obj):
    return sha256(json.dumps(obj, sort_keys=True, allow_nan=False,
                             separators=(",", ":")).encode()).hexdigest()


def write(path, obj):
    text = json.dumps(obj, indent=2, sort_keys=True, allow_nan=False)
    path = Path(path)
    path.parent.mkdir(exist_ok=True, parents=True)
    tmp = path.with_suffix(path.suffix+".tmp")
    tmp.write_text(text+"\n", encoding="utf-8")
    tmp.replace(path)


def fixture(folder):
    folder = Path(folder)
    files = {key+".json": folder/(key+".json") for key in REQUIRED + OPTIONAL
             if key in REQUIRED or (folder/(key+".json")).is_file()}
    if ("operating.json" in files) != ("switching.json" in files):
        raise ValueError("operating and switching evidence must be paired")
    board = next((folder/(stem+PCB) for stem in ("human", "reference")
                  if (folder/(stem+PCB)).is_file()), None)
    if board is None:
        raise ValueError("no immutable populated board")
    # A neutral reference sidecar can accompany a human layout. Resolve each
    # extension separately so a supplied DRU can never disappear.
    files["source"+PCB] = board
    for ext in SIDES:
        for stem in ("reference", "human"):
            p = folder/(stem+ext)
            if p.is_file():
                files["source"+ext] = p
                break
    return files


def board_files(path):
    path = Path(path)
    if path.suffix != PCB:
        raise ValueError("expected .kicad_pcb")
    return {ext: path.with_suffix(ext) for ext in (PCB, *SIDES)
            if ext == PCB or path.with_suffix(ext).is_file()}


def hashes(paths):
    return {key: sha(path) for key, path in paths.items()}


def bind(row):
    # Never infer edit rights or selection from the suggested improvements.
    stage = row.get("stage", "layout")
    if stage not in ("edit", "layout"):
        raise ValueError("unknown stage")
    keys = ("board", "arm", "id")
    if not all(isinstance(row[k], str) and row[k] for k in keys):
        raise ValueError("nonempty board, arm and id required")
    if type(row["chosen"]) is not bool or type(row["seed"]) is not int:
        raise ValueError("expected integer seed and boolean chosen")
    label = {k: row[k] for k in (*keys, "chosen", "seed")}
    fixture_paths = fixture(row["data"])
    files = board_files(row["file"])
    lock = dict(stage=stage, fixture=hashes(fixture_paths), files=hashes(files))
    if "files" not in row and "pcb_sha256" not in row:
        raise ValueError("unsealed candidate")
    if row.get("files", lock["files"]) != lock["files"]:
        raise ValueError("candidate file set or digest changed")
    if row.get("pcb_sha256", lock["files"][PCB]) != lock["files"][PCB]:
        raise ValueError("candidate digest changed")
    if stage == "edit":
        if type(row.get("assisted", False)) is not bool:
            raise ValueError("expected boolean assisted mode")
        before = hashes(board_files(row["before"]))
        if row.get("edit"):
            edit = sha(row["edit"])
        elif row.get("edited") is False and before == lock["files"]:
            # Keep a rejected attempt in the denominator only with an exact
            # parent replay. Give its empty request a canonical binding.
            edit = sha256(b"{}\n").hexdigest()
        else:
            raise ValueError("an edit needs an exact request or an unchanged retained parent")
        lock.update(before=before, edit=edit, assisted=row.get("assisted", False))
        if row.get("before_sha256", lock["before"][PCB]) != lock["before"][PCB]:
            raise ValueError("before-image digest changed")
        if row.get("edit_sha256", lock["edit"]) != lock["edit"]:
            raise ValueError("request digest changed")
    elif any(row.get(k) is not None for k in ("before", "edit")):
        raise ValueError("set stage to edit for a copper edit")
    return dict(**label, case=digest(lock["fixture"]), job=digest(lock), lock=lock)


def seal(rows):
    if not isinstance(rows, list) or not rows:
        raise ValueError("expected nonempty audit list")
    labels, seen, selected, cases = [], set(), set(), {}
    for row in rows:
        rec = bind(row)
        match = rec["board"], rec["seed"]
        if cases.setdefault(match, rec["case"]) != rec["case"]:
            raise ValueError("fixture mismatch within pair")
        key = match + (rec["arm"],)
        if rec["chosen"] and key in selected:
            raise ValueError("multiple selected candidates for an arm")
        if rec["chosen"]:
            selected.add(key)
        if key+(rec["id"],) in seen:
            raise ValueError("duplicate candidate label")
        seen.add(key+(rec["id"],))
        labels.append(rec)
    return dict(schema=SCHEMA, rows=labels, manifest_sha256=digest(labels))
