# SPDX-License-Identifier: GPL-3.0-or-later
"""Describe a layout after sealing. No proposal, rerouting or search."""
from __future__ import annotations

import argparse
from collections import defaultdict
from pathlib import Path

import cold8
import score9
import verify


def describe(folder):
    path = folder / "native" / "board.kicad_pcb"
    a = cold8.read(folder / "evidence.json")
    if verify.sha(path) != a["native"]["refilled_sha256"]:
        raise ValueError("unsealed geometry")
    b = cold8.load(path)
    shapes = cold8.fills_of(path)
    dc = score9.dc(a)
    nets = {}
    for n, r in dc["nets"].items():
        by_width = defaultdict(float)
        for t in b.tracks:
            if t.net == n:
                key = f"{t.layer}/{t.width:g}/" + ("locked" if t.locked else "free")
                by_width[key] += cold8.sh.LineString(cold8.track_coords(t)).length
        fill = {l:cold8.sh.union_all(geoms).area for l, geoms in shapes.get(n, {}).items()}
        nets[n] = dict(loss_mW=r["triangle_W"]["median"]*1000,
                        via_mW=r["via_W"]["median"]*1000,
                        check_mW=r["fv_W"]["median"]*1000,
                        vias=sum(v.net==n for v in b.vias),
                        length_mm=dict(by_width), fill_mm2=fill)
    poses = {f.ref:cold8._pose(f) for f in b.footprints if f.pads}
    pads = {f.ref:sorted(cold8.digest(p.to_dict()) for p in f.pads)
            for f in b.footprints if f.pads}
    return dict(poses=poses, pad_digest=cold8.digest(pads),
                contract_digest=cold8.digest(cold8.contract(b)), nets=nets)


def compare(indexes, cache, board, seed):
    entries = {}
    for index in indexes:
        for row in cold8.read(index)["candidates"]:
            if row["board"]==board and row["seed"]==seed:
                entries[row["arm"]] = dict(code=row["code"], **describe(cache / row["code"]))
    return entries


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("board")
    cli.add_argument("seed", type=int)
    cli.add_argument("cache", type=Path)
    cli.add_argument("out", type=Path)
    cli.add_argument("indexes", type=Path, nargs="+")
    args = cli.parse_args()
    cold8._write(args.out, compare(args.indexes, args.cache, args.board, args.seed))
