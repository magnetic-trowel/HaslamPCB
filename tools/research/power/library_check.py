# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Does a variant library (human + synthesized templates, haslam.stage.library) help the PST15 stage search? A held-out
board's stage searched at a few operating points with three arms, same evaluator, same budget and seed:

    variant   search.py --library-seed --library-origins human,synthesized
    human     search.py --library-seed --library-origins human
    none      search.py --library 0

    library_check.py plan CHECK.json OUT_DIR    facts per point, jobs.jsonl (haslamq submit --jobs), CPU-h
    library_check.py report OUT_DIR             REPORT.md + report.json: per point and arm, the pre-registered
                                                measures (see the experiment's PLAN.md)

CHECK.json (local: names a board): board, cell, inductor_ref, topology, v_sw_max_V, limits, library_dir, search
(runner, trials, batch, oversample, library, library_pool, seed, mem, timeout, cpu_h_per_run), points: [{id, V_in_V,
V_out_V, I_out_A, f_sw_Hz, L_H}]. Each point is checked against the datasheet limits as sensitivity.py does.
"""
import argparse
import json
import shlex
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
ARMS = {"variant": ["--library-seed", "--library-origins", "human,synthesized"],
        "human": ["--library-seed", "--library-origins", "human"],
        "none": ["--library", "0"]}


def plan(a):
    import sensitivity as S
    spec = json.loads(Path(a.check).read_text())
    out = Path(a.out_dir).resolve()
    (out / "facts").mkdir(parents=True, exist_ok=True)
    (out / "runs").mkdir(exist_ok=True)
    sr = spec["search"]
    ch = dict(topology=spec["topology"], cell=spec["cell"], v_sw_max_V=spec.get("v_sw_max_V"))
    jobs, rows = [], []
    for p in spec["points"]:
        vals = {k: p[k] for k in ("V_in_V", "V_out_V", "I_out_A", "f_sw_Hz", "L_H")}
        why = S.check(spec["topology"], vals, spec.get("limits") or {})
        rows.append(dict(point=p["id"], values=vals, skipped=why))
        if why:
            print(f"skip {p['id']}: {why}")
            continue
        fp = out / "facts" / f"{p['id']}.json"
        fp.write_text(json.dumps(S.facts_for(ch, vals), indent=1))
        for arm, flags in ARMS.items():
            args = [sr["runner"], "search.py", str(out / "runs" / arm / p["id"]), spec["board"], "--cells", spec["cell"],
                    "--trials", str(sr["trials"]), "--batch", str(sr["batch"]), "--oversample", str(sr["oversample"]),
                    "--library", str(sr["library"]), "--library-pool", str(sr["library_pool"]),
                    "--seed", str(sr["seed"]), "--physical-ranges", "--facts", str(fp),
                    "--set-value", f"{spec['inductor_ref']}={vals['L_H'] * 1e6:.4g}uH"] + flags   # none: its
            # --library 0 comes last and wins over the shared --library N
            cmd = f"env HASLAM_STAGE_LIBRARY={shlex.quote(spec['library_dir'])} " + " ".join(shlex.quote(x) for x in args)
            jobs.append(dict(cmd=cmd, name=f"libvar-{arm}-{p['id']}"[:60], cpus=sr["batch"], mem=sr["mem"],
                             timeout=sr["timeout"], prio=sr.get("prio", 5)))
    (out / "check.json").write_text(json.dumps(dict(spec=spec, points=rows, arms=ARMS), indent=1))
    with open(out / "jobs.jsonl", "w") as fh:
        for j in jobs:
            fh.write(json.dumps(j) + "\n")
    print(f"{len(jobs)} jobs -> {out / 'jobs.jsonl'}; estimated CPU-h: {len(jobs) * sr['cpu_h_per_run']:.1f} "
          f"({sr['cpu_h_per_run']} per run)")
    return 0


def _recs(d):
    return [json.loads(line) for f in sorted(d.glob("*.trials.jsonl")) for line in open(f) if line.strip()] \
        if d.exists() else []


def _ok(r):
    return r.get("cost_W") is not None and r.get("drc_excess", 1) == 0 and (r.get("other_excess", 1) or 0) <= 0


def _origin(tid):
    if not tid or tid == "knobs":
        return "knobs"
    return "synthesized" if str(tid).startswith("synth:") else "human"


def measures(recs):
    """The pre-registered measures of one run (PLAN.md)."""
    lib = [r for r in recs if r.get("trial") == "library"]
    search = [r for r in recs if isinstance(r.get("trial"), int)]
    feas = [r for r in recs if _ok(r)]
    best = min(feas, key=lambda r: r["cost_W"]) if feas else None
    lay = (best or {}).get("library_template") or ((best or {}).get("knobs") or {}).get("layout")
    lib_ok = [r for r in lib if _ok(r)]
    curve, cur = [], None                 # best feasible cost after each judged search trial, in trial order
    for r in sorted([r for r in search if r.get("fidelity") == "full"], key=lambda r: r["trial"]):
        if _ok(r) and (cur is None or r["cost_W"] < cur):
            cur = r["cost_W"]
        curve.append(cur)
    lib_best = min(lib_ok, key=lambda r: r["cost_W"]) if lib_ok else None
    return dict(n_trials=len(recs), n_judged=sum(1 for r in recs if r.get("cost_W") is not None), n_feasible=len(feas),
                best_cost_W=best["cost_W"] if best else None, best_emission_u=(best or {}).get("emission_u"),
                best_layout=lay or ("knobs" if best else None), best_origin=_origin(lay) if best else None,
                library_best_cost_W=lib_best["cost_W"] if lib_best else None,
                library_best_template=(lib_best or {}).get("library_template"),
                library_judged=[dict(template=r.get("library_template"), origin=_origin(r.get("library_template")),
                                     cost_W=r.get("cost_W"), feasible=_ok(r)) for r in lib],
                library_quoted=[dict(template=r.get("library_template"), origin=_origin(r.get("library_template")),
                                     quote_W=r.get("quote_W")) for r in recs if r.get("trial") in ("library",
                                                                                                  "library-quote")],
                curve=curve)


def _f(x):
    return "-" if x is None else (f"{x:.4g}" if isinstance(x, float) else str(x))


def report(a):
    out = Path(a.out_dir).resolve()
    ck = json.loads((out / "check.json").read_text())
    res, lines = {}, ["# Variant library check", "", f"source: {out}", "",
                      "Measures and verdict rule as pre-registered in PLAN.md. cost_W: best feasible judged trial "
                      "(search.py constraints). lib best: best feasible judged library seed (before the search).", "",
                      "| point | arm | finished | judged | feasible | best cost_W | emission u | winner layout (origin) "
                      "| lib best cost_W | lib best template |", "|---|---|---|---|---|---|---|---|---|---|"]
    for row in ck["points"]:
        if row["skipped"]:
            continue
        p = row["point"]
        for arm in ARMS:
            d = out / a.runs / arm / p
            m = measures(_recs(d))
            m["finished"] = bool(list(d.glob("*.pareto.json"))) if d.exists() else False
            res.setdefault(p, {})[arm] = m
            lines.append(f"| {p} | {arm} | {m['finished']} | {m['n_judged']} | {m['n_feasible']} | "
                         f"{_f(m['best_cost_W'])} | {_f(m['best_emission_u'])} | {m['best_layout']} ({m['best_origin']}) "
                         f"| {_f(m['library_best_cost_W'])} | {m['library_best_template']} |")
    # pre-registered verdict (PLAN.md): per point, variant vs human and vs none on best feasible cost_W
    lines += ["", "## Verdict per point", ""]
    wins = losses = 0
    for p, arms in res.items():
        v, h, n = (arms[k]["best_cost_W"] for k in ("variant", "human", "none"))
        if None in (v, h) or not all(arms[k]["finished"] for k in ARMS):
            lines.append(f"- {p}: incomplete")
            continue
        better = v < h and (n is None or v < n)
        worse = v > h
        wins += better
        losses += worse
        lv, lh = arms["variant"]["library_best_cost_W"], arms["human"]["library_best_cost_W"]
        lines.append(f"- {p}: variant {_f(v)} vs human {_f(h)} vs none {_f(n)}: "
                     f"{'variant best' if better else ('variant worse than human' if worse else 'not best')}; "
                     f"library seeds alone: variant {_f(lv)} vs human {_f(lh)}; winner origin (variant arm) "
                     f"{arms['variant']['best_origin']}")
    k = len(res)
    verdict = ("helps" if wins >= 2 and losses == 0 else "hurts" if losses >= 2 else "undecided")
    lines += ["", f"Overall ({k} points, one seed): **{verdict}** (variant best at {wins}, worse than human-only at "
                  f"{losses})"]
    (out / "report.json").write_text(json.dumps(dict(points=res, verdict=verdict), indent=1, default=str))
    (out / "REPORT.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("plan")
    p.add_argument("check")
    p.add_argument("out_dir")
    p = sp.add_parser("report")
    p.add_argument("out_dir")
    p.add_argument("--runs", default="runs", help="the runs folder under out_dir (runs2: the rerun with yardsticks)")
    a = ap.parse_args(argv)
    return {"plan": plan, "report": report}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
