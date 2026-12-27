# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Replay a bound host with unreduced magnetics and a mesh sequence."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter

import numpy as np
from haslam.board.kicad_file import load
from haslam.route.critical_recheck import fills_of
from haslam.stage import battery_host
from power18g import scenario, plan, PARTS, metrics
from escape18g import ports


def digest(value):
    return sha256(json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()


def board_hashes(parent,child):
    return dict(parent=sha256(parent.read_bytes()).hexdigest(),child=sha256(child.read_bytes()).hexdigest())


def paired(parent,child,deck):
    boards=board_hashes(parent,child)
    a,b=(list(replay(path,deck)) for path in (parent,child))
    if boards!=board_hashes(parent,child):
        raise ValueError("board changed during extraction")
    result=dict(parent=a,child=b,observed=comparison(a,b),boards_sha256=boards,deck_sha256=digest(deck))
    return dict(result,sha256=digest(result))


def replay(path, deck):
    board=load(str(path))
    design=deck["design"]
    operating=plan(scenario(deck["request"]),design)
    drives=battery_host.terminal_drives(board,deck["host"],ports(PARTS[design["part"]]),design)
    fills=fills_of(path)
    previous=None
    for span,full in ((1.,False),(1.,True),(.72,False),(.52,False),(.36,False)):
        start=perf_counter()
        field=battery_host.network(board,fills,drives,span,reduced=not full)
        values=metrics(operating,field["R"],field["L"],None,None)
        row={k:field[k] for k in ("span_mm","faces","residual","kcl")}
        row.update(full=full,seconds=perf_counter()-start,
                   metrics={k:values[k] for k in ("hours","copper_W","battery_W","loop_H")})
        if previous:
            row["relative_change"]={k:v/previous["metrics"][k]-1 for k,v in row["metrics"].items()}
        for key in ("R","L"):
            row[key]=field[key].tolist()
            if full:
                np.testing.assert_allclose(row[key],previous[key],rtol=1e-8,atol=1e-18)
        yield row
        if not full:
            previous=row


def comparison(parent,child):
    """Compare paired steps and disjoint observed ranges, without extrapolation."""
    if (not parent or len(parent)!=len(child) or
            any((a["span_mm"],a["full"])!=(b["span_mm"],b["full"])
                for a,b in zip(parent,child))):
        raise ValueError("mismatched refinement sequence")
    axes={}
    for key in parent[0]["metrics"]:
        def series(rows):
            return np.array([row["metrics"][key] for row in rows if not row["full"]])
        a,b=series(parent),series(child)
        if len(a)<2 or not np.isfinite([a,b]).all():
            raise ValueError("missing refinement data")
        delta=b-a
        axes[key]=dict(paired_change=delta.tolist(),
                       consistent_sign=bool(np.all(np.sign(delta)==np.sign(delta[0]))),
                       disjoint_samples=bool(max(a)<min(b) or max(b)<min(a)))
    return axes


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("board",type=Path)
    parser.add_argument("--deck",type=Path)
    parser.add_argument("--compare",type=Path,help="second board with the same binding and profile")
    args=parser.parse_args()
    path=args.deck or args.board.with_suffix(".synth-power.json")
    deck=json.loads(path.read_text())
    if args.compare:
        print(json.dumps(paired(args.board,args.compare,deck),allow_nan=False))
    else:
        for result in replay(args.board,deck):
            print(json.dumps(result,allow_nan=False),flush=True)
