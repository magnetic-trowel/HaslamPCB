# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Operating-point sensitivity of the PST15 stage search (search.py): the same search, judged by the same evaluator,
run for one stage at several operating points (output current, input voltage, inductor ripple requirement, switching
frequency where the chip family offers it), one factor at a time from a base point plus a few corners. It measures
how the best layout (knobs, copper) and its judged terms move with the operating goal. Research, opt-in.

    sensitivity.py plan STUDY.json OUT_DIR             facts files, operating-point table, search jobs (JSONL), CPU-h
    sensitivity.py crossjudge-jobs OUT_DIR [--top 3]   after the searches: each point's top layouts re-judged at the
                                                       other points of its sweep (one job per layout)
    sensitivity.py crossjudge OUT_DIR BOARD_PCB OP_ID SRC_OP  one cross judgement (a crossjudge job's command)
    sensitivity.py report OUT_DIR                      per chip and factor: best judged cost and terms, limit margins,
                                                       winning knobs, elasticities, cross-judged rank changes

STUDY.json (kept local: it names boards and parts) lists per chip the board and cell, the inductor's reference, the
base point and the sweep levels, each with its source (datasheet page or the stage ledger); nothing here holds a
number of its own. How a point reaches the physics: its haslam.intent facts (cells.<id>: I_out_A, V_in_V, V_out_V,
V_V the switch swing, f_sw_Hz, v_sw_max_V) go to the evaluator, the cell quote and the pose targets (search.py
--facts); the inductor value a ripple requirement or a frequency variant calls for is written on the searched copy of
the board (search.py --set-value), since the evaluator reads L from the part's value. An output-voltage ripple
requirement has no observer in the evaluator: it enters only through the inductor it sizes (ripple ratio K =
dI / I_ref, the datasheets' design equations), i.e. through dI and the turn-off current.

A point is run only when the converter can operate there by its datasheet limits (peak switch current within the
current limit, duty within D_max and above t_on_min f_sw, buck V_in above V_out); otherwise it is listed as skipped
with the reason. Duty and ripple here are the ideal (lossless) CCM values; the evaluator uses its own eta.
"""
import argparse
import json
import math
import os
import shlex
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
FACTORS = ("I_out_A", "V_in_V", "ripple", "f_sw")


def _v(x):
    """A spec value: [number, source] or a number."""
    return x[0] if isinstance(x, (list, tuple)) else x


def _src(x):
    return x[1] if isinstance(x, (list, tuple)) and len(x) > 1 else ""


def duty(top, vin, vout):
    return vout / vin if top == "buck" else 1.0 - vin / vout


def ripple_pp(top, vin, vout, L, f):
    """Inductor ripple (A p-p), ideal CCM: buck V_out (1 - D) / (L f); boost V_in D / (L f)."""
    D = duty(top, vin, vout)
    return (vout * (1 - D) if top == "buck" else vin * D) / (L * f)


def L_for_ratio(top, vin, vout, K, I_ref, f):
    """Inductance giving ripple dI = K I_ref (the datasheets' design equation: buck L = V_out (V_in - V_out) /
    (V_in K I_ref f); boost L = V_in D / (K I_ref f))."""
    D = duty(top, vin, vout)
    return (vout * (1 - D) if top == "buck" else vin * D) / (K * I_ref * f)


def check(top, op, lim):
    """None when the converter can run at op by the datasheet limits in `lim`, else the reason."""
    vin, vout, I, f, L = op["V_in_V"], op["V_out_V"], op["I_out_A"], op["f_sw_Hz"], op["L_H"]
    if top == "buck" and vin <= vout:
        return f"V_in {vin:g} V not above V_out {vout:g} V"
    if top == "boost" and vin >= vout:
        return f"V_in {vin:g} V not below V_out {vout:g} V"
    D = duty(top, vin, vout)
    dI = ripple_pp(top, vin, vout, L, f)
    I_L = I if top == "buck" else I / (1 - D)
    I_pk = I_L + dI / 2
    if lim.get("I_peak_A") and I_pk > _v(lim["I_peak_A"]):
        return f"peak switch current {I_pk:.3g} A above the current limit {_v(lim['I_peak_A']):g} A ({_src(lim['I_peak_A'])})"
    if lim.get("D_max") and D > _v(lim["D_max"]):
        return f"duty {D:.3g} above D_max {_v(lim['D_max']):g} ({_src(lim['D_max'])})"
    if lim.get("t_on_min_s") and D < _v(lim["t_on_min_s"]) * f:
        return (f"duty {D:.3g} below t_on_min f_sw = {_v(lim['t_on_min_s']) * f:.3g} "
                f"({_src(lim['t_on_min_s'])})")
    for k, lo_hi in (("V_in_V", lim.get("V_in_range_V")),):
        if lo_hi and not (_v(lo_hi)[0] <= op[k] <= _v(lo_hi)[1]):
            return f"{k} {op[k]:g} outside the datasheet range {_v(lo_hi)} ({_src(lo_hi)})"
    return None


def operating_points(ch):
    """[(op_id, values, memberships [(factor, level)], sources)] for one chip of the study, deduplicated by values."""
    top = ch["topology"]
    base = {k: _v(v) for k, v in ch["base"].items()}
    srcs = {k: _src(v) for k, v in ch["base"].items()}
    pts = [("base", dict(base), [("base", None)] + [(f, None) for f in FACTORS], dict(srcs))]
    sw = ch.get("sweeps") or {}
    for f in ("I_out_A", "V_in_V"):
        if f in sw:
            for lv in sw[f]["levels"]:
                pts.append((f"{f}={lv:g}", dict(base, **{f: lv}), [(f, lv)], dict(srcs, **{f: sw[f]["source"]})))
    if "ripple" in sw:
        r = sw["ripple"]
        if "K" in r:                             # ripple ratio K = dI / I_ref -> L by the datasheet's equation
            for K in r["K"]:
                L = L_for_ratio(top, base["V_in_V"], base["V_out_V"], K, r["I_ref_A"], base["f_sw_Hz"])
                pts.append((f"K={K:g}", dict(base, L_H=L), [("ripple", K)], dict(srcs, L_H=r["source"])))
        for L in r.get("L_H") or []:             # the datasheet lists inductor values, not a ratio
            pts.append((f"L={L * 1e6:g}uH", dict(base, L_H=L), [("ripple", L)], dict(srcs, L_H=r["source"])))
    if "f_sw" in sw:
        for lv in sw["f_sw"]["levels"]:          # a frequency variant comes with its own inductor (datasheet table)
            pts.append((f"f={lv['f_sw_Hz'] / 1e6:g}MHz", dict(base, f_sw_Hz=lv["f_sw_Hz"], L_H=lv["L_H"]),
                        [("f_sw", lv["f_sw_Hz"])], dict(srcs, f_sw_Hz=sw["f_sw"]["source"], L_H=sw["f_sw"]["source"])))
    for c in ch.get("corners") or []:
        vals = dict(base, **{k: v for k, v in c.items() if k not in ("name", "K")})
        if "K" in c:
            vals["L_H"] = L_for_ratio(top, vals["V_in_V"], vals["V_out_V"], c["K"], sw["ripple"]["I_ref_A"],
                                      vals["f_sw_Hz"])
        pts.append((f"corner:{c['name']}", vals, [("corner", c["name"])], dict(srcs, corner=c.get("source", ""))))
    out, seen = [], {}
    for pid, vals, mem, s in pts:
        key = tuple(round(vals[k], 12) for k in sorted(vals))
        if key in seen:                          # the same point reached by two sweeps: one run, both memberships
            seen[key][2].extend(m for m in mem if m not in seen[key][2])
            continue
        seen[key] = [pid, vals, list(mem), s]
        out.append(seen[key])
    return [tuple(x) for x in out]


def facts_for(ch, vals):
    """haslam.intent facts for one point: the cell's operating facts (search.py --facts)."""
    top = ch["topology"]
    cell = dict(I_out_A=vals["I_out_A"], V_in_V=vals["V_in_V"], V_out_V=vals["V_out_V"], f_sw_Hz=vals["f_sw_Hz"],
                V_V=vals["V_in_V"] if top == "buck" else vals["V_out_V"],
                why="pst-sensitivity operating point (sources in ops.json)")
    if ch.get("v_sw_max_V") is not None:         # the switch's rating: one value for every point of the board
        cell["v_sw_max_V"] = _v(ch["v_sw_max_V"])
    return {"cells": {ch["cell"]: cell}}


def plan(a):
    spec = json.loads(Path(a.study).read_text())
    out = Path(a.out_dir).resolve()
    (out / "facts").mkdir(parents=True, exist_ok=True)
    (out / "runs").mkdir(exist_ok=True)
    jobs, table, cpu_h = [], [], 0.0
    S = spec["search"]
    for ch in spec["chips"]:
        top = ch["topology"]
        for pid, vals, mem, srcs in operating_points(ch):
            op_id = f"{ch['chip']}.{pid}".replace(":", "_").replace("/", "_")
            D = duty(top, vals["V_in_V"], vals["V_out_V"])
            dI = ripple_pp(top, vals["V_in_V"], vals["V_out_V"], vals["L_H"], vals["f_sw_Hz"]) \
                if 0 < D < 1 else None
            why = check(top, vals, ch.get("limits") or {})
            row = dict(op_id=op_id, chip=ch["chip"], board=ch["board"], cell=ch["cell"], topology=top,
                       values=vals, members=mem, sources=srcs, D=D, dI_A=dI, skipped=why)
            table.append(row)
            if why:
                print(f"skip {op_id}: {why}")
                continue
            fp = out / "facts" / f"{op_id}.json"
            fp.write_text(json.dumps(facts_for(ch, vals), indent=1))
            run = out / "runs" / op_id
            args = [S["runner"], "search.py", str(run), ch["board"], "--cells", ch["cell"],
                    "--trials", str(S["trials"]), "--batch", str(S["batch"]), "--oversample", str(S["oversample"]),
                    "--library", str(S["library"]), "--library-pool", str(S["library_pool"]), "--seed", str(S.get("seed", 0)),
                    "--physical-ranges", "--facts", str(fp),
                    "--set-value", f"{ch['inductor_ref']}={vals['L_H'] * 1e6:.4g}uH"]
            if ch.get("library_seed"):
                args.append("--library-seed")
            cmd = f"env HASLAM_STAGE_LIBRARY={shlex.quote(S['library_dir'])} " + " ".join(shlex.quote(x) for x in args)
            jobs.append(dict(cmd=cmd, name=f"sens-{op_id}"[:60], cpus=S["batch"], mem=ch.get("mem", S["mem"]),
                             timeout=S["timeout"], prio=S.get("prio", 5)))
            cpu_h += _v(ch["cpu_h_per_run"])
    (out / "ops.json").write_text(json.dumps(dict(study=spec, ops=table), indent=1, default=str))
    with open(out / "jobs.jsonl", "w") as fh:
        for j in jobs:
            fh.write(json.dumps(j) + "\n")
    print(f"{len(jobs)} search jobs ({sum(1 for r in table if r['skipped'])} points skipped) -> {out / 'jobs.jsonl'}")
    per = ", ".join("{} {:g}".format(c["chip"], _v(c["cpu_h_per_run"])) for c in spec["chips"])
    print(f"estimated CPU-h: {cpu_h:.1f} (per run, from each board's search history: {per})")
    return 0


# ----------------------------------------------------------------------------------------------- results
def _runs(out):
    """{op_id: (op row, [trial records], pareto dict or None)} for every point of ops.json with a trials log."""
    ops = json.loads((out / "ops.json").read_text())
    res = {}
    for row in ops["ops"]:
        if row["skipped"]:
            continue
        d = out / "runs" / row["op_id"]
        tl = sorted(d.glob("*.trials.jsonl")) if d.exists() else []
        recs = [json.loads(line) for f in tl for line in open(f) if line.strip()]
        pj = sorted(d.glob("*.pareto.json")) if d.exists() else []
        res[row["op_id"]] = (row, recs, json.loads(pj[0].read_text()) if pj else None)
    return ops, res


def _judged(recs):
    return [r for r in recs if r.get("cost_W") is not None and r.get("drc_excess", 1) == 0]


def _feasible(r):
    return (r.get("other_excess", 1) or 0) <= 0


def _knobs(r):
    k = {kk: vv for kk, vv in (r.get("knobs") or {}).items() if not kk.startswith("_")}
    k["rules"] = ",".join(sorted(r.get("rules") or {})) or "-"
    k["layout"] = r.get("library_template") or k.get("layout") or "knobs"
    return k


def _fmt(x, nd=3):
    if x is None:
        return "-"
    if isinstance(x, float):
        return f"{x:.{nd}g}"
    return str(x)


def _slope(xs, ys):
    pts = [(math.log(x), math.log(y)) for x, y in zip(xs, ys) if x and y and x > 0 and y > 0]
    if len(pts) < 2:
        return None
    mx = sum(p[0] for p in pts) / len(pts)
    my = sum(p[1] for p in pts) / len(pts)
    sxx = sum((p[0] - mx) ** 2 for p in pts)
    return None if sxx == 0 else sum((p[0] - mx) * (p[1] - my) for p in pts) / sxx


def _spearman(a, b):
    n = len(a)
    if n < 2:
        return None
    ra = {x: i for i, x in enumerate(sorted(range(n), key=lambda i: a[i]))}
    rb = {x: i for i, x in enumerate(sorted(range(n), key=lambda i: b[i]))}
    d2 = sum((ra[i] - rb[i]) ** 2 for i in range(n))
    return 1 - 6 * d2 / (n * (n * n - 1))


def report(a):
    out = Path(a.out_dir).resolve()
    ops, res = _runs(out)
    cross = {}
    for f in sorted((out / "cross").glob("*.json")) if (out / "cross").exists() else []:
        c = json.loads(f.read_text())
        cross.setdefault(c["layout"], {})[c["op_id"]] = c
    lines = ["# PST sensitivity report", "", f"source: {out}", "",
             "feasible = DRC no worse than the input board and overshoot, pickup, junction temperature u <= 1 (+tol), "
             "as search.py constrains; emission (cable CM, supply) is the search's second objective, shown as "
             "emission u. Elasticities are least-squares slopes of log(best cost_W) on log(x) over a sweep's points "
             "(base included).", ""]
    rows_json = []
    for chip in dict.fromkeys(r["chip"] for r in ops["ops"]):
        lines += [f"## {chip}", ""]
        chip_ops = [r for r in ops["ops"] if r["chip"] == chip]
        for r in chip_ops:
            if r["skipped"]:
                lines.append(f"- skipped {r['op_id']}: {r['skipped']}")
        lines += ["", "| point | V_in | I_out | f_sw MHz | L uH | dI A | staged | DRC-clean | judged | feasible | best cost_W "
                  "(feasible) | best cost_W (any) | L_loop nH | R_loop mOhm | loop | loop_ac | copper_ac | swnode | "
                  "worst limit u | emission u | winner knobs |", "|" + "---|" * 21]
        best = {}
        for r in chip_ops:
            if r["skipped"] or r["op_id"] not in res:
                continue
            _row, recs, _p = res[r["op_id"]]
            js = _judged(recs)
            fs = [x for x in js if _feasible(x)]
            b = min(fs, key=lambda x: x["cost_W"]) if fs else None
            ba = min(js, key=lambda x: x["cost_W"]) if js else None
            best[r["op_id"]] = (b, ba)
            w = b or ba
            t = _terms_from(w) if w else {}
            lu = (w or {}).get("limit_u") or {}
            worst = max(lu.items(), key=lambda kv: kv[1]) if lu else None
            v = r["values"]
            kn = _knobs(w) if w else {}
            ks = ", ".join(f"{k}={_fmt(kn[k], 2)}" for k in ("layout", "n_vias", "sw_scale", "margin", "ind_dir",
                                                              "ind_gap", "cin_gap", "rules") if k in kn)
            lines.append("| " + " | ".join([r["op_id"].split(".", 1)[1], _fmt(v["V_in_V"]), _fmt(v["I_out_A"]),
                                            _fmt(v["f_sw_Hz"] / 1e6), _fmt(v["L_H"] * 1e6), _fmt(r["dI_A"]),
                                            str(len(recs)), str(sum(1 for x in recs if x.get("drc_excess") == 0)),
                                            str(len(js)), str(len(fs)), _fmt(b and b["cost_W"]),
                                            _fmt(ba and ba["cost_W"]), _fmt(t.get("L_loop_nH")),
                                            _fmt(t.get("R_loop_mohm")), _fmt(t.get("loss.loop")),
                                            _fmt(t.get("loss.loop_ac")), _fmt(t.get("loss.copper_ac")),
                                            _fmt(t.get("loss.swnode")),
                                            f"{worst[0]} {worst[1]:.3g}" if worst else "-",
                                            _fmt((w or {}).get("emission_u")), ks]) + " |")
            rows_json.append(dict(op_id=r["op_id"], chip=chip, values=v, members=r["members"], dI_A=r["dI_A"],
                                  n=len(recs), judged=len(js), feasible=len(fs),
                                  best_feasible=None if b is None else dict(cost_W=b["cost_W"], terms=_terms_from(b),
                                                                            limit_u=b.get("limit_u"), knobs=_knobs(b)),
                                  best_any=None if ba is None else dict(cost_W=ba["cost_W"], terms=_terms_from(ba),
                                                                        limit_u=ba.get("limit_u"), knobs=_knobs(ba))))
        # elasticities per factor: d log W / d log x over the sweep's points (base included)
        lines += ["", "| factor | points | x | best cost_W (feasible or any) | elasticity dlogW/dlogx (feasible) | "
                  "elasticity (any) | per-term elasticities (any) | winner layout changes |", "|---|---|---|---|---|---|---|---|"]
        for fac in FACTORS:
            pts = [r for r in chip_ops if not r["skipped"] and r["op_id"] in best and any(m[0] == fac for m in r["members"])]
            if len(pts) < 2:
                continue
            xkey = {"I_out_A": "I_out_A", "V_in_V": "V_in_V", "ripple": "L_H", "f_sw": "f_sw_Hz"}[fac]
            pts.sort(key=lambda r: r["values"][xkey])
            xs = [r["values"][xkey] for r in pts]
            yf = [(best[r["op_id"]][0] or {}).get("cost_W") for r in pts]
            ya = [(best[r["op_id"]][1] or {}).get("cost_W") for r in pts]
            tel = []
            for term in ("loss.loop", "loss.loop_ac", "loss.copper_ac", "loss.swnode", "loss.copper", "L_loop_nH", "R_loop_mohm"):
                ys = [_terms_from(best[r["op_id"]][1]).get(term) if best[r["op_id"]][1] else None for r in pts]
                s = _slope(xs, ys)
                if s is not None:
                    tel.append(f"{term} {s:+.2f}")
            lay = [(_knobs(best[r["op_id"]][0] or best[r["op_id"]][1]) if (best[r["op_id"]][0] or best[r["op_id"]][1])
                    else {}) for r in pts]
            sig = [(k.get("layout"), k.get("ind_dir"), k.get("rules")) for k in lay if k]
            lines.append("| " + " | ".join([fac, str(len(pts)), ", ".join(_fmt(x) for x in xs),
                                            ", ".join(_fmt(y) for y in [f if f is not None else a_ for f, a_ in zip(yf, ya)]),
                                            _fmt(_slope(xs, yf)), _fmt(_slope(xs, ya)), "; ".join(tel),
                                            f"{len(set(sig))} distinct (layout, ind_dir, rules) of {len(sig)}"]) + " |")
        # cross judgement: each layout's cost at every point of its sweep; rank agreement and regret vs the optimum
        lines += ["", "Cross-judged layouts (same evaluator, each layout re-judged at the other points of its sweep):", ""]
        any_cross = False
        for fac in FACTORS:
            pts = [r["op_id"] for r in chip_ops if not r["skipped"] and any(m[0] == fac for m in r["members"])]
            lays = sorted({lay for lay, d in cross.items() if set(pts) <= set(d) and d[pts[0]]["chip"] == chip})
            if len(pts) < 2 or len(lays) < 2:
                continue
            any_cross = True
            M = {lay: [cross[lay][p].get("cost_W") for p in pts] for lay in lays}
            ok = [lay for lay in lays if all(c is not None for c in M[lay])]
            rho = [_spearman([M[l][i] for l in ok], [M[l][j] for l in ok]) for i in range(len(pts)) for j in range(i + 1, len(pts))]
            rho = [x for x in rho if x is not None]
            robust = min(ok, key=lambda l: max(M[l][i] / min(M[k][i] for k in ok) for i in range(len(pts)))) if ok else None
            regret = max(M[robust][i] / min(M[k][i] for k in ok) for i in range(len(pts))) if robust else None
            lines.append(f"- {fac}: {len(ok)} layouts x {len(pts)} points; Spearman of layout costs between points "
                         f"min {_fmt(min(rho) if rho else None)} median {_fmt(sorted(rho)[len(rho) // 2] if rho else None)}; "
                         f"most robust layout {robust} worst regret {_fmt(regret)}x the per-point best")
        if not any_cross:
            lines.append("- none yet (run crossjudge-jobs after the searches)")
        lines.append("")
    (out / "REPORT.md").write_text("\n".join(lines) + "\n")
    (out / "report.json").write_text(json.dumps(rows_json, indent=1, default=str))
    print("\n".join(lines))
    return 0


def _terms_from(r):
    """A judged trial's cost terms (search.py's `terms`: W per term at the typical point) and its loop L and R."""
    t = dict((r or {}).get("terms") or {})
    row = (r or {}).get("cell_row") or {}
    t.setdefault("L_loop_nH", row.get("L_loop_nH"))
    t.setdefault("R_loop_mohm", row.get("R_loop_mohm"))
    return t


# ----------------------------------------------------------------------------------------------- cross judgement
def crossjudge_jobs(a):
    out = Path(a.out_dir).resolve()
    ops, res = _runs(out)
    spec = ops["study"]
    (out / "cross").mkdir(exist_ok=True)
    jobs = []
    by_chip = {}
    for row in ops["ops"]:
        if not row["skipped"]:
            by_chip.setdefault(row["chip"], []).append(row)
    me = Path(__file__).resolve()
    for chip, rows in by_chip.items():
        for row in rows:
            if row["op_id"] not in res:
                continue
            js = sorted(_judged(res[row["op_id"]][1]), key=lambda x: x["cost_W"])[:a.top]
            for rk, r in enumerate(js):
                if not r.get("board") or not os.path.exists(r["board"]):
                    continue
                facs = {m[0] for m in row["members"]}
                targets = [o["op_id"] for o in rows if o["op_id"] != row["op_id"] and facs & {m[0] for m in o["members"]}]
                lay = f"{row['op_id']}#{rk}"
                for t in targets:
                    cmd = " ".join(shlex.quote(x) for x in (spec["search"]["runner"], me.name, "crossjudge", str(out),
                                                             r["board"], t, lay))
                    jobs.append(dict(cmd=cmd, name=f"xj-{lay}-{t}"[:60], cpus=1, mem=spec["search"]["mem"],
                                     timeout="6h", prio=spec["search"].get("prio", 5)))
    with open(out / "cross-jobs.jsonl", "w") as fh:
        for j in jobs:
            fh.write(json.dumps(j) + "\n")
    print(f"{len(jobs)} cross-judge jobs -> {out / 'cross-jobs.jsonl'}")
    return 0


def crossjudge(a):
    """Judge one saved layout (a search trial's board) at another operating point: the point's inductor value written on
    a copy, DRC with the board's project rules, then the same evaluator with the point's facts."""
    import shutil
    import tempfile
    sys.path.insert(0, str(HERE))
    from p2_stage import drc_counts, set_project
    from search import set_values
    from haslam.excite.evaluate import evaluate
    from haslam.intent.facts import facts_of
    from haslam.stage import terms as T
    out = Path(a.out_dir).resolve()
    ops = json.loads((out / "ops.json").read_text())
    row = next(r for r in ops["ops"] if r["op_id"] == a.op_id)
    ch = next(c for c in ops["study"]["chips"] if c["chip"] == row["chip"])
    tmp = Path(os.environ.get("HASLAMQ_SCRATCH") or tempfile.mkdtemp())
    dst = tmp / "x.kicad_pcb"
    shutil.copy2(a.board_pcb, dst)
    set_values(dst, {ch["inductor_ref"]: f"{row['values']['L_H'] * 1e6:.4g}uH"})
    set_project(row["board"])
    d = drc_counts(dst, tmp / "x.drc.json")
    facts = facts_of(json.loads((out / "facts" / f"{a.op_id}.json").read_text()))
    ev = evaluate(str(dst), drc=str(tmp / "x.drc.json"), log=lambda *x: None, intent=facts)
    v = T.full_view(ev, row["cell"])
    rec = dict(layout=a.layout, src_board=a.board_pcb, op_id=a.op_id, chip=row["chip"], cost_W=T.cost_W(v),
               limit_u=T.limit_u(v), cell_row=v["cell_row"], drc=dict(unconnected=d["unconnected"], errors=d["errors"]),
               terms={t: sum(n["typ"] or 0 for n in ns) for t, ns in v["cost_terms"].items()})
    (out / "cross").mkdir(exist_ok=True)
    (out / "cross" / f"{a.layout.replace('#', '_')}.{a.op_id}.json").write_text(json.dumps(rec, indent=1, default=str))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("plan")
    p.add_argument("study")
    p.add_argument("out_dir")
    p = sp.add_parser("report")
    p.add_argument("out_dir")
    p = sp.add_parser("crossjudge-jobs")
    p.add_argument("out_dir")
    p.add_argument("--top", type=int, default=3, help="layouts per point re-judged elsewhere (compute bound)")
    p = sp.add_parser("crossjudge")
    p.add_argument("out_dir")
    p.add_argument("board_pcb")
    p.add_argument("op_id")
    p.add_argument("layout")
    a = ap.parse_args(argv)
    return {"plan": plan, "report": report, "crossjudge": crossjudge, "crossjudge-jobs": crossjudge_jobs}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
