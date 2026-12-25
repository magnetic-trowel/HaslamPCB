#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""holdout: the held-out boards that confirm a change (docs/topics/verification/holdout-protocol.md).

  holdout.py draw   [--seed N]                      # writes holdout-candidates.csv: every candidate, in drawn order
  holdout.py todo   --checks DIR                    # the candidates whose check is needed now, one id per line
  holdout.py check  --checks DIR --harness SHA --method ID --boards ID,ID   # prepare, then the feasibility check
  holdout.py freeze --checks DIR                    # writes holdout.txt, holdout-hard.txt and the check's columns
  holdout.py half   1|2                             # the boards of one half, for `haslamres exp submit --only @FILE`
  holdout.py read   EXPERIMENT --look 1|2           # the primary test of a use, at its boundary

The draw reads the corpus manifest, the suite lists and, for `exposed`, the results index; it reads no score of any
run. draw makes the order; todo and check go down it, an owner's next board only when the one before failed; freeze
takes the first board of each owner that passed. A board fails on facts of its input alone: it does not prepare, its
human layout does not pass the benchmark's own scoring (main stratum), there is nothing to place or connect, or haslam.feasibility
proves that it cannot be built under its own rules.
"""
import argparse
import csv
import json
import os
import random
import subprocess
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[2] / "bench" / "src")]
import suites as S  # noqa: E402

SEED = 20261224
MIN_FOOTPRINTS = 10                      # the main stratum
HARD_FOOTPRINTS = 150                    # "large" is more than this
HARD_BOARDS = 60
HARD_CLASSES = ("layers6", "bga", "large")
SPRINT_LISTS = ("sprint-frontier", "sprint-quality", "sprint-quality-additions")
OWN = ("holdout", "holdout-hard")        # the lists this tool writes: no input of the draw
# Two looks, after half of the boards and after all, at a 5 % two-sided false-positive rate over both (O'Brien-Fleming,
# critical |z| 2.797 and 1.977; checked by simulation, 5.05 % of 400,000 null trials)
LOOKS = {1: 0.00516, 2: 0.0480}
DRAWN = ("board", "stratum", "owner", "place", "choice", "layers", "footprints", "classes", "exposed", "refetchable")
CHECKED = ("prepared", "qualified", "movable", "connections", "infeasible", "verdict")


def corpus():
    return Path(os.path.expanduser(os.environ.get("HASLAM_CORPUS", "~/haslam-boards")))


def suite_ids(d, names=None):
    """Board ids of the suite lists in d and d/mech (names: only those lists), this tool's own lists left out."""
    ps = [p for p in [*Path(d).glob("*.txt"), *Path(d).glob("mech/*.txt")] if p.stem not in OWN]
    return {b for p in ps if names is None or p.stem in names for b in S.read_ids(p)}


def exposed_boards(index):
    """Boards an experiment of up to SWEEP_BOARDS boards has run on: someone may have looked at them."""
    c = S.open_index(index)
    size = dict(c.execute("SELECT experiment, COUNT(DISTINCT board) FROM runs GROUP BY 1"))
    out = {b for b, e in c.execute("SELECT DISTINCT board, experiment FROM runs WHERE COALESCE(experiment, '') != ''")
           if size[e] <= S.SWEEP_BOARDS}
    c.close()
    return out


def likeness(r):
    """Equal for two copies of one design under two owners."""
    return r.get("footprints"), r.get("nets"), r.get("tracks"), r.get("vias")


def hard_classes(r):
    return [c for c, yes in zip(HARD_CLASSES, ((r.get("layers") or 0) >= 6, "bga" in r["tags"],
                                               (r.get("footprints") or 0) > HARD_FOOTPRINTS)) if yes]


