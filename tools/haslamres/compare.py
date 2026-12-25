#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Paired comparison of stored arms against a control, as a Pareto set of endpoints.

  compare.py EXPERIMENT [--control METHOD] [--arm METHOD ...]
  compare.py --control METHOD --arm METHOD [--arm METHOD] --boards FILE|id,id

The board is the unit: an arm's and the control's runs are paired by board and attempt, and a board's difference is
the mean over its attempts. Endpoints (haslamres `exp report` prints the same table):
- clean: the DRC evaluator's own `clean` flag;
- unconnected: KiCad's unconnected items; a run that failed (no board) has every connection of its task open;
- errors: DRC errors of the method's own;
- open modules: physics modules whose loop is not closed by copper;
- physics: sum of min(u, 5) over the modules CLOSED IN BOTH boards of the pair. An open loop is measured as if a
  straight strip closed it, which reads better than most routed copper: 28 of 29 clean boards improved when every
  track and via was deleted. So a module open in either board has no part in the sum, and opening or closing one is
  the endpoint above, not a price.
Two boards measured by different evaluators are not compared (`mixed`): the pair has no physics (or DRC) value.

Tests: sign-flip over boards (summed per repository when one has several); the verdict is Holm's adjustment over every
endpoint of every arm shown, at 0.05. The bootstrap interval is a description, not a test: with a few boards carrying the
variance it excludes 0 too often (errors: 11 % of null comparisons at a nominal 5 %). `null` compares the control's own
attempts: what no change looks like on these boards. CPU: counted work (charged_s) is the comparable figure; raw
seconds also hold numba compiles of an unwarmed cache and host load, shown by `yardstick` (CPU per charged second of the
KiCad DRC and floorplan steps, native code that no arm compiles) and `compile`.
"""
import argparse
import gzip
import hashlib
import json
import math
import statistics
import sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "bench" / "src")]
from haslambench import stats  # noqa: E402

U_CAP = 5.0        # haslam.joint.scorecard.U_CAP: one module far over budget must not hide the others
ENDPOINTS = (("clean", True), ("unconnected", False), ("errors", False), ("open modules", False), ("physics", False))
ALPHA = 0.05


# ------------------------------------------------------------------ physics of two boards
def module_state(m, connected):
    """'closed' (a value on copper all the way), 'open' (a hop without copper, or no value) or 'unknown' of one module
    of a physics evaluation. Chain and crystal modules of evaluators before 2026-12-25 have no open_hops: theirs is
    known only on a board with nothing unconnected (`connected`)."""
    if m.get("u") is None or m.get("error"):
        return "open"
    if m.get("open_hops") is None:
        return "closed" if connected else "unknown"
    return "open" if m["open_hops"] else "closed"


def physics_pair(ma, mb, conn_a, conn_b):
    """Two boards' modules ({id: module}) compared: dict(a, b: capped sums over the modules closed in both; shared: how
    many; open_a, open_b: open modules; opened, closed: ids that change from a to b; unknown: ids left out because an
    open loop could not be told). Modules without a value in both boards measure nothing and are left out."""
    out = dict(a=0.0, b=0.0, shared=0, open_a=0, open_b=0, opened=[], closed=[], unknown=[])
    for k in sorted(set(ma) | set(mb)):
        a, b = ma.get(k) or {}, mb.get(k) or {}
        if a.get("u") is None and b.get("u") is None:
            continue
        sa, sb = module_state(a, conn_a), module_state(b, conn_b)
        if "unknown" in (sa, sb):
            out["unknown"].append(k)
            continue
        out["open_a"] += sa == "open"
        out["open_b"] += sb == "open"
        if sa == sb == "closed":
            out["shared"] += 1
            out["a"] += min(U_CAP, max(0.0, float(a["u"])))
            out["b"] += min(U_CAP, max(0.0, float(b["u"])))
        elif sa != sb:
            out["opened" if sb == "open" else "closed"].append(k)
    return out


def common_evaluator(ea, eb, prefer=None, same=()):
    """(id on a, id on b) under which two runs may be compared: one evaluator both have (`prefer` first, else the
    last in a's order), else two ids of one group of `same` (evaluators verified equal), else None."""
    both = [k for k in ea if k in eb]
    if both:
        k = prefer if prefer in both else both[-1]
        return k, k
    for g in same:
        a, b = [k for k in ea if k in g], [k for k in eb if k in g]
        if a and b:
            return a[-1], b[-1]
    return None


# ------------------------------------------------------------------ runs
def _budget(log):
    """(counted work s, compile CPU s, yardstick) of a run from its archived log: the joint report's budget (a run of
    several starts charges all of them). yardstick: CPU s per charged s of native steps (KiCad's DRC, CP-SAT)."""
    try:
        lines = [x for x in gzip.open(log, "rt", errors="replace") if x.startswith("{") and '"budget"' in x]
        j = json.loads(lines[-1])
    except (OSError, EOFError, IndexError, ValueError):
        return None, None, None
    b = j.get("budget") or {}
    led = b.get("ledger") or {}
    starts = [s.get("charged_s") for s in j.get("starts") or []] if isinstance(j.get("starts"), list) else []
    work = sum(s for s in starts if s) if any(starts) else b.get("charged_s")
    cpu = ch = 0.0
    for k in ("evaluate/kicad-drc", "place/~floorplan"):
        r = led.get(k) or {}
        c = sum((r.get("charged") or {}).values())
        if c > 0:
            cpu, ch = cpu + r.get("cpu", 0.0) + r.get("child_cpu", 0.0), ch + c
    return work, (led.get("~numba_compile") or {}).get("cpu", 0.0), cpu / ch if ch else None


def load_run(d, r, H, log=True):
    """One run as this module compares it: its evaluations by id, status, CPU and the hash of its board."""
    drc, phys = {}, {}
    ev = [x for x in (H.read_json(p) for p in (Path(d) / "evals").glob("*.json")) if x]
    for e in sorted(ev, key=lambda x: x.get("at") or ""):
        if isinstance(e.get("score"), dict):
            s = e["score"]
            pr = ((e.get("probe") or {}).get("score")) if "clean" not in s else None
            if pr:      # a place task: the probe's route of the placement, clean only when the placement is legal
                s = dict(pr, clean=bool(pr.get("clean") and s.get("legal")))
            drc[e["evaluator"]] = {k: s.get(k) for k in ("clean", "unconnected", "errors", "start_unconnected")}
        if isinstance(e.get("physics"), dict) and not e["physics"].get("error"):
            phys[e["evaluator"]] = e["physics"].get("modules") or {}
    out = Path(d) / "output.kicad_pcb.gz"
    try:
        sha = hashlib.sha1(gzip.open(out).read()).hexdigest() if log else None
    except (OSError, EOFError):
        sha = None
    work, comp, yard = _budget(Path(d) / "adapter.log.gz") if log else (None, None, None)
    return dict(status=r.get("status"), drc=drc, physics=phys, sha=sha, cpu=H.method_cpu_s(r, siblings=[r]), work=work,
                compile=comp, yardstick=yard, dir=str(d))


def load_runs(boards, mids, H, attempts=None, tasks=None, jobs=8, log=True):
    """{(method id, board, attempt): run} of the newest stored run on the board's task (`tasks`: {board: task id};
    without one, the newest of each). A job that was killed has a record with status killed and no evaluation."""
    def one(b):
        got = {}
        base = H.board_dir(b)
        for m in mids:
            for sub, pat in (("incomplete", "*"), ("runs", f"*.{m[:8]}.a*")):
                for rj in sorted((base / sub).glob(f"{pat}/run.json")):
                    r = H.read_json(rj)
                    if not r or r.get("method_id") != m or r.get("repro_of"):
                        continue
                    if attempts is not None and r.get("attempt") not in attempts:
                        continue
                    if tasks and tasks.get(b) and not H.on_task(b, r, tasks[b]):
                        continue
                    if sub == "incomplete":
                        got[m, b, r["attempt"]] = dict(status="killed", drc={}, physics={}, sha=None, cpu=None, work=None,
                                                       compile=None, yardstick=None, dir=str(rj.parent))
                    else:
                        got[m, b, r["attempt"]] = load_run(rj.parent, r, H, log)
        return got
    out = {}
    with ThreadPoolExecutor(jobs) as ex:
        for g in ex.map(one, boards):
            out.update(g)
    return out


def failed(run):
    """Whether a run ended without a board that could be scored: it counts as not clean, with nothing connected."""
    return not run["drc"]


def verified_same(runs, groups):
    """The groups of evaluator ids whose stored totals agree: on every run holding both, and on every pair of runs with
    byte-identical boards on one board id. (accepted, notes). A group nothing verifies, or one pair contradicts, is refused."""
    by_sha = defaultdict(list)
    for (m, b, a), r in runs.items():
        if r["sha"]:
            by_sha[b, r["sha"]].append(r)
    ok, notes = [], []
    for g in groups:
        n = bad = 0
        for rs in by_sha.values():
            seen = {}
            for r in rs:
                for e in g:
                    if e in r["physics"]:
                        seen[e] = {k: (v.get("u"), v.get("open_hops")) for k, v in r["physics"][e].items()}
            vals = list(seen.values())
            for x in vals[1:]:
                n += 1
                bad += x != vals[0]
        if n and not bad:
            ok.append(tuple(g))
            notes.append(f"physics evaluators {' = '.join(g)}: equal on all {n} boards both measured")
        else:
            notes.append(f"physics evaluators {' = '.join(g)} REFUSED: {bad} of {n} boards both measured differ")
    return ok, notes


# ------------------------------------------------------------------ pairing
def pair(ra, rb, drc=None, phys=None, same=()):
    """The endpoint values {name: (a, b) or None} of one pair of runs, with `why` for each endpoint it has none of."""
    out, why = {n: None for n, _ in ENDPOINTS}, {}
    ea = common_evaluator(ra["drc"], rb["drc"], drc)
    fa, fb = failed(ra), failed(rb)
    if fa and fb:
        out["clean"] = (0.0, 0.0)
        return out, dict.fromkeys(("unconnected", "errors", "open modules", "physics"), "both failed")
    if not (fa or fb) and ea is None:
        return out, dict.fromkeys(out, "mixed DRC evaluators")
    da = ra["drc"][ea[0] if ea else list(ra["drc"])[-1]] if not fa else None
    db = rb["drc"][ea[1] if ea else list(rb["drc"])[-1]] if not fb else None
    out["clean"] = tuple(1.0 if d and d["clean"] else 0.0 for d in (da, db))
    start = (da or db).get("start_unconnected")
    un = [start if d is None else d["unconnected"] for d in (da, db)]
    if None not in un:
        out["unconnected"] = tuple(map(float, un))
    else:
        why["unconnected"] = "no value"
    if da and db and None not in (da["errors"], db["errors"]):
        out["errors"] = (float(da["errors"]), float(db["errors"]))
    else:
        why["errors"] = "one failed" if fa or fb else "no value"
    if fa or fb:
        why["physics"] = why["open modules"] = "one failed"
        return out, why
    ep = common_evaluator(ra["physics"], rb["physics"], phys, same)
    if ep is None:
        why["physics"] = why["open modules"] = "mixed physics evaluators" if ra["physics"] and rb["physics"] else "not measured"
        return out, why
    p = physics_pair(ra["physics"][ep[0]], rb["physics"][ep[1]], da["unconnected"] == 0, db["unconnected"] == 0)
    out["open modules"] = (float(p["open_a"]), float(p["open_b"]))
    out["detail"] = p
    if p["shared"]:
        out["physics"] = (p["a"], p["b"])
    else:
        why["physics"] = "no module closed in both"
    return out, why


def compare(runs, a, b, boards, attempts, attempts_b=None, repos=None, **evs):
    """Arm b against arm a (method ids) over boards and attempts (`attempts_b`: b's attempt for each of a's; default the
    same). dict(endpoints={name: stats row}, pairs, left (reasons), opened, closed, cpu ...)."""
    attempts_b = attempts_b or attempts
    vals = {n: defaultdict(list) for n, _ in ENDPOINTS}
    left, missing, detail, cpu, identical, n = Counter(), Counter(), [], [], 0, 0
    for bd in boards:
        for x, y in zip(attempts, attempts_b):
            ra, rb = runs.get((a, bd, x)), runs.get((b, bd, y))
            if ra is None or rb is None:
                missing["control" if ra is None and rb is not None else "arm" if rb is None and ra is not None else "both"] += 1
                continue
            n += 1
            identical += ra["sha"] is not None and ra["sha"] == rb["sha"]
            v, why = pair(ra, rb, **evs)
            for k, w in why.items():
                left[k, w] += 1
            for k in vals:
                if v[k] is not None:
                    vals[k][bd].append(v[k])
            if v.get("detail"):
                detail.append((bd, x, v["detail"]))
            cpu.append((ra, rb))
    out = dict(pairs=n, missing=dict(missing), identical=identical, left=left, endpoints={},
               failed=(sum(failed(p) for p, _ in cpu), sum(failed(q) for _, q in cpu)),
               opened=[(bd, x, k) for bd, x, d in detail for k in d["opened"]],
               closed=[(bd, x, k) for bd, x, d in detail for k in d["closed"]],
               unknown=sum(len(d["unknown"]) for _, _, d in detail), shared=sum(d["shared"] for _, _, d in detail))
    for k, hb in ENDPOINTS:
        va = {bd: statistics.fmean(p for p, _ in v) for bd, v in vals[k].items()}
        vb = {bd: statistics.fmean(q for _, q in v) for bd, v in vals[k].items()}
        out["endpoints"][k] = endpoint(va, vb, hb, repos)
    out["cpu"] = cpu_line(cpu)
    return out


def endpoint(va, vb, higher_better, repos=None):
    """Statistics of one endpoint over boards: means, difference, sign-flip p, bootstrap interval, boards better and
    worse, the difference an 80 % power needs, and how much one board carries (its share of the total absolute change,
    and p without it)."""
    if not va:
        return None
    r = stats.paired(va, vb, clusters={b: (repos or {}).get(b) or b for b in va})
    d = {b: vb[b] - va[b] for b in va}
    sgn = 1 if higher_better else -1
    tot = sum(abs(x) for x in d.values())
    out = dict(n=r["n"], a=r["mean_a"], b=r["mean_b"], diff=r["diff"], ci=r["ci"], p=r["p"],
               better=sum(1 for x in d.values() if sgn * x > 1e-9), worse=sum(1 for x in d.values() if sgn * x < -1e-9),
               mde=2.8 * statistics.stdev(d.values()) / math.sqrt(len(d)) if len(d) > 1 else None, higher_better=higher_better)
    if tot > 1e-9:
        top = max(d, key=lambda b: abs(d[b]))
        rest = {b for b in d if b != top}
        out.update(top=top, top_share=abs(d[top]) / tot,
                   p_without=stats.paired({b: va[b] for b in rest}, {b: vb[b] for b in rest})["p"] if rest else None,
                   diff_without=sum(d[b] for b in rest) / len(rest) if rest else None)
    return out


def cpu_line(pairs):
    """CPU of the pairs with a value in both: raw and counted totals' ratio, medians of compile CPU, and the yardstick's
    median ratio b/a (native code at equal work: load and clock)."""
    def ratio(k):
        v = [(p[k], q[k]) for p, q in pairs if p.get(k) and q.get(k)]
        return (sum(y for _, y in v) / sum(x for x, _ in v), len(v)) if v else (None, 0)
    med = lambda k, i: next(iter([statistics.median(z) for z in [[pr[i][k] for pr in pairs if pr[i].get(k) is not None]] if z]), None)
    y = [q["yardstick"] / p["yardstick"] for p, q in pairs if p.get("yardstick") and q.get("yardstick")]
    return dict(raw=ratio("cpu"), work=ratio("work"), yardstick=statistics.median(y) if y else None,
                compile=(med("compile", 0), med("compile", 1)))


def adjust(results):
    """Holm over every endpoint of every compared arm (`holm` in each endpoint) and the verdict per endpoint."""
    eps = [e for r in results for e in r["endpoints"].values() if e]
    for e, h in zip(eps, stats.holm([e["p"] for e in eps])):
        e["holm"] = h
        good = (e["diff"] > 0) == e["higher_better"]
        e["verdict"] = "undecided" if h >= ALPHA else "better" if good else "worse"
    return results


# ------------------------------------------------------------------ text
def _f(x, nd=3):
    return "-" if x is None else f"{x:.{nd}f}"


HEAD = ["| | endpoint | boards | control | arm | difference | 95 % bootstrap | p | Holm | boards better / worse | "
        "80 % power needs | largest board's share (p without) | verdict |", "|" + "---|" * 13]


def table(name, r, test=True):
    out = []
    for k, _ in ENDPOINTS:
        e = r["endpoints"][k]
        if not e:
            out.append(f"| {name} | {k} | 0 | - | - | - | - | - | - | - | - | - | no pairs |")
            continue
        top = f"{100 * e['top_share']:.0f} % ({_f(e['p_without'])})" if e.get("top") else "-"
        out.append(f"| {name} | {k} | {e['n']} | {_f(e['a'])} | {_f(e['b'])} | {e['diff']:+.3f} | [{_f(e['ci'][0])}, {_f(e['ci'][1])}] | "
                   f"{_f(e['p'], 4)} | {_f(e.get('holm'), 4)} | {e['better']} / {e['worse']} | {_f(e['mde'])} | {top} | "
                   f"{('**' + e['verdict'] + '**' if e['verdict'] != 'undecided' else 'undecided') if test else 'null'} |")
    return out


def notes(name, r):
    c = r["cpu"]
    out = [f"- {name}: {r['pairs']} pairs, {r['identical']} with byte-identical boards; runs without a board: control "
           f"{r['failed'][0]}, arm {r['failed'][1]}. Physics over {r['shared']} modules closed in both; "
           f"{len(r['opened'])} modules opened, {len(r['closed'])} closed by the arm; {r['unknown']} left out (board not fully "
           "connected and the evaluator does not say whether a chain or crystal is open)."]
    if r["missing"]:
        out.append(f"  - **INCOMPLETE:** {sum(r['missing'].values())} pairs have no run yet (not run in: "
                   + ", ".join(f"{k} {v}" for k, v in sorted(r["missing"].items())) + ")")
    mixed = {k: v for (k, w), v in r["left"].items() if w.startswith("mixed")}
    if mixed:
        out.append("  - **MIXED EVALUATORS:** left out " + ", ".join(f"{v} pairs of {k}" for k, v in mixed.items())
                   + ". Re-measure one arm (haslamres rephysics / rescore), or --same-evaluator A=B if they are verified equal.")
    rest = {f"{k}: {w}": v for (k, w), v in r["left"].items() if not w.startswith("mixed")}
    if rest:
        out.append("  - pairs without a value: " + "; ".join(f"{k} {v}" for k, v in sorted(rest.items())))
    big = [k for k, e in r["endpoints"].items() if e and e.get("top_share", 0) > 0.5 and e["n"] > 2]
    if big:
        out.append("  - one board carries over half of the change in: " + ", ".join(f"{k} ({r['endpoints'][k]['top']})" for k in big))
    out.append(f"  - CPU: counted work x{_f(c['work'][0])} ({c['work'][1]} pairs); raw seconds x{_f(c['raw'][0])}"
               + (f", native-code yardstick x{_f(c['yardstick'])}" if c["yardstick"] else "")
               + (f"; numba compile, median s per run {_f(c['compile'][0], 0)} / {_f(c['compile'][1], 0)}"
                  if any(c["compile"]) else "") + ". Judge CPU by counted work.")
    return out


def report(named, null=None, title="Paired endpoints"):
    """Markdown lines of [(arm name, result)] (adjust already done) with the control's null comparison."""
    out = [f"### {title}", "", "Board = unit; each row pairs the same boards and attempts. Physics counts only modules closed in both "
           "boards; modules open are their own endpoint. Verdict: Holm over every endpoint and arm shown, sign-flip p; the bootstrap "
           "interval is descriptive. `null` = the control's second attempt against its first: no change at all.", "", *HEAD]
    for n, r in named:
        out += table(n, r)
    if null:
        out += table("null", null, test=False)
    out.append("")
    for n, r in named:
        out += notes(n, r)
        v = {w: [k for k, e in r["endpoints"].items() if e and e["verdict"] == w] for w in ("better", "worse")}
        out.append(f"  - **{n}: better on {', '.join(v['better']) or 'nothing'}; worse on {', '.join(v['worse']) or 'nothing'}; "
                   "undecided on the rest.**")
    return out + [""]


def compare_methods(H, control, arms, boards, attempts, tasks=None, repos=None, drc=None, phys=None, same=(), log=True, runs=None):
    """(results in arms' order, null result or None, evaluator notes) of stored methods."""
    runs = runs if runs is not None else load_runs(boards, [control, *arms], H, set(attempts), tasks, log=log)
    ok, ev_notes = verified_same(runs, same)
    kw = dict(repos=repos, drc=drc, phys=phys, same=ok)
    res = adjust([compare(runs, control, m, boards, attempts, **kw) for m in arms])
    null = compare(runs, control, control, boards, attempts[:1], attempts[1:2], **kw) if len(attempts) > 1 else None
    return res, null if null and null["pairs"] else None, ev_notes


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("experiment", nargs="?", help="a stored experiment: its methods, boards, attempts and evaluators")
    ap.add_argument("--control", help="method id or name (default: the experiment's recorded control, else its first method)")
    ap.add_argument("--arm", action="append", help="method id or name; repeat (default: the experiment's other methods)")
    ap.add_argument("--boards", help="FILE of ids or id,id (default: the experiment's)")
    ap.add_argument("--attempts", help="0,1 (default: the experiment's)")
    ap.add_argument("--same-evaluator", action="append", default=[], metavar="A=B",
                    help="physics evaluators to treat as one; refused unless equal on every board both measured")
    ap.add_argument("--json", help="also write the numbers here")
    a = ap.parse_args(argv)
    import haslamres as H
    e = H.load_exp(a.experiment) if a.experiment else None
    if not e and not (a.control and a.arm and a.boards):
        ap.error("give an experiment, or --control, --arm and --boards")
    mid = lambda k: H.find_method(k)["id"]
    human = {m["id"] for m in H.methods().values() if m["recipe"]["runner"]["type"] == "reference"}
    ms = [m["id"] for m in (e or {}).get("methods", []) if m["id"] not in human]
    control = mid(a.control) if a.control else (e.get("control") or {}).get("method") or ms[0]
    arms = [mid(x) for x in a.arm] if a.arm else [m for m in ms if m != control]
    if a.boards:
        text = Path(a.boards).read_text() if Path(a.boards).is_file() else a.boards.replace(",", "\n")
        boards = [x.split()[0] for x in text.splitlines() if x.strip() and not x.startswith("#")]
    else:
        boards = (H.exp_dir(e["name"]) / "boards.txt").read_text().split()
    attempts = [int(x) for x in a.attempts.split(",")] if a.attempts else list(range((e or {}).get("attempts") or 2))
    evs = (e or {}).get("evaluators") or {}
    with H._store_reads():
        kind = H.find_method(control)["recipe"].get("kind", "route")
        tasks = {b: H.exp_task_id(e, b, kind) for b in boards} if e else None
        repos = {b: ((H.task_meta(b, (tasks or {}).get(b) or "") or {}).get("record") or {}).get("repo") for b in boards}
        res, null, ev_notes = compare_methods(H, control, arms, boards, attempts, tasks, repos,
                                              evs.get("drc_current") or evs.get("drc"),
                                              evs.get("physics_current") or evs.get("physics"),
                                              [x.split("=") for x in a.same_evaluator])
        names = [H.find_method(m)["name"] for m in arms]
        cname = H.find_method(control)["name"]
    print(f"control: {cname} ({control})\n")
    print("\n".join(report(list(zip(names, res)), null) + [f"- {n}" for n in ev_notes]))
    if a.json:
        for r in [*res, *([null] if null else [])]:
            r["left"] = {f"{k}: {w}": v for (k, w), v in r["left"].items()}
        Path(a.json).write_text(json.dumps(dict(control=control, arms=dict(zip(arms, res)), null=null), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
