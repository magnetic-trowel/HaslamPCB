# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Max effort: lay out ONE board as well as haslam can, compute no object (tools/maxeffort/README.md).

    python3 tools/maxeffort/run.py BOARD.kicad_pcb OUT_DIR [--k 8] [--facts-done] [--prio 5] [--dry-run]
    python3 tools/maxeffort/run.py rank OUT_DIR          # (again) judge what has finished and write the ranking

1. The physics brief of BOARD (haslam.circuit.brief, with BOARD's `<stem>.haslam_intent.json`): if it still assumes
   values the board and its facts do not state, they are printed and nothing runs, unless --facts-done.
2. A portfolio of K seeds x 4 flows is submitted through haslamq, one job per candidate (FLOWS below), each a whole
   place-and-route at a large budget. The elastic flows and the judge run from this checkout (main); the staged flows
   need code not merged yet and run from a checkout pinned by commit (PINS),
   extracted into the cache once ($HASLAM_MAXEFFORT_CACHE, default /var/tmp/$USER/maxeffort).
3. Every candidate is judged by one judge at the end of its job: KiCad DRC of the board as the harness judges it
   (tools/haslamres/restart.py judge: haslam.rank.board_rank with the placement check, new errors against the
   input's own), then haslam.excite.evaluate and the intent's status (haslam.intent.objective). The last job to
   finish ranks them all: legal, fewest unconnected, fewest new DRC errors, fewest hard violations, lowest mW_eq on the
   terms every candidate computed. The winner is copied to OUT_DIR/best.kicad_pcb; the table is OUT_DIR/ranking.md.

Stdlib only (it runs before the environment exists); the heavy work runs in the jobs.
"""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import math
import os
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
REMOTE = "https://github.com/magnetic-trowel/HaslamPCB.git"

# Code not on main yet, pinned by commit until it merges (README.md, "Pinned code").
PINS = {
    # PR #228's stage line (stage modules, soft output pour, routing-aware pick, fallback to the default board when
    # it is cleaner) with budget/alloc's 7cfaf7c..5f9ecbc picked in (need budgets with the old split as floor,
    # finishing stage, rate stop and round cap, loop.branches / loop.branch_end): the branch's tip
    "stage": ("power/m3-satellites", "ddfe9b7413f2c6062328b4735c0495ee95c39767"),
}
# The environment of every flow and of the judge (versions of the queue's integration venv, optuna for the stage
# search)
PACKAGES = ["numpy==2.5.4", "scipy==1.18.1", "shapely==2.2.0", "ortools==9.15.6755", "numba==0.68.1",
            "optuna==5.1.0"]
FREEROUTING_FORK = "haslam-freerouting-fork-37b1a8b"   # the control's router fork (methods 85993b60, 91ac5423)

# Budgets (README.md, "Settings"): every multiplier is the largest measured point that still paid
BUDGET_X = 4.0          # staged --time 4 T (budget-alloc-a2: 6.8 opens per extra CPU-h at 4 T, still > 0);
                        # elastic --budget-x 4 (elastic-curve-auto's largest point)
BRANCHES = 2            # loop.branches: the configuration measured (budget-alloc-n6 arm br2)
STAGE_TRIALS = 48       # stage search trials per cell: the M3 r3 searches whose menus the combined arm was smoked on
K_DEFAULT = 8           # seeds per flow: best-of-K gains measured to K 3-4 and not yet flat; 8 = twice that
WORK_CEILING = 4.0      # wall = this x counted budget at most (restart.py WORK_CEILING, haslam.budget)
JOB_CPUS = BRANCHES     # one CPU per concurrent line of the run
JOB_MEM = "8G"          # starting grant; the queue grows a timed job's memory as it needs


def control_time_s(board):
    """The control's --time: 900 s x sqrt(footprints / 40), at least 900 s, at most 14400 s (method 85993b60:
    timeout 3600 s scaled sqrt-fp40, capped 57600 s, divided by 4)."""
    fp = sum(1 for ln in Path(board).read_text(encoding="utf-8", errors="replace").splitlines()
             if ln.lstrip().startswith("(footprint "))
    return min(57600.0, 3600.0 * max(1.0, math.sqrt(fp / 40.0))) / 4.0


# one entry per flow: (name, needs stage cells, description)
FLOWS = [
    ("staged-modules", True, "staged flow, need budgets, branches, stage modules (soft output pour + routing-aware "
                             "pick, default board kept when cleaner)"),
    ("staged", False, "staged flow, need budgets, branches, no stage modules"),
    ("elastic-auto", True, "elastic engine, --stages auto"),
    ("elastic-none", False, "elastic engine, --stages none"),
]


def log(msg):
    print(msg, flush=True)


def run(cmd, **kw):
    return subprocess.run(cmd, check=True, **kw)


# ------------------------------------------------------------------------------------------------ environment
def cache_dir():
    return Path(os.environ.get("HASLAM_MAXEFFORT_CACHE") or f"/var/tmp/{os.environ.get('USER', 'haslam')}/maxeffort")


def checkout(key):
    """A clean tree of PINS[key] in the cache (git archive of the pinned commit; fetched when missing)."""
    branch, sha = PINS[key]
    dst = cache_dir() / "code" / sha[:12]
    if (dst / ".complete").exists():
        os.utime(dst)                    # the disk sweep keeps what was used lately
        return dst
    if subprocess.run(["git", "-C", str(REPO), "cat-file", "-e", sha + "^{commit}"], capture_output=True).returncode:
        run(["git", "-C", str(REPO), "fetch", "-q", REMOTE, branch])
    tmp = dst.with_name(dst.name + ".tmp")
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    arc = subprocess.Popen(["git", "-C", str(REPO), "archive", sha], stdout=subprocess.PIPE)
    run(["tar", "-x", "-C", str(tmp)], stdin=arc.stdout)
    if arc.wait():
        raise SystemExit(f"git archive {sha} failed")
    (tmp / ".complete").write_text(sha + "\n")
    shutil.rmtree(dst, ignore_errors=True)
    tmp.rename(dst)
    return dst


def python_env(given=None):
    """The interpreter of the flows and the judge: --python, else a venv in the cache with PACKAGES."""
    if given:
        return given
    v = cache_dir() / ("venv-" + hashlib.sha256(" ".join(PACKAGES).encode()).hexdigest()[:10])
    py = v / "bin" / "python"
    if not (v / ".complete").exists():
        shutil.rmtree(v, ignore_errors=True)
        if shutil.which("uv"):
            run(["uv", "venv", "-q", "--python", "3.12", str(v)])
            run(["uv", "pip", "install", "-q", "--python", str(py), *PACKAGES])
        else:
            run([sys.executable, "-m", "venv", str(v)])
            run([str(py), "-m", "pip", "install", "-q", *PACKAGES])
        (v / ".complete").write_text("ok\n")
    return str(py)


def haslam_env(code, extra=None):
    env = dict(os.environ, PYTHONPATH=str(Path(code) / "haslam" / "src"), HASLAM_BUDGET="work", PYTHONHASHSEED="0",
               HASLAM_WORKERS="1", OMP_NUM_THREADS="1")
    fr = os.environ.get("HASLAM_FREEROUTING") or str(Path(os.environ.get("HASLAM_HOME", Path.home() / ".cache" /
                                                                          "haslambench")) / FREEROUTING_FORK / "bin" / "freerouting")
    env.update(HASLAM_FREEROUTING=fr, HASLAM_BRIDGE_FREEROUTING=fr)
    # KiCad runs in Apptainer: it must see the run's files and the cache
    binds = [b for b in os.environ.get("APPTAINER_BIND", "").split(",") if b]
    env["APPTAINER_BIND"] = ",".join(dict.fromkeys(binds + [str(p) for p in (extra or [])]))
    return env


# ------------------------------------------------------------------------------------------------ submit
def copy_board(src, dst_dir, stem="board"):
    """BOARD and its project files (.kicad_pro/.kicad_dru/.kicad_prl, the intent) as dst_dir/<stem>.*."""
    src = Path(src).resolve()
    dst_dir.mkdir(parents=True, exist_ok=True)
    for ext in (".kicad_pcb", ".kicad_pro", ".kicad_dru", ".kicad_prl", ".haslam_intent.json"):
        f = src.with_name(src.name[: -len(".kicad_pcb")] + ext)
        if f.exists():
            shutil.copy2(f, dst_dir / (stem + ext))
    return dst_dir / (stem + ".kicad_pcb")


def brief_check(py, board):
    """(open assumptions as text, commutation cells) of the board's brief under its own intent file."""
    code = ("import sys, json\nfrom haslam.board.kicad_file import load\nfrom haslam.circuit.brief import build\n"
            "from haslam.circuit.resolve import questions_text\nb = build(load(sys.argv[1]))\n"
            "print(json.dumps(dict(n=len(b.get('assumptions') or []), text=questions_text(b) or '',"
            " cells=sum(1 for s in b.get('structures') or [] if s.get('kind') == 'commutation_cell'))))")
    r = subprocess.run([py, "-c", code, str(board)], env=haslam_env(REPO), capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(f"brief failed:\n{r.stderr[-2000:]}")
    return json.loads(r.stdout.strip().splitlines()[-1])


def submit(a):
    out = Path(a.out_dir).resolve()
    if (out / "plan.json").exists():
        raise SystemExit(f"{out} already holds a run (plan.json); use a new OUT_DIR")
    py = python_env(a.python)
    inp = copy_board(a.board, out / "input")
    br = brief_check(py, inp)
    if br["n"] and not a.facts_done:
        print(br["text"])
        print(f"\n{br['n']} value(s) assumed. State them in {Path(a.board).name[:-10]}.haslam_intent.json beside the "
              "board (haslam.intent/1 'facts') and run again, or pass --facts-done to run on the assumptions.")
        shutil.rmtree(out / "input")
        return 2
    code = {k: str(checkout(k)) for k in PINS}
    t_ctrl = control_time_s(inp)
    cands = []
    for name, needs_cells, _ in FLOWS:
        if needs_cells and not br["cells"]:
            log(f"{name}: skipped, the brief has no commutation cell (it would repeat its stage-free twin)")
            continue
        cands += [f"{name}-s{s}" for s in range(a.k)]
    plan = dict(schema="haslam.maxeffort/1", board=str(Path(a.board).resolve()), input=str(inp), k=a.k,
                python=py, judge_code=str(REPO), code=code, pins={k: dict(branch=b, commit=c) for k, (b, c) in PINS.items()},
                time_s=BUDGET_X * t_ctrl, control_time_s=t_ctrl, budget_x=BUDGET_X, branches=BRANCHES,
                stage_trials=STAGE_TRIALS, assumptions_open=br["n"], cells=br["cells"], candidates=cands,
                submitted=time.strftime("%Y-%m-%dT%H:%M:%S"))
    (out / "cands").mkdir(parents=True, exist_ok=True)
    (out / "plan.json").write_text(json.dumps(plan, indent=1))
    # wall limit: the run's counted budget times the work ceiling; a stage search gets the same again before its run
    base_s = WORK_CEILING * plan["time_s"]
    jobs = []
    for c in cands:
        t = base_s * (2 if c.startswith("staged-modules") else 1)
        jobs.append(dict(cmd=f"{shlex.quote(py)} tools/maxeffort/run.py _candidate {shlex.quote(str(out))} {c}",
                         name=f"maxeffort-{c}", cpus=JOB_CPUS, mem=JOB_MEM, timeout=f"{int(math.ceil(t / 60))}m",
                         prio=a.prio, **{"class": "timed"}))
    (out / "jobs.jsonl").write_text("".join(json.dumps(j) + "\n" for j in jobs))
    owner = a.owner or "maxeffort-" + out.name[:24]
    cmd = ["haslamq", "submit", "--jobs", str(out / "jobs.jsonl"), "--kicad", "--owner", owner, "--cwd", str(REPO)]
    log(f"{len(cands)} candidates ({', '.join(sorted({c.rsplit('-s', 1)[0] for c in cands}))} x {a.k} seeds), "
        f"staged --time {plan['time_s']:.0f} s, elastic --budget-x {BUDGET_X:g}; owner {owner}")
    if a.dry_run:
        log("dry run: " + " ".join(shlex.quote(x) for x in cmd))
        return 0
    run(cmd)
    log(f"when the jobs end: {out}/ranking.md and {out}/best.kicad_pcb (or run: {sys.argv[0]} rank {out})")
    return 0


# ------------------------------------------------------------------------------------------------ one candidate
def flow_command(plan, name, seed, cd):
    """(cwd, argv, env) of one candidate's place-and-route; writes cd/out.kicad_pcb."""
    py, inp, out = plan["python"], cd / "in" / "board.kicad_pcb", cd / "out.kicad_pcb"
    binds = [cd.parents[1], cache_dir()]
    stage, elastic = plan["code"]["stage"], str(REPO)      # the elastic engine is on main (#229)
    if name.startswith("staged"):
        argv = [py, "-u", "-m", "haslam.joint.cli", "run", str(inp), str(out), "--seed", str(seed),
                "--time", f"{plan['time_s']:.0f}", "--max-iters", "0", "--no-modules", "--report", str(cd / "report.json"),
                "--workdir", str(cd / "work"), "--keep",
                "--set", f"branches={plan['branches']}", "--set", "branch_end=none"]
        if name == "staged-modules":
            argv += ["--set", f"stage_modules={cd / 'modules'}", "--set", "stage_soft_price=1",
                     "--set", "stage_feed_copper=1", "--set", "stage_soft_out=1", "--set", "stage_pick_axes=W,displaced"]
        else:
            # the stage-free twin says so: main's staged flow has stage modules on by default. null (not none): the
            # pinned stage checkout reads any falsy value as off and predates stage_modules=none
            argv += ["--set", "stage_modules=null"]
        return Path(stage) / "haslam", argv, haslam_env(stage, binds)
    env = haslam_env(elastic, binds)
    env.update(HASLAM_STAGE_SRC=stage, HASLAM_STAGE_CACHE=str(cd / "stcache"))
    argv = [py, "-u", "-m", "haslam.elastic", str(inp), str(out), "--seed", str(seed), "--budget-x", f"{plan['budget_x']:g}",
            "--report", str(cd / "report.json"), "--stages", "auto" if name == "elastic-auto" else "none"]
    if name == "elastic-auto":
        argv += ["--stage-trials", str(plan["stage_trials"])]
    return Path(elastic) / "haslam", argv, env


def stage_menu(plan, seed, cd, logf):
    """The board's stage modules for the staged-modules flow: the M3 stage search fitted on this board (as the r3
    searches: free context, fit checked on the run's input, escape lanes, thermal facts), then its menus."""
    stage = Path(plan["code"]["stage"])
    corpus = cd / "corpus"
    copy_board(cd / "in" / "board.kicad_pcb", corpus / "boards" / "board")
    intent = cd / "in" / "board.haslam_intent.json"
    facts_dir = cd / "facts"
    facts_dir.mkdir(exist_ok=True)
    env = haslam_env(stage, [cd.parents[1], cache_dir()])
    env.update(HASLAM_CORPUS=str(corpus), NUMBA_CACHE_DIR=str(cd / "numba"))
    lib = os.environ.get("HASLAM_STAGE_LIBRARY")
    argv = [plan["python"], str(stage / "tools/research/power/search.py"), str(cd / "S"), "board", "--context", "free",
            "--trials", str(plan["stage_trials"]), "--batch", "2", "--oversample", "3", "--seed", str(seed),
            "--physical-ranges", "--thermal-facts", "--escapes", "--target", str(cd / "in" / "board.kicad_pcb")]
    argv += ["--library", "3", "--library-pool", "16"] if lib and Path(lib).is_dir() else ["--library", "0"]
    mods = [plan["python"], str(stage / "tools/research/power/m3_modules.py"), str(cd / "S"), str(cd / "modules"),
            "--boards", "board"]
    if intent.exists():
        argv += ["--facts", str(intent)]
        shutil.copy2(intent, facts_dir / "board.facts.json")
        mods += ["--facts", str(facts_dir)]
    for cmd in (argv, mods):
        logf.write("$ " + " ".join(shlex.quote(x) for x in cmd) + "\n")
        logf.flush()
        r = subprocess.run(cmd, cwd=stage / "haslam", env=env, stdout=logf, stderr=subprocess.STDOUT)
        if r.returncode:
            logf.write(f"exit {r.returncode}: the run goes on with the modules there are\n")
    (cd / "modules").mkdir(exist_ok=True)


def judge(plan, cd, out):
    """The one judge: KiCad rank as the harness judges (restart.judge), then the physics evaluation and the intent's
    status. Returns the result dict (status files kept beside)."""
    import importlib.util
    os.environ["HASLAM_BUDGET"] = "work"
    spec = importlib.util.spec_from_file_location("restart", REPO / "tools" / "haslamres" / "restart.py")
    R = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(R)
    inp = cd / "in" / "board.kicad_pcb"
    res = dict(rank=None, unconnected=None, new_errors=None, illegal=None, hard=None, mW_eq=None)
    if not out.exists() or out.stat().st_size == 0:
        res["note"] = "no board"
        return res
    base = copy_board(inp, cd / "base")      # the input's own errors (the judged board takes the task's rules)
    b0 = R.drc(base, inp, 3600.0) or {}
    rank = R.judge(out, inp, b0.get("types", {}), 3600.0, True, b0.get("overlaps", ()))
    if rank is None:
        res["note"] = "DRC failed"
        return res
    res.update(rank=list(rank), unconnected=rank[2], new_errors=rank[3], illegal=rank[4])
    intent = cd / "in" / "board.haslam_intent.json"
    if intent.exists():
        shutil.copy2(intent, out.with_name("out.haslam_intent.json"))
    env = haslam_env(REPO, [cd.parents[1], cache_dir()])
    ev = cd / "eval.json"
    cmd = [plan["python"], "-m", "haslam.excite.evaluate", str(out), "-o", str(ev), "--project", str(cd / "in")]
    if intent.exists():
        cmd += ["--intent", str(intent)]
    with open(cd / "judge.log", "w") as lf:
        r = subprocess.run(cmd, env=env, stdout=lf, stderr=subprocess.STDOUT)
        st = cd / "status.json"
        if not r.returncode:
            code = ("import sys, json\nfrom haslam.intent import objective as OB\nfrom haslam.intent.__main__ import _brief\n"
                    "ev = json.load(open(sys.argv[1])); it = sys.argv[3] or None\n"
                    "json.dump(OB.evaluate(ev, it, _brief(ev, it)), open(sys.argv[2], 'w'), default=str)")
            r = subprocess.run([plan["python"], "-c", code, str(ev), str(st), str(intent) if intent.exists() else ""],
                               env=env, stdout=lf, stderr=subprocess.STDOUT)
    if r.returncode:
        res["note"] = "physics judge failed (judge.log)"
    return res


def candidate(a):
    out_dir = Path(a.out_dir)
    plan = json.loads((out_dir / "plan.json").read_text())
    name, seed = a.name.rsplit("-s", 1)
    cd = out_dir / "cands" / a.name
    shutil.rmtree(cd, ignore_errors=True)
    copy_board(plan["input"], cd / "in")
    t0, c0 = time.time(), resource_cpu()
    with open(cd / "log.txt", "w") as logf:
        if name == "staged-modules":
            stage_menu(plan, int(seed), cd, logf)
        cwd, argv, env = flow_command(plan, name, int(seed), cd)
        env["NUMBA_CACHE_DIR"] = str(cd / "numba")
        logf.write("$ " + " ".join(shlex.quote(x) for x in argv) + "\n")
        logf.flush()
        rc = subprocess.run(argv, cwd=cwd, env=env, stdout=logf, stderr=subprocess.STDOUT).returncode
    res = dict(name=a.name, flow=name, seed=int(seed), exit=rc, wall_s=round(time.time() - t0),
               cpu_s=round(resource_cpu() - c0))
    res.update(judge(plan, cd, cd / "out.kicad_pcb"))
    shutil.rmtree(cd / "numba", ignore_errors=True)
    (cd / "result.json").write_text(json.dumps(res, indent=1))
    rank_if_done(out_dir)
    return 0


def resource_cpu():
    import resource
    r = resource.getrusage(resource.RUSAGE_CHILDREN)
    return r.ru_utime + r.ru_stime


# ------------------------------------------------------------------------------------------------ ranking
def rank_if_done(out_dir):
    out_dir = Path(out_dir)
    with open(out_dir / ".rank.lock", "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        plan = json.loads((out_dir / "plan.json").read_text())
        missing = [c for c in plan["candidates"] if not (out_dir / "cands" / c / "result.json").exists()]
        if missing:
            log(f"{len(missing)} candidate(s) still running")
            return 1
        return rank(out_dir, plan)


def rank(out_dir, plan):
    """Order every judged candidate: KiCad rank (legal, clean, unconnected, new errors, placement problems), then
    the intent's key (hard violations, mW_eq) on the terms every candidate with a status computed."""
    rows = []
    for c in plan["candidates"]:
        f = out_dir / "cands" / c / "result.json"
        if f.exists():
            r = json.loads(f.read_text())
            st = out_dir / "cands" / c / "status.json"
            r["_status"] = str(st) if st.exists() else None
            rows.append(r)
    sts = [r["_status"] for r in rows if r["_status"]]
    if sts:
        code = ("import sys, json\nfrom haslam.intent import objective as OB\n"
                "S = [json.load(open(p)) for p in sys.argv[1:]]\ncommon = OB.common_terms(S)\n"
                "print(json.dumps(dict(keys=[list(OB.key(s, common)) for s in S], common=sorted(common))))")
        r = subprocess.run([plan["python"], "-c", code, *sts], env=haslam_env(REPO), capture_output=True, text=True)
        keys = json.loads(r.stdout.strip().splitlines()[-1]) if not r.returncode else dict(keys=[], common=[])
        if r.returncode:
            log("intent keys failed: " + r.stderr[-800:])
        for p, k in zip(sts, keys["keys"]):
            row = next(x for x in rows if x["_status"] == p)
            row["hard"], row["mW_eq"] = k[0], k[1]
        common = keys["common"]
    else:
        common = []
    inf = float("inf")

    def key(r):
        k = tuple(r["rank"]) if r.get("rank") else (2, 2, inf, inf, inf)
        return k + (inf if r.get("hard") is None else r["hard"], inf if r.get("mW_eq") is None else r["mW_eq"])
    rows.sort(key=key)
    lines = [f"# Max effort ranking: {Path(plan['board']).name}", "",
             f"{len(rows)} candidates; judged on legal, unconnected, new DRC errors (haslam.rank.board_rank), then hard "
             f"violations and mW_eq on {len(common)} terms every candidate computed. Pins: "
             + ", ".join(f"{k} {v['branch']}@{v['commit'][:8]}" for k, v in plan["pins"].items()), "",
             "| # | candidate | legal | unconnected | new DRC errors | hard | mW_eq | CPU h | wall h | note |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for i, r in enumerate(rows, 1):
        legal = "-" if not r.get("rank") else ("yes" if r["rank"][0] == 0 else "no")
        fmt = (lambda v, f="{}": "-" if v is None else f.format(v))
        lines.append(f"| {i} | {r['name']} | {legal} | {fmt(r.get('unconnected'))} | {fmt(r.get('new_errors'))} | "
                     f"{fmt(r.get('hard'), '{:g}')} | {fmt(r.get('mW_eq'), '{:.4g}')} | {r['cpu_s'] / 3600:.2f} | "
                     f"{r['wall_s'] / 3600:.2f} | {r.get('note', '')} |")
    cpu = sum(r["cpu_s"] for r in rows) / 3600
    lines += ["", f"Total CPU {cpu:.1f} h (children of the jobs; KiCad in Apptainer included)."]
    best = rows[0] if rows and rows[0].get("rank") else None
    if best:
        src = out_dir / "cands" / best["name"]
        shutil.copy2(src / "out.kicad_pcb", out_dir / "best.kicad_pcb")
        for f in (src / "in").iterdir():
            if f.name != "board.kicad_pcb":
                shutil.copy2(f, out_dir / f.name.replace("board", "best", 1))
        lines += [f"Winner: {best['name']} -> best.kicad_pcb"]
    else:
        lines += ["No candidate produced a judged board."]
    (out_dir / "ranking.md").write_text("\n".join(lines) + "\n")
    (out_dir / "ranking.json").write_text(json.dumps(dict(order=[r["name"] for r in rows], rows=rows,
                                                          common_terms=common), indent=1, default=str))
    log("\n".join(lines[-3:]))
    return 0


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] == "_candidate":
        ap = argparse.ArgumentParser()
        ap.add_argument("out_dir"), ap.add_argument("name")
        return candidate(ap.parse_args(argv[1:]))
    if argv and argv[0] == "rank":
        ap = argparse.ArgumentParser(description="judge what has finished and write the ranking")
        ap.add_argument("out_dir")
        a = ap.parse_args(argv[1:])
        return rank(Path(a.out_dir), json.loads((Path(a.out_dir) / "plan.json").read_text()))
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("board")
    ap.add_argument("out_dir")
    ap.add_argument("--k", type=int, default=K_DEFAULT, help="seeds per flow (default %(default)s)")
    ap.add_argument("--facts-done", action="store_true", help="run although the brief still assumes values")
    ap.add_argument("--prio", type=int, default=5, help="haslamq priority (default %(default)s)")
    ap.add_argument("--owner", help="haslamq owner (default maxeffort-<board>)")
    ap.add_argument("--python", help="interpreter with the flows' packages (default: a venv built in the cache)")
    ap.add_argument("--dry-run", action="store_true", help="prepare OUT_DIR and print the submit command only")
    return submit(ap.parse_args(argv))


if __name__ == "__main__":
    sys.exit(main())
