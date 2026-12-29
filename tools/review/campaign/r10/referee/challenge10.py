# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Challenge the referee with a clean released edit and negative controls.

The input row needs at least one requested new track and a populated fixed
anchor. Mutations stay under a temporary directory and never alter a design.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from pathlib import Path
import shutil
import tempfile

from run10 import independent
import lock10 as lock


def challenge(row):
    independent()
    from haslam.board import sexpr
    from haslam.board.kicad_file import load
    import native10
    import gate9
    rec = lock.bind(row)
    board = Path(row["file"])
    folder = Path(row["data"])
    roles = lock.read(folder/"roles.json")
    protected = roles.get("preserve_nets", [])
    approved = roles.get("editable_nets", list(lock.read(folder/"loads.json")))
    request = lock.read(row["edit"])
    def proof(edit):
        return gate9.gate(row["before"], board, edit, editable=approved,
                          preserve=protected, assisted=row.get("assisted", False),
                          source_sha256=rec["lock"]["before"][lock.PCB],
                          saved_sha256=rec["lock"]["files"][lock.PCB])
    correct = proof(request)
    if not correct["eligible"]:
        raise ValueError("expected a clean input edit")
    bad = deepcopy(request)
    if not bad.get("geometry", {}).get("tracks"):
        raise ValueError("control needs a requested track")
    bad["geometry"]["tracks"].pop()
    if proof(bad)["eligible"]:
        raise AssertionError("unrequested track passed")

    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        original = load(board)
        source = load(lock.fixture(folder)["source"+lock.PCB])
        anchors = lock.read(folder/"fixed.json")
        moved = deepcopy(original)
        part = next(f for f in moved.footprints if f.ref in anchors)
        part.x += 1.
        if part.ref not in native10._geometry(source, moved, anchors)["changed_anchors"]:
            raise AssertionError("moved anchor passed")
        changed = deepcopy(original)
        pin = next(p for f in changed.footprints for p in f.pads if p.net)
        pin.net = ""
        issues = []
        native10.check_identity(source, changed, anchors, issues, "tampered")
        if "tampered parts" not in issues:
            raise AssertionError("altered pin passed")

        for label in ("stale", "open", "rules"):
            path = root/(label+lock.PCB)
            for suffix, p in lock.board_files(board).items():
                shutil.copyfile(p, path.with_suffix(suffix))
            if label == "rules":
                pro = path.with_suffix(".kicad_pro")
                cfg = lock.read(pro)
                cfg.setdefault("board", {})["design_settings"] = {}
                lock.write(pro, cfg)
            else:
                text = path.read_text(encoding="utf-8")
                heads = ("filled_polygon",) if label == "stale" else ("segment","via","filled_polygon")
                path.write_text(sexpr.strip_blocks(text, heads=heads), encoding="utf-8")
            trial = dict(board="control", arm=label, seed=1, chosen=True, id=label,
                         data=folder, file=path, files=lock.hashes(lock.board_files(path)))
            out, _, _ = native10.check(trial, lock.bind(trial), root/label)
            if out["strict"]:
                raise AssertionError("accepted "+label)
            if label == "stale" and (not out["refill_clean"] or not out["changed_fill_mm2"]):
                raise AssertionError("expected a recoverable stale pour")
            if label == "open" and not out["saved"]["opens"]:
                raise AssertionError("check board for redundant poured paths")
            if label == "rules" and not any("project" in k for k in out["issues"]):
                raise AssertionError("missing sidecar diagnosis")
    if rec != lock.bind(row):
        raise RuntimeError("control source changed")
    independent()
    return ["correct edit", "unrequested track", "moved anchor", "altered pad", "stale pour",
            "open circuit", "modified project"]


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("manifest", type=Path)
    ap.add_argument("--row", type=int, default=0)
    args = ap.parse_args()
    print(challenge(lock.read(args.manifest)[args.row]))
