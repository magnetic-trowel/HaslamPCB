# SPDX-License-Identifier: GPL-3.0-or-later
"""Search symmetric four-via layouts, then reconstruct the winning KiCad refill."""

import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from haslam.board.kicad_file import load
from haslam.route import critical_write as cw
from haslam.route import drc
from haslam.route.critical_physics import via_current
from haslam.route.critical_recheck import fills_of
from haslam.stage.assembly import check_board
from haslam.stage.contact_stack import Barrel, ContactStack
from haslam.stage.stack_refill import from_refill
from shapely.geometry import box
from stage_states_bench import board_text


def positions(x, y):
    if x == 5:
        return [(5, 0.8), (5, 1.6), (5, 2.4), (5, 3.2)]
    return [(x, y), (x, 4 - y), (10 - x, y), (10 - x, 4 - y)]


def measure(model):
    z = model.solve([[3, -3]], 5e-5)
    return np.r_[
        1000 * z.total_W,
        z.rms_contact_A_mm2[0],
        abs(z.barrel_A).max() / via_current(0.3),
    ]


def improves(base, trial):
    saving = base[:, 0] - trial[:, 0]
    return (
        saving.min() > np.ptp(saving)
        and np.all(trial[:, 1:] <= base[:, 1:])
        and trial[:, -1].max() <= 1
    )


def search(offset):
    board = box(0, 0, 10, 4)
    masks = {
        "p": ("a", box(0.25, 1 + offset, 1.25, 3 + offset)),
        "q": ("b", box(8.75, 1, 9.75, 3)),
    }

    def evaluate(x, y):
        vias = [
            Barrel(str(i), xy, 0.3, 0.02, 1.545, "a", "b")
            for i, xy in enumerate(positions(x, y))
        ]
        return np.array(
            [
                measure(
                    ContactStack(
                        {"a": (board, 0.035), "b": (board, 0.035)},
                        masks,
                        vias,
                        pitch_mm=h,
                    )
                )
                for h in [0.125, 0.0625]
            ]
        )

    base = evaluate(5, 0)
    best = base[:, 0].max()
    choice = (5, 0)
    for x in [4, 3, 2]:
        for y in [0.45, 0.65, 0.85, 1.05, 1.25, 1.45, 1.6]:
            rows = evaluate(x, y)
            if improves(base, rows) and rows[:, 0].max() < best:
                best = rows[:, 0].max()
                choice = x, y
    return choice


def refill(dest, off, x, y):
    dest.mkdir()
    src = dest / "base.kicad_pcb"
    path = dest / "trial.kicad_pcb"
    t = (
        board_text([(1.25, 2.5 + off), (9.75, 2.5)], [])
        .replace("(size 1 1)", "(size 1 2)")
        .replace("(end 12 10)", "(end 11 5)")
    )
    with cw.seeded_uuids(cw.uuid_seed("stack", 1, "a")):
        for i, layer in [(1, "F.Cu"), (2, "B.Cu")]:
            l = next(l for l in t.splitlines() if f'(pad "{i}"' in l)
            t = t.replace(
                l, l.replace("F.Cu", layer)[:-1] + ' (uuid "' + cw.new_uuid() + '"))'
            )
        src.write_text(t)
        xy = positions(x, y)
        cw.append_items(
            src,
            path,
            vias=[("rail", u + 0.5, v + 0.5, 0.6, 0.3, cw.new_uuid()) for u, v in xy],
            zones=[
                (
                    "rail",
                    l,
                    [[(0.5, 0.5), (10.5, 0.5), (10.5, 4.5), (0.5, 4.5)]],
                    "power",
                )
                for l in ["F.Cu", "B.Cu"]
            ],
        )
    info = drc.summary(drc.run(path, dest / "drc.json", cache=False))
    if info["errors"] or info["unconnected"]:
        raise ValueError("DRC")
    b = load(str(path))
    if check_board(b, {}):
        raise ValueError("via inside pad")
    f = fills_of(str(path))
    rows = []
    nodes = 0
    for h in [0.125, 0.0625]:
        model = from_refill(b, f, "rail", pitch_mm=h, plating_mm=0.02, inset_mm=0)
        if model.n <= nodes:
            raise ValueError("mesh did not refine")
        nodes = model.n
        rows.append(measure(model))
    return np.array(rows)


def run(job):
    root, offset = job
    if not abs(offset) < 1:
        raise ValueError("pad outside coupon")
    x, y = search(offset)
    base = refill(root / f"{offset}-base", offset, 5, 0)
    candidate = refill(root / f"{offset}-trial", offset, x, y)
    return {
        "offset": offset,
        "x": x,
        "y": y,
        "base": base.tolist(),
        "trial": candidate.tolist(),
        "electrical_screen": bool(improves(base, candidate)),
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    p.add_argument("--offsets", nargs="+", type=float, required=True)
    p.add_argument("--jobs", type=int, default=1)
    args = p.parse_args()
    args.root.mkdir()
    with ProcessPoolExecutor(args.jobs) as pool:
        for row in pool.map(run, [(args.root, o) for o in args.offsets]):
            print(json.dumps(row), flush=True)
