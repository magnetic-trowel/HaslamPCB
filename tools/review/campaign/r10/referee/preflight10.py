# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Check immutable contracts against an unplaced board without scoring it."""
from __future__ import annotations

import argparse
from pathlib import Path
import json

from run10 import independent
import lock10 as lock


def preflight(folder, start=None):
    independent()
    import cold8
    import inputs10
    import native10

    files = lock.fixture(folder)
    source = native10.load(files["source"+lock.PCB])
    if start is None:
        start = Path(folder)/("start"+lock.PCB)
    submitted = native10.load(start)
    anchors = lock.read(files["fixed.json"])
    cfg = inputs10.inputs(folder, submitted)
    issues = list(cold8.identity(native10._normalize(source), native10._normalize(submitted),
                                 anchors))
    geometry = native10._geometry(source, submitted, anchors)
    for key in ("changed_anchors", "missing_bodies"):
        if geometry[key]:
            issues.append(key)
    if native10._rules(source) != native10._rules(submitted):
        issues.append("effective design rules")
    for ext in lock.SIDES:
        ref = files.get("source"+ext)
        path = Path(start).with_suffix(ext)
        compare = cold8.process if ext == ".kicad_pro" else lock.sha
        if path.is_file() != bool(ref) or ref and compare(path) != compare(ref):
            issues.append("changed "+ext)
    for name, reason in cfg["closure"].items():
        if not reason["complete"]:
            issues.append("incomplete closure "+name)
    roles = lock.read(files["roles.json"])
    for label in ("editable_nets", "preserve_nets"):
        if set(roles.get(label, [])) - submitted.nets.keys():
            issues.append("unknown "+label)
    protected = set(roles.get("preserve_nets", []))
    if set(roles.get("editable_nets", [])) & protected:
        issues.append("overlapping permissions")
    return dict(case=lock.digest(lock.hashes(files)), start=lock.hashes(lock.board_files(start)),
                issues=issues, anchors=len(anchors), protected_loads=len(set(cfg["loads"]) & protected),
                nets=len(submitted.nets), layers=len(
                    submitted.stackup.copper), loads=len(cfg["loads"]), sense=len(cfg["sense"]),
                drives=len(cfg["drives"]), corners=len(cfg["points"]), loops=len(cfg["loops"]),
                receivers=sum("receiver" in spec for spec in cfg["loops"].values()),
                victims=len(cfg["observations"].get("victims", [])),
                thermal_parts=len(cfg["thermal"].get("part_W", {})))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("folder", type=Path)
    ap.add_argument("--start", type=Path)
    args = ap.parse_args()
    report = preflight(args.folder, args.start)
    print(json.dumps(report, sort_keys=True, allow_nan=False))
    raise SystemExit(int(bool(report["issues"])))
