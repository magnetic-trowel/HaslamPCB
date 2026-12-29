# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""From an intent to a few finished boards that differ clearly, and from one finished design to its best variant."""
from __future__ import annotations

import os
import re
import shutil
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from . import arrange, copper, intent
from .design import Design, DesignError, open_board

CANDIDATES, SEEDS, STEPS = 8, 32, 400_000
RETRIES, TRIES, RETRY_STEPS, RETRY_NEAR_MM = 3, 4, 40_000, 5.0
CHIPS, CLOSER, CONFIRMED = 6, 0.7, 0.97   # finish: chips tried, spacing there; a gain below 3 % is no evidence
THREADS = int(os.environ.get("HASLAM_LAYOUT_THREADS", min(32, os.cpu_count() or 4)))


def faults_of(row):
    """Connections missing and errors; a board that failed altogether counts as very bad."""
    return row["open"] + row["errors"] if isinstance(row.get("errors"), int) else 99


def drawing(row):
    """What the signals do to the back ground, in the router's price: mm on the back and vias."""
    return row.get("back_mm", 999) + arrange.VIA_MM * row.get("sig_vias", 999)


def merit(row):
    return faults_of(row), row.get("harm", 1e9)


def pick(rows):
    """The least harm; among those within the noise of it the tidiest drawing."""
    best = min(rows, key=merit)
    return min((r for r in rows if faults_of(r) == faults_of(best) and r.get("harm", 1e9) <= best.get("harm", 1e9) / CONFIRMED), key=lambda r: (drawing(r), merit(r)))


def nondominated(rows):
    """Those that no other beats in completeness, drawing, longest back track, precious nets, harm and copper loss at once."""
    def first(r):
        length, _, back, vias = re.match(r"(\d+)/(\d+) (\d+) (\d+)", r.get("first", "9999/0 0 0")).groups()
        return int(length) + int(back) + arrange.VIA_MM * int(vias)
    keys = [(faults_of(r), drawing(r), r.get("back_max", 999), first(r), r.get("harm", 1e9), r.get("loss_mW", 0 if all("loss_mW" not in o for o in rows) else 1e9))
            for r in rows]
    return [r for r, k in zip(rows, keys) if not any(o != k and all(a <= b for a, b in zip(o, k)) for o in keys)]


def _power(first):
    return f"OPT = {{**OPT, 'power': {copper.INSIST if first else copper.OPTIONS['power']}}}\n"


def problem(board, work, name):
    b = open_board(board, work)
    return arrange.Problem(b, intent.read(name, b))


def _place(a):
    board, work, name, seed, steps, *near = a
    P = problem(board, work, name)
    f = P.run(seed, steps, *near)
    f["poses"], f["stuck"], _ = arrange.legal(P, f["poses"])
    f["cost"] += 1000 * len(f["stuck"])
    return f


def text(P, poses, name):
    """A placement as a design file."""
    table = "".join(f" {r!r}: {(round(float(q[0]), 3), round(float(q[1]), 3), *q[2:])},\n" for r, q in poses.items())
    return (f"INTENT = {str(Path(name).resolve())!r}\nPLACE = {{\n{table}}}\nFACTS = {P.intent.facts!r}\nSERVES = {dict(P.intent.caps)!r}\n"
            f"CARRIES = {P.intent.carries!r}\n# --- COPPER\nFIRST = {P.precious!r}\nQUIET = {P.intent.quiet!r}\n")


def _around(P, poses, faults):
    """(parts to move, parts that need more room) for the faults of a plan: those near the pins that could not be reached."""
    for r, q in poses.items():
        P.board.parts[r].pose = tuple(q)
    near, crowded = set(), set()
    for fault in faults:
        crowded |= {n.split(".")[0] for n in re.findall(r"\b([A-Za-z]+\d+)\.\w+", fault)}
        at = re.search(r"\((-?[\d.]+), ?(-?[\d.]+)\)", fault)
        if at:
            spot = arrange.Point(float(at[1]), float(at[2]))
            near |= {r for r in poses if P.board.parts[r].body().distance(spot) < RETRY_NEAR_MM}
    return sorted((near | crowded) & set(poses)), sorted(crowded)