def draw(rows, in_suites, sprint, exposed, seed=SEED):
    """The candidates in drawn order (dicts of DRAWN). rows: the corpus manifest; in_suites: boards of any suite;
    sprint: boards of the sprint lists, whose owners are left out; exposed: exposed_boards.

    main: DRC-clean as drawn, MIN_FOOTPRINTS or more. hard: fully routed, MIN_FOOTPRINTS to suites.FRONTIER_FOOTPRINTS
    (larger boards are the canary's), of a HARD_CLASSES class, from owners with no main candidate. Both: in no suite,
    not a copy of a suite board. Owners are shuffled (`place`); an owner's boards are ordered (`choice`) by whether
    the public can fetch them again, then unexposed first, then at random."""
    owner = {r["id"]: S.owner_of(r.get("repo") or r["id"]) for r in rows}
    seen = {owner[b] for b in sprint if b in owner}
    copies = {likeness(r) for r in rows if r["id"] in in_suites}
    free = [r for r in sorted(rows, key=lambda r: r["id"]) if r["id"] not in in_suites and owner[r["id"]] not in seen
            and (r.get("footprints") or 0) >= MIN_FOOTPRINTS and likeness(r) not in copies]
    main = [r for r in free if "drc-clean" in r["tags"]]
    mine = {owner[r["id"]] for r in main}
    hard = [r for r in free if owner[r["id"]] not in mine and r.get("routed") and "partially-routed" not in r["tags"]
            and r["footprints"] <= S.FRONTIER_FOOTPRINTS and hard_classes(r)]
    out = []
    for stratum, pool in (("main", main), ("hard", hard)):
        rng = random.Random(f"{seed}:holdout:{stratum}")
        own = {}
        for r in pool:
            own.setdefault(owner[r["id"]], []).append(r)
        order = sorted(own)
        rng.shuffle(order)
        for place, o in enumerate(order):
            rs = own[o]
            rng.shuffle(rs)
            rs.sort(key=lambda r: ("host-robots-restricted" in r["tags"], r["id"] in exposed))
            out += [dict(board=r["id"], stratum=stratum, owner=o, place=place, choice=k, layers=r.get("layers"),
                         footprints=r["footprints"], classes=";".join(hard_classes(r)), exposed=int(r["id"] in exposed),
                         refetchable=int("host-robots-restricted" not in r["tags"])) for k, r in enumerate(rs)]
    return out


def verdict(c, chk):
    """'ok', or why the candidate is left out; None while it has no check. Facts of the input only."""
    if chk is None:
        return None
    if not chk["prepared"]:
        return "does not prepare"
    if c["stratum"] == "main" and not chk["qualified"]:
        return "human layout fails the benchmark's scoring"
    if not chk["movable"] or not chk["connections"]:
        return "nothing to place or connect"
    if chk["infeasible"]:
        return "infeasible: " + " ".join(chk["infeasible"])
    return "ok"


def walk(cands, checks):
    """(chosen, todo): per owner in drawn order the first candidate that passed, and those to check next. The hard
    stratum stops at HARD_BOARDS, its classes filled in turn (suites.round_robin)."""
    chosen, todo = {"main": [], "hard": []}, []
    owners = {}
    for c in cands:
        owners.setdefault((c["stratum"], int(c["place"]), c["owner"]), []).append(c)
    first = []   # per owner: (its standing candidate, checked?)
    for (stratum, _, _), cs in sorted(owners.items()):
        for c in sorted(cs, key=lambda c: int(c["choice"])):
            v = verdict(c, checks.get(c["board"]))
            if v is None or v == "ok":
                first.append((stratum, c, v))
                break
    chosen["main"] = [c["board"] for s, c, v in first if s == "main" and v == "ok"]
    todo += [c for s, c, v in first if s == "main" and v is None]
    hard = {c["board"]: (c, v) for s, c, v in first if s == "hard"}
    picked = S.round_robin(list(hard), HARD_CLASSES, lambda b: hard[b][0]["classes"].split(";"), HARD_BOARDS, set(),
                           {b: c["owner"] for b, (c, _) in hard.items()})
    todo += [hard[b][0] for b in picked if hard[b][1] is None]
    chosen["hard"] = [b for b in picked if hard[b][1] == "ok"]
    return chosen, [c["board"] for c in todo]


def read_checks(d):
    return {p.stem: json.loads(p.read_text()) for p in Path(d).glob("*.json")}


def read_csv(p):
    with open(p, newline="") as f:
        return list(csv.DictReader(f))


