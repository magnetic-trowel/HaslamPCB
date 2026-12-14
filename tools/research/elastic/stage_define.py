# SPDX-License-Identifier: GPL-3.0-or-later
"""Materialize the local corpus load definitions. No geometry or source facts are modified."""
import argparse
import csv
import hashlib
import json
from haslam.stage.demand import define
from haslam.board.kicad_file import load
from pathlib import Path
from stage_synth import source_circuit


def fractions(names):
    """One reproducible, distinct experimental point per project, independent of input order."""
    order = sorted(set(names), key=lambda n: hashlib.sha256(n.encode()).digest())
    return {name: round(.3 + .65 * i / (len(order)-1), 8) if len(order)>1 else .625
            for i, name in enumerate(order)}


def run(root, out, fraction=None):
    paths = sorted(root.glob("*/board.kicad_pcb"))
    schedule = fractions(p.parent.name for p in paths)
    for case, src in enumerate(paths, 1):
        point = schedule[src.parent.name] if fraction is None else fraction
        board = source_circuit(src, load(str(src.parent/"stage.work/board.kicad_pcb")))
        sidecar = src.with_suffix(".haslam_intent.json")
        raw = json.loads(sidecar.read_text()) if sidecar.exists() else {}
        if "schema" in raw and "facts" not in raw:
            raw["facts"] = {}
        facts, ledger = define(board, raw.get("facts", raw), replace_evaluation=True, fraction=point)
        dest = out/src.parent.name
        if dest.resolve() == src.parent.resolve():
            raise ValueError("use a separate definition directory")
        dest.mkdir(exist_ok=True, parents=True)
        # Preserve original inputs read-only. Use the new intent beside them.
        for f in [*src.parent.glob("board.kicad_*"), src.parent/"stage.work", src.parent/"stage.json"]:
            if f.exists() and not (dest/f.name).exists():
                (dest/f.name).symlink_to(f.resolve())
        intent = dict(raw) if "facts" in raw else {}
        intent.setdefault("schema", "haslam.intent/1")
        intent["facts"] = facts
        (dest/"board.haslam_intent.json").write_text(json.dumps(intent,indent=2))
        (dest/"limits.json").write_text(json.dumps(ledger,indent=2))
        for k, row in enumerate(ledger.values()):
            yield dict(case=case, cell=k, assigned=point, **{key:row.get(key) for key in
                                             ("source","previous_A","rating_A","fraction","I_out_A")})


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("root", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--fraction", type=float)
    a = ap.parse_args()
    a.out.mkdir(exist_ok=True, parents=True)
    with (a.out/"loads.csv").open("w") as f:
        for i, row in enumerate(run(a.root, a.out, a.fraction)):
            if i == 0:
                writer = csv.DictWriter(f, list(row))
                writer.writeheader()
            writer.writerow(row)
            f.flush()
