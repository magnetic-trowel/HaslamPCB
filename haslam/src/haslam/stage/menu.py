# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The stage-module menu of a board, built inside a staged run (`--set stage_modules=auto`).

    root, rep = menu.build("in/board.kicad_pcb", "work/stage_menu", seed=0, trials=16, timeout_s=450)

haslam.joint.stages holds stage modules from a folder (stage_modules=DIR); that folder was made offline by the M3
stage search and its menus (tools/research/power/search.py, then m3_modules.py). With stage_modules=auto the run makes
it itself, the same two steps as the r3 searches the combined arm was measured on (free context, fit checked on the
run's own input, escape lanes, thermal facts, the board's intent as its facts), each as a subprocess of this
checkout's tools, in the run's work directory. haslam.joint.cli charges the seconds to the run's budget (as
haslam.elastic charges its stage synthesis), so a stage run spends no more than the run it is compared with.

Cached by the board's files, the arguments and this checkout's search code (HASLAM_STAGE_CACHE, when set: a run's
seeds share one menu; the search is seeded by `seed`, so the cache key holds it too). A step that fails or runs out of
time leaves the modules there are; no module at all is a stage run with nothing to hold (the default flow's result,
haslam.joint.cli). The search needs optuna (the `stage` extra of the haslam package).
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
GRACE_S = 120.0         # s a stopped search gets to write its Pareto set
FILES = (".kicad_pcb", ".kicad_pro", ".kicad_dru", ".kicad_prl", ".haslam_intent.json")


def _siblings(board):
    b = Path(board).resolve()
    stem = b.name[: -len(".kicad_pcb")]
    return [(ext, b.with_name(stem + ext)) for ext in FILES if b.with_name(stem + ext).exists()]


def _key(board, args):
    h = hashlib.sha256()
    for ext, f in _siblings(board):
        h.update(ext.encode())
        h.update(f.read_bytes())
    for f in ("search.py", "m3_modules.py"):
        h.update(hashlib.sha256((TOOLS / f).read_bytes()).digest())
    h.update(json.dumps(args, sort_keys=True).encode())
    return h.hexdigest()[:20]


def build(board, workdir, seed=0, trials=16, timeout_s=None, log=print):
    """(folder of the board's *.module.json, report) for haslam.joint.stages' stage_modules. report: seconds (the wall
    time of the steps this call ran; 0 for a cached menu), cached, modules, steps [{step, exit, seconds}]."""
    args = dict(seed=int(seed), trials=int(trials))
    cache = os.environ.get("HASLAM_STAGE_CACHE")
    wd = Path(workdir)
    root = (Path(cache) / f"menu.{_key(board, args)}") if cache else wd
    mods = root / "modules" / "board"
    rep = dict(root=str(root), seconds=0.0, cached=False, steps=[], trials=int(trials), seed=int(seed))
    if (root / "menu.done").exists():
        rep.update(cached=True, modules=sorted(p.name for p in mods.glob("*.module.json")))
        log(f"stage menu: cached, {len(rep['modules'])} modules ({root})")
        return mods, rep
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
              "--trials", str(trials), "--batch", "2", "--oversample", "3", "--seed", str(seed),
              "--physical-ranges", "--thermal-facts", "--escapes", "--target", str(target)]
    lib = os.environ.get("HASLAM_STAGE_LIBRARY")
    search += ["--library", "3", "--library-pool", "16"] if lib and Path(lib).is_dir() else ["--library", "0"]
    export = [sys.executable, str(TOOLS / "m3_modules.py"), str(root / "S"), str(root / "modules"), "--boards", "board"]
    intent = corpus / "board.haslam_intent.json"
    if intent.exists():
        facts = root / "facts"
        facts.mkdir(exist_ok=True)
        shutil.copy2(intent, facts / "board.facts.json")
        search += ["--facts", str(intent)]
        export += ["--facts", str(facts)]
    t0 = time.monotonic()
    if timeout_s is not None:
        # the search stops starting trial rounds at 0.7 of the time (a round and the export fit in the rest), so a
        # slow board still has the trials judged by then as its menu instead of none
        search += ["--deadline", f"{time.time() + 0.7 * float(timeout_s):.0f}"]
    with open(root / "menu.log", "w") as lf:
        for name, cmd in (("search", search), ("modules", export)):
            left = None if timeout_s is None or name == "modules" else max(1.0, float(timeout_s) - (time.monotonic() - t0))
            t = time.monotonic()
            lf.write("$ " + " ".join(cmd) + "\n")
            lf.flush()
            pr = subprocess.Popen(cmd, cwd=str(Path(__file__).resolve().parents[3]), env=env, stdout=lf,
                                  stderr=subprocess.STDOUT)
            try:
                code = pr.wait(timeout=left)
            except subprocess.TimeoutExpired:
                # the search writes the trials judged so far as its Pareto set on SIGTERM (search.py); the grace is
                # the time that takes, charged like the rest
                pr.terminate()
                try:
                    pr.wait(timeout=GRACE_S)
                    code = "stopped at the time limit"
                except subprocess.TimeoutExpired:
                    pr.kill()
                    pr.wait()
                    code = "killed at the time limit"
            rep["steps"].append(dict(step=name, exit=code, seconds=round(time.monotonic() - t, 1)))
            log(f"stage menu: {name} exit {code} ({time.monotonic() - t:.0f}s)")
    rep["seconds"] = round(time.monotonic() - t0, 1)
    rep["modules"] = sorted(p.name for p in mods.glob("*.module.json"))
    mods.mkdir(parents=True, exist_ok=True)
    if all(s["exit"] == 0 for s in rep["steps"]):
        (root / "menu.done").write_text(json.dumps(rep) + "\n")
    log(f"stage menu: {len(rep['modules'])} modules in {rep['seconds']:.0f}s ({root})")
    return mods, rep
