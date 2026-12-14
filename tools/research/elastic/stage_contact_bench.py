# SPDX-License-Identifier: GPL-3.0-or-later
"""Reprice Stage 08 filled single-layer paired fixtures. Diagnostic only."""
import argparse
import json
from pathlib import Path
from time import monotonic

from shapely.ops import unary_union

from haslam.board.kicad_file import load
from haslam.route.critical_recheck import fills_of, pad_poly
from haslam.stage.film_sheet import FilmSheet


def evaluate(folder, pitches, resistivities, refine=False):
    start = monotonic()
    m = json.loads((folder / "metrics.json").read_text())
    if m.get("failure") or m.get("errors") != 0 or m.get("unconnected") != 0:
        raise ValueError("failed or unchecked refill")
    path = str(folder / "trial.kicad_pcb")
    board = load(path)
    if board.tracks or board.vias or len(m["terminals"]) != 2:
        raise ValueError("expected paired pour fixture")
    fills = fills_of(path)
    for net, currents in m["terminals"].items():
        pads = {}
        for fp in board.footprints:
            for p in fp.pads:
                if p.net != net:
                    continue
                key = f"{fp.ref}.{p.number}"
                if key in pads:
                    raise ValueError("ambiguous physical pad identity")
                pads[key] = pad_poly(fp, p, "F.Cu")
        if set(pads) != set(currents) or set(fills[net]) != {"F.Cu"}:
            raise ValueError("unsupported contacts or layers")
        loads = [dict(zip(currents, state)) for state in zip(*currents.values(), strict=True)]
        geom = unary_union([*fills[net]["F.Cu"], *pads.values()])
        for h in pitches:
            sheet = FilmSheet(geom, pads, pitch_mm=h, thickness_mm=.035, refine=refine)
            for rho in resistivities:
                for i, values in enumerate(sheet.solve(loads, rho=rho)):
                    yield dict(seed=m["seed"], method=m["method"], net=net, state=i,
                               pitch=h, refine=refine, rho=rho, loads=loads[i],
                               nodes=sheet.size, elapsed_s=monotonic()-start, **values)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("folders", nargs="+", type=Path)
    ap.add_argument("--pitches", nargs="+", type=float, default=[.137, .125])
    ap.add_argument("--rho", nargs="+", type=float, default=[1e-5, 1e-4, 1e-3])
    ap.add_argument("--refine", action="store_true")
    args = ap.parse_args()
    for folder in args.folders:
        rows = list(evaluate(folder, args.pitches, args.rho, args.refine))
        for row in rows:
            print(json.dumps(row, allow_nan=False), flush=True)