def explore(args, build, row_of):
    """build(path, args) -> row; row_of(path, args): the same without simulation. Returns the rows, best first."""
    work = Path(args.work)
    P, write = problem(args.board, work, args.intent), lambda n, q: (work / f"{n}.py").write_text(text(P, q, args.intent))
    print(f"{len(P.movable)} parts to place; precious: {' '.join(P.precious)}")
    with ProcessPoolExecutor(THREADS) as pool:
        found = list(pool.map(_place, [(args.board, work, args.intent, s, STEPS) for s in range(SEEDS)]))
        best = arrange.distinct(found, P.board, CANDIDATES)
        names = [f"c{k}" for k in range(1, len(best) + 1)]
        poses = {n: f["poses"] for n, f in zip(names, best)}
        for n in names:
            write(n, poses[n])
        rows = dict(zip(names, pool.map(row_of, [work / f"{n}.py" for n in names], [args] * len(names))))
        for turn in range(RETRIES):
            jobs = []
            for n in names:
                if faults_of(rows[n]) and rows[n].get("faults"):
                    near, crowded = _around(P, poses[n], rows[n]["faults"])
                    if near:
                        jobs += [(n, f"{n}-try{turn * TRIES + k}", (args.board, work, args.intent, turn * TRIES + k, RETRY_STEPS, poses[n], near, crowded)) for k in range(TRIES)]
            if not jobs:
                break
            tried = list(pool.map(_place, [j for *_, j in jobs]))
            for (_, t, _), f in zip(jobs, tried):
                write(t, f["poses"])
            for (n, t, _), f, row in zip(jobs, tried, list(pool.map(row_of, [work / f"{t}.py" for _, t, _ in jobs], [args] * len(jobs)))):
                if (faults_of(row), drawing(row)) < (faults_of(rows[n]), drawing(rows[n]) if faults_of(rows[n]) else 0):
                    rows[n], poses[n] = row, f["poses"]
                (work / f"{t}.py").unlink()
                shutil.rmtree(work / t, ignore_errors=True)
        for n in names:
            write(n, poses[n])
    with ProcessPoolExecutor(max(1, THREADS // 4)) as pool:
        return list(pool.map(build, [work / f"{n}.py" for n in names], [args] * len(names)))


def variants(design, args, build):
    """The finished design as it is, rebuilt in full, with the power copper made the other way (first or last), and with closer ground vias at one chip after another;
    then what the simulation confirmed together, on the routes as they are and on the new ones. Returns the rows."""
    work, name = Path(args.work), Path(design).stem
    if not (work / name / "board.plan.json").exists():
        raise DesignError(f"finish {name}: build it first")
    board = open_board(args.board, work)
    d = Design(design, board)
    chips = sorted(copper.chips_with_bypass(board), key=lambda r: -len(board.parts[r].pads))[:CHIPS]
    base, close = os.path.relpath(Path(design).resolve(), work.resolve()), {r: d.DENSE.get(r, copper.OPTIONS["dense"]) * CLOSER for r in chips}

    first = {**copper.OPTIONS, **d.OPT}["power"] == copper.INSIST

    def run(pool, wanted):
        """wanted: {suffix: (keep the routes, power copper as it is, chips with closer vias)}"""
        jobs = []
        for suffix, (keep, same, dense) in wanted.items():
            path = work / f"{name}-{suffix}.py"
            path.write_text(f"# base: {base}\n# --- COPPER\n{_power(first == same)}DENSE = {({r: close[r] for r in dense})!r}\n")
            jobs.append((path, type(args)(**{**vars(args), "keep": name if keep else None})))
        return dict(zip(wanted, pool.map(build, *zip(*jobs))))
    with ProcessPoolExecutor(max(1, THREADS // 4)) as pool:
        rows = run(pool, {"kept": (1, True, ()), "new": (0, True, ()), "power": (0, False, ()), **{f"vias-{r}": (1, True, (r,)) for r in chips}})
        now = merit(rows["kept"])
        helps = lambda s: merit(rows[s]) < (now[0], now[1] * CONFIRMED)
        dense = [r for r in chips if helps(f"vias-{r}")]
        if dense:
            rows |= run(pool, {**({"vias-all": (1, True, dense)} if len(dense) > 1 else {}), "new-vias": (0, True, dense), "power-vias": (0, False, dense)})
    return list(rows.values())
