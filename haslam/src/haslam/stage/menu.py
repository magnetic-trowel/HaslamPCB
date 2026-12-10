# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The stage-module menu of a board, built inside a staged run (`stage_modules=auto`, haslam.joint.cli's default).

    root, rep = menu.build("in/board.kicad_pcb", "work/stage_menu", trials=16, budget_s=menu.need_s(board))

haslam.joint.stages holds stage modules from a folder (stage_modules=DIR); that folder was made offline by the M3
stage search and its menus (tools/research/power/search.py, then m3_modules.py). With stage_modules=auto the run makes
it itself, the same two steps as the r3 searches the combined arm was measured on (free context, fit checked on the
run's own input, escape lanes, thermal facts, the board's intent as its facts), each as a subprocess of this
checkout's tools, in the run's work directory.

Its own budget: the menu is a stage with a need of its own (MENU_NEED, haslam.budget.stage_need where that exists),
fitted on searches that ran to their end; the run's other stages keep their whole budget (haslam.joint.cli), so the
run's total grows by the menu's time. The search stops starting trial rounds at the need (search.py --deadline); it is
never killed. It writes each cell's Pareto file after every round, so whatever stops it leaves a menu of what it
judged.

One menu per board, input and code: cached under HASLAM_STAGE_CACHE (when set) by the bytes of the board's files, the
search's arguments and this checkout's code (every .py of haslam and of the search's tools), not by the run's seed:
the search's own seed is stage_menu_seed (default 0), and the synthesis is reproducible (seeded uuids, ddfe9b74), so
every seed and arm of a board on the same code holds the same menu. Runs that need the same menu at once wait for the
first to build it (a file lock); a cache the process cannot write (a sandbox that binds only the run's work directory)
is read when it holds the menu, else the menu is built in the work directory. The search needs optuna (the `stage` extra of the haslam package).
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[4] / "tools" / "research" / "power"
SRC = Path(__file__).resolve().parents[1]           # haslam/src/haslam
FILES = (".kicad_pcb", ".kicad_pro", ".kicad_dru", ".kicad_prl", ".haslam_intent.json")
# the menu search's need (s): coef x size[feature]^exponent x q, haslam.budget.NEEDS' row form. Fitted with
# tools/research/budget/need_fit.py's model (log need = log a + b log size, least squares) on 50 menu builds that ran
# to their end (`python -m haslam.stage.menu --no-budget`, 16 trials per cell, 2 CPUs; the corpus boards of the
# stage-vs-elastic and pst-m3 experiments with a commutation cell, 2026-12-09): 159-4634 s. Of the size features the
# commutation cells explain the most (R2 0.19; pads 0.01, footprints 0.05): what a trial costs depends on the cell,
# not on the rest of the board. q is the largest residual, so every measured search would have finished within its
# need (1 cell: 2944 s, 2: 8396 s, 4: 23946 s); a search stops on its own at its trial count well before on most boards.
# Stopping a search when its best watts stop improving was rejected: in the stored 48-trial searches (pst-m3 r3) every
# cell's Pareto set kept members from the last rounds while the lowest watts had stopped improving long before
# (members up to trial 44-47 with the best watts at trial 0-16): the menu's other axes (area, emission, limits, port
# classes) are what late rounds add.
MENU_NEED = (355.8, "cells", 1.512, 8.274)


def need_s(board, size=None):
    """The menu search's budget for `board` (s), or None (no fitted need: the search runs to its end)."""
    if MENU_NEED is None:
        return None
    from haslam import budget as B
    if size is None:
        size = board_size(board)
    if hasattr(B, "stage_need"):
        if "stage_menu" not in B.NEEDS:
            B.register_need("stage_menu", *MENU_NEED)
        return float(B.stage_need("stage_menu", size))
    coef, feat, exp_, q = MENU_NEED
    return coef * max(1.0, float(size.get(feat) or 0.0)) ** exp_ * q


def board_size(board):
    """pads, footprints and the commutation cells of the board's circuit brief (what the search searches)."""
    import re
    text = Path(board).read_text(errors="replace")
    size = dict(pads=len(re.findall(r"\(pad\s", text)), footprints=len(re.findall(r"\(footprint\s", text)))
    try:
        from haslam.board.kicad_file import load
        from haslam.circuit.brief import build as brief
        size["cells"] = sum(1 for s_ in brief(load(board), facts=False).get("structures") or []
                            if s_.get("kind") == "commutation_cell")
    except Exception:  # noqa: BLE001 - a board the brief cannot read: the search finds no cell either
        size["cells"] = 0
    return size


def _siblings(board):
    b = Path(board).resolve()
    stem = b.name[: -len(".kicad_pcb")]
    return [(ext, b.with_name(stem + ext)) for ext in FILES if b.with_name(stem + ext).exists()]


def code_digest():
    """Every .py of the haslam package and of the search's tools (this file aside: its arguments are in the key)."""
    h = hashlib.sha256()
    me = Path(__file__).resolve()
    for root in (SRC, TOOLS):
        for f in sorted(root.rglob("*.py")):
            if f.resolve() != me and "__pycache__" not in f.parts:
                h.update(str(f.relative_to(root)).encode())
                h.update(hashlib.sha256(f.read_bytes()).digest())
    return h.hexdigest()


def _key(board, args):
    h = hashlib.sha256()
    for ext, f in _siblings(board):
        h.update(ext.encode())
        h.update(f.read_bytes())
    h.update(code_digest().encode())
    h.update(json.dumps(args, sort_keys=True).encode())
    return h.hexdigest()[:20]


def _workers(batch, oversample):
    """Worker processes for the search: the job's declared CPUs (HASLAMQ_CPUS), at least the batch, at most a round's
    trials; they change only how many trials are staged at once, not which."""
    try:
        cpus = int(os.environ.get("HASLAMQ_CPUS") or 0)
    except ValueError:
        cpus = 0
    return min(batch * oversample, max(batch, cpus))


def build(board, workdir, seed=0, trials=16, budget_s=None, log=print):
    """(folder of the board's *.module.json, report) for haslam.joint.stages' stage_modules. seed: the search's own
    seed (not the run's). report: seconds (the wall time of the steps this call ran; 0 for a cached menu), built_s (the
    seconds the menu took when it was built), cached, modules, budget_s, steps [{step, exit, seconds}], stopped (the
    search reached its budget before its trials)."""
    import fcntl
    batch, oversample = 2, 3
    lib = os.environ.get("HASLAM_STAGE_LIBRARY")
    lib = bool(lib and Path(lib).is_dir())
    args = dict(seed=int(seed), trials=int(trials), batch=batch, oversample=oversample, library=lib)
    cache = os.environ.get("HASLAM_STAGE_CACHE")
    wd = Path(workdir)
    root = (Path(cache) / f"menu.{_key(board, args)}") if cache else wd
    rep = dict(root=str(root), seconds=0.0, cached=False, steps=[], trials=int(trials), seed=int(seed),
               budget_s=None if budget_s is None else round(float(budget_s), 1))
    try:
        root.parent.mkdir(parents=True, exist_ok=True)
        lock = open(str(root) + ".lock", "a")
    except OSError as e:
        # a cache this process cannot write (a sandbox that binds only the run's work directory): a menu already
        # there is read, else the menu is built in the work directory
        if cache and (root / "menu.done").exists():
            return _cached(root, rep, 0.0, log)
        rep["cache_error"] = f"{type(e).__name__}: {e}"
        root = wd
        rep["root"] = str(root)
        root.parent.mkdir(parents=True, exist_ok=True)
        lock = open(str(root) + ".lock", "a")
    t_wait = time.monotonic()
    with lock:
        fcntl.flock(lock, fcntl.LOCK_EX)        # another run building this menu: wait for it, then read its menu
        if (root / "menu.done").exists():
            return _cached(root, rep, time.monotonic() - t_wait, log)
        return _build(board, root, root / "modules" / "board", rep, args, budget_s, lib, log)


def _cached(root, rep, waited, log):
    mods = root / "modules" / "board"
    done = json.loads((root / "menu.done").read_text())
    rep.update(cached=True, built_s=done.get("seconds"), stopped=done.get("stopped"), waited_s=round(waited, 1),
               modules=sorted(p.name for p in mods.glob("*.module.json")))
    log(f"stage menu: cached, {len(rep['modules'])} modules ({root})")
    return mods, rep


def _build(board, root, mods, rep, args, budget_s, lib, log):
    seed, trials, batch, oversample = args["seed"], args["trials"], args["batch"], args["oversample"]
    shutil.rmtree(root, ignore_errors=True)
    corpus = root / "corpus" / "boards" / "board"
    corpus.mkdir(parents=True, exist_ok=True)
    for ext, f in _siblings(board):
        shutil.copy2(f, corpus / ("board" + ext))
    target = corpus / "board.kicad_pcb"
    env = dict(os.environ, HASLAM_CORPUS=str(root / "corpus"),
               PYTHONPATH=os.pathsep.join([str(Path(__file__).resolve().parents[2])] +
                                          [p for p in os.environ.get("PYTHONPATH", "").split(os.pathsep) if p]))
    env.setdefault("NUMBA_CACHE_DIR", str(root / "numba"))
    search = [sys.executable, str(TOOLS / "search.py"), str(root / "S"), "board", "--context", "free",
              "--trials", str(trials), "--batch", str(batch), "--oversample", str(oversample), "--seed", str(seed),
              "--workers", str(_workers(batch, oversample)),
              "--physical-ranges", "--thermal-facts", "--escapes", "--target", str(target)]
    search += ["--library", "3", "--library-pool", "16"] if lib else ["--library", "0"]
    export = [sys.executable, str(TOOLS / "m3_modules.py"), str(root / "S"), str(root / "modules"), "--boards", "board"]
    intent = corpus / "board.haslam_intent.json"
    if intent.exists():
        facts = root / "facts"
        facts.mkdir(exist_ok=True)
        shutil.copy2(intent, facts / "board.facts.json")
        search += ["--facts", str(intent)]
        export += ["--facts", str(facts)]
    t0 = time.monotonic()
    if budget_s is not None:
        # the search stops starting trial rounds at its budget; the round in flight and the export finish
        search += ["--deadline", f"{time.time() + float(budget_s):.0f}"]
    with open(root / "menu.log", "w") as lf:
        for name, cmd in (("search", search), ("modules", export)):
            t = time.monotonic()
            lf.write("$ " + " ".join(cmd) + "\n")
            lf.flush()
            code = subprocess.call(cmd, cwd=str(Path(__file__).resolve().parents[3]), env=env, stdout=lf,
                                   stderr=subprocess.STDOUT)
            rep["steps"].append(dict(step=name, exit=code, seconds=round(time.monotonic() - t, 1)))
            log(f"stage menu: {name} exit {code} ({time.monotonic() - t:.0f}s)")
    rep["seconds"] = rep["built_s"] = round(time.monotonic() - t0, 1)
    rep["stopped"] = "search stopped at its budget" in (root / "menu.log").read_text(errors="replace")
    rep["modules"] = sorted(p.name for p in mods.glob("*.module.json"))
    mods.mkdir(parents=True, exist_ok=True)
    if all(s_["exit"] == 0 for s_ in rep["steps"]):
        (root / "menu.done").write_text(json.dumps(rep) + "\n")
    log(f"stage menu: {len(rep['modules'])} modules in {rep['seconds']:.0f}s ({root})")
    return mods, rep


def main(argv=None):
    """python -m haslam.stage.menu BOARD WORKDIR [--trials N] [--seed S] [--no-budget]: build the board's menu as a run
    would (HASLAM_STAGE_CACHE as there) and print its report with the board's size (the need fit's data)."""
    import argparse
    ap = argparse.ArgumentParser(prog="python -m haslam.stage.menu", description=main.__doc__)
    ap.add_argument("board")
    ap.add_argument("workdir")
    ap.add_argument("--trials", type=int, default=16)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--no-budget", action="store_true", help="no budget: the search runs to its end (need fitting)")
    a = ap.parse_args(argv)
    size = board_size(a.board)
    _, rep = build(a.board, a.workdir, seed=a.seed, trials=a.trials,
                   budget_s=None if a.no_budget else need_s(a.board, size), log=lambda m: print(m, file=sys.stderr))
    rep["size"] = size
    print(json.dumps(rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