def write_csv(p, rows, cols):
    with open(p, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, lineterminator="\n", extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def half(ids, k):
    """The first or second half of a held-out list, in its drawn order."""
    n = (len(ids) + 1) // 2
    return ids[:n] if k == 1 else ids[n:]


def primary(a, b, look):
    """The primary test of a use: clean, one seed per board, control a and arm b ({board: bool}), at `look`'s boundary:
    dict(n, gained, lost, diff, p, crossed). Exact McNemar; the arm's gain is positive."""
    from haslambench import stats
    gained, lost = sum(b[x] and not a[x] for x in a), sum(a[x] and not b[x] for x in a)
    p = stats.mcnemar_exact(gained, lost)
    return dict(n=len(a), gained=gained, lost=lost, diff=(gained - lost) / len(a), p=p, crossed=p <= LOOKS[look])


def read(name, look, boards):
    """Print the primary test of experiment `name`. Look 1 prints whether the boundary is crossed and, when it is not,
    nothing else: an effect seen half way is a reason to change something half way."""
    import haslamres as K
    e = K.load_exp(name)
    ids = boards if look == 2 else half(boards, 1)
    ctl, arms = e["control"]["method"], e["arm_methods"]
    rows = {(r["method_id"], r["board"]): r for r in K.exp_rows(e)[0]}
    clean = {}
    for m in (ctl, *arms.values()):
        rs = {b: rows[m, b] for b in ids}
        gone = [b for b, r in rs.items() if K.unfinished(r) == "not_run"]
        if gone:
            raise SystemExit(f"refused: {len(gone)} of {len(ids)} runs of {m} are not made yet; the look comes after all of them")
        clean[m] = {b: r["status"] == "ok" and bool(r["clean"]) for b, r in rs.items()}   # a run that failed is not clean
    for arm, m in arms.items():
        t = primary(clean[ctl], clean[m], look)
        if look == 1 and not t["crossed"]:
            print(f"{arm}: look 1, {t['n']} boards: boundary not crossed. Run the second half.")
            continue
        from haslambench import stats
        lo, hi = stats.bootstrap_ci([clean[m][b] - clean[ctl][b] for b in ids])
        print(f"{arm}: look {look}, {t['n']} boards: clean {sum(clean[ctl].values())} -> {sum(clean[m].values())}, "
              f"{100 * t['diff']:+.1f} points [{100 * lo:+.1f}, {100 * hi:+.1f}], {t['gained']} gained, {t['lost']} lost, "
              f"p {t['p']:.4f} against {LOOKS[look]}: " + ("different" if t["crossed"] else "undecided"))
    for m in clean if look == 2 else ():
        bad = [K.unfinished(rows[m, b]) or rows[m, b]["status"] for b in ids if rows[m, b]["status"] != "ok"]
        print(f"{m}: {len(bad)} runs without a scored board (counted as not clean): " + ", ".join(f"{k} {bad.count(k)}" for k in sorted(set(bad))))


def check_board(bid, harness, method, scan_out):
    """Prepare the board as an experiment's job does (haslamres job --content-only) and read its task: dict(prepared,
    qualified, movable, infeasible: ['kind:code'], ...)."""
    import haslamres as K
    env = {k: v for k, v in os.environ.items() if k != "HASLAMQ_SCRATCH"}
    scratch = Path(os.environ.get("HASLAMQ_SCRATCH") or K.user_tmp("holdout-check")) / bid
    scratch.mkdir(parents=True, exist_ok=True)
    code = K.code_dir(harness)
    log = scratch / "check.log"
    with open(log, "w") as f:
        rc = subprocess.run([code.with_name(code.name + ".venv") / "bin" / "python", code / "tools/haslamres/haslamres.py",
                             "job", "--board", bid, "--harness", harness, "--haslam", harness, "--method", method,
                             "--content-only"], env=dict(env, HASLAMQ_SCRATCH=str(scratch)), stdout=f, stderr=f).returncode
    failed = K.board_dir(bid) / "prepare-failures" / f"{harness[:12]}.json"
    rec = next(iter(scratch.glob(f"w-*/tasks/{bid}/task.json")), None)
    if rec is None and not failed.exists():
        raise SystemExit(f"{bid}: rc {rc}, neither a task nor a recorded failure to prepare:\n{K.tail(log)}")
    if rec is None:
        return dict(prepared=False, harness=harness)
    task = json.loads(rec.read_text())
    pf = (task.get("tasks") or {}).get("place-fixed") or {}
    ids = scratch / "ids.txt"
    ids.write_text(bid + "\n")
    # the feasibility scan reads <cache>/<board>.<any>/: give it this task alone, not whatever the shared cache holds
    cache = scratch / "cache"
    cache.mkdir(exist_ok=True)
    if not (cache / f"{bid}.0").exists():
        (cache / f"{bid}.0").symlink_to(rec.parent)
    subprocess.run([code.with_name(code.name + ".venv-haslam") / "bin" / "python", code / "tools/feasibility/scan.py", "run",
                    "--boards", ids, "--out", scan_out, "--cache", cache], check=True,
                   env=dict(env, PYTHONDONTWRITEBYTECODE="1"))
    scan = json.loads((Path(scan_out) / "boards" / f"{bid}.json").read_text())["kinds"]
    errs = {k: v["error"] for k, v in scan.items() if "error" in v}
    if errs or set(scan) != {"route", "joint-fixed"}:
        raise SystemExit(f"{bid}: feasibility check incomplete: {errs or sorted(scan)}")
    return dict(prepared=True, harness=harness, task_spec=task.get("task_spec"), qualified=bool(task.get("qualified")),
                human_drc={k: task["reference"]["drc"].get(k) for k in ("unconnected", "errors")},
                roundtrip={k: v.get("ok") for k, v in (task.get("roundtrip") or {}).items()},
                movable=pf.get("movable"), connections=(pf.get("input_stats") or {}).get("connections"), pads=task["reference"]["stats"]["pads"],
                infeasible=sorted({f"{k}:{f['code']}" for k, v in scan.items() if v["blocked"]
                                   for f in v["findings"] if f["severity"] == "block"}))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=("draw", "todo", "check", "freeze", "half", "read"))
    ap.add_argument("what", nargs="?", help="half: 1 or 2; read: the experiment")
    ap.add_argument("--look", type=int, choices=tuple(LOOKS))
    ap.add_argument("--suites", default=str(S.REPO / "bench" / "suites"))
    ap.add_argument("--index", default=os.path.join(os.path.expanduser(os.environ.get("HASLAM_RESULTS", "~/haslam-baselines")),
                                                    "index.sqlite"))
    ap.add_argument("--seed", type=int, default=SEED)
    ap.add_argument("--checks", help="folder of the check results, one <board>.json each")
    ap.add_argument("--harness"), ap.add_argument("--method"), ap.add_argument("--boards")
    a = ap.parse_args()
    d = Path(a.suites)
    table = d / "holdout-candidates.csv"
    if a.cmd == "draw":
        if any((d / f"{n}.txt").exists() for n in OWN):
            raise SystemExit("refused: the held-out lists are frozen; a new draw is a new pool (holdout-protocol.md, Retiring)")
        rows = S.jsonl(corpus() / "manifest.jsonl")
        out = draw(rows, suite_ids(d), suite_ids(d, SPRINT_LISTS), exposed_boards(a.index), a.seed)
        write_csv(table, out, DRAWN)
        for s in ("main", "hard"):
            mine = [c for c in out if c["stratum"] == s]
            print(f"{s}: {len(mine)} candidates of {len({c['owner'] for c in mine})} owners")
        return
    if a.cmd == "half":
        print("\n".join(half(S.read_ids(d / "holdout.txt"), int(a.what))))
        return
    if a.cmd == "read":
        return read(a.what, a.look, S.read_ids(d / "holdout.txt"))
    if a.cmd == "check":
        for bid in a.boards.split(","):
            p = Path(a.checks) / f"{bid}.json"
            if not p.exists():
                r = check_board(bid, a.harness, a.method, Path(a.checks) / "scan")
                p.with_suffix(".tmp").write_text(json.dumps(r) + "\n")
                p.with_suffix(".tmp").rename(p)
                print(bid, r, flush=True)
        return
    cands, checks = read_csv(table), read_checks(a.checks)
    chosen, todo = walk(cands, checks)
    if a.cmd == "todo":
        print("\n".join(todo))
        return
    if todo:
        raise SystemExit(f"refused: {len(todo)} candidates still to check (holdout.py todo)")
    for c in cands:
        chk = checks.get(c["board"])
        if chk:
            c.update(prepared=int(chk["prepared"]), qualified=int(chk.get("qualified") or 0), movable=chk.get("movable"),
                     connections=chk.get("connections"),
                     infeasible=" ".join(chk.get("infeasible") or []))
        v = verdict(c, chk)
        c["verdict"] = "drawn" if c["board"] in chosen[c["stratum"]] else "not needed" if v in (None, "ok") else v
    write_csv(table, cands, DRAWN + CHECKED)
    for s, name in zip(("main", "hard"), OWN):
        (d / f"{name}.txt").write_text("\n".join(chosen[s]) + "\n")
        print(f"{name}: {len(chosen[s])} boards")


if __name__ == "__main__":
    main()
