# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Re-judge a stored stage search (search.py outputs) with the evaluator this script runs from, and rebuild its
feasible sets and Pareto fronts.

    rejudge.py facts  FACTS_DIR SEARCH_DIR BOARD... [--fallback DIR]
    rejudge.py judge  OUT_DIR SEARCH_DIR BOARD --facts FACTS_DIR/BOARD.facts.json [--cells ID] [--batch 2]
                      [--only front|all] [--limit N]
    rejudge.py report OUT_DIR SEARCH_DIR --human OLD_HUMAN_DIR --human-new NEW_HUMAN_DIR [--k-dev 1,2,2.5]
                      [--k-before 1.0]

judge: every fully judged search trial of SEARCH_DIR/<board>.<cell>.trials.jsonl whose board is still stored is
evaluated again (KiCad DRC of the stored board with the corpus board's project rules, then haslam.excite.evaluate
with --facts: the facts and operating point the search itself recorded, `rejudge.py facts`). One
line per trial in OUT_DIR/<board>.<cell>.trials.jsonl: the stored record with cost_W, terms, limit_u, limits,
cell_row replaced and the stored judgement kept under "old". Geometry-only fields (DRC excess, resources) are the
stored ones: the evaluator does not make them. Library reference trials ("library", judged as reference only in an
unseeded search) are not re-judged. --only front: only the trials no other trial dominated on the stored objectives
with the pickup limit left out of the margin (a compute bound for boards whose evaluation is expensive; the report
says which trials were not re-judged).

report: pure arithmetic on the stored and re-judged records and the yardsticks (stage_scoreboard.py --arm human rows,
old and new): per cell the feasible count, the Pareto set, the binding limit and the best feasible watts against the
yardstick, before and after (both at --k-before); and the same Pareto pick under each --k-dev
(terms.cost_from_terms). Markdown on stdout, OUT_DIR/report.json beside it.

    rejudge.py reprice OUT_DIR SEARCH_DIR [--k-dev K]

reprice: a search's Pareto files under another K_DEV (default the current haslam.stage.terms.K_DEV), from the
trials' stored terms; trial boards are linked beside them so the output is a search directory.
"""
import argparse
import json
import os
import shutil
import sys
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

CORPUS = Path(os.environ.get("HASLAM_CORPUS", Path.home() / "haslam-boards"))


def stored_trials(path):
    """The search's own fully judged trials (integer trial number, a cost, a board)."""
    out = []
    for line in open(path):
        r = json.loads(line)
        if isinstance(r.get("trial"), int) and r.get("fidelity") == "full" and r.get("cost_W") is not None \
                and r.get("board"):
            out.append(r)
    return out


def old_feasible(r):
    return r.get("drc_excess", 1) == 0 and (r.get("other_excess") or 0.0) <= 0


def front_without_pickup(rows, ref_u, objectives):
    """Trial numbers no other trial dominates on the stored objectives, the margin taken without the pickup limit
    (the limit whose criterion changed): the trials that can be feasible and non-dominated once pickup is re-read."""
    import search as S
    pts, keep = [], []
    for r in rows:
        if r.get("drc_excess", 1) != 0:
            continue
        u = r.get("limit_u") or {}
        got = dict(watts=r["cost_W"], emission=r.get("emission_u", 0.0),
                   resources=(r.get("resources") or {}).get("objective_mm2", S.FAILED["resources"]),
                   margin=S.margin_u(u, ref_u, keys=("overshoot.rating", "overshoot", "temp.junction")))
        pts.append(tuple(got[o] for o in objectives))
        keep.append(r["trial"])
    return {keep[i] for i in S.nondominated(pts)}


def judge_one(args):
    rec, board_id, cell_id, facts, work = args
    from haslam.excite.evaluate import evaluate
    from haslam.stage import terms as T
    import search as S
    from p2_stage import drc_counts, set_project
    t0 = time.time()
    out = dict(rec)
    out["old"] = {k: rec.get(k) for k in ("cost_W", "terms", "limit_u", "cell_row", "emission_u", "other_excess",
                                           "margin_u", "constraints", "judge_s")}
    for k in ("cost_W", "terms", "limit_u", "cell_row", "emission_u", "other_excess", "margin_u", "constraints",
              "judge_error"):
        out.pop(k, None)
    try:
        set_project(board_id)
        work = Path(work)
        work.mkdir(parents=True, exist_ok=True)
        bp = work / "cand.kicad_pcb"
        shutil.copy2(rec["board"], bp)
        d = drc_counts(bp, work / "cand.drc.json")
        out["drc_now"] = dict(unconnected=d["unconnected"], errors=d["errors"])
        ev = evaluate(str(bp), drc=str(work / "cand.drc.json"), log=lambda *a: None,
                      **({"intent": facts} if facts else {}))
        v = T.full_view(ev, cell_id)
        out["cost_W"] = T.cost_W(v)
        out["limit_u"] = T.limit_u(v)
        out["cell_row"] = v["cell_row"]
        out["terms"] = T.term_sums(v)
        out["split_W"] = T.cost_split(v)
        out["bus_V"] = v.get("bus_V")
        out["limits"] = {k: [dict(u=n["u_worst"], typ=n["typ"], label=n["label"], scope=n["scope"]) for n in ns]
                         for k, ns in v["limits"].items()}
        out["emission_u"] = max([out["limit_u"].get(k, 0.0) for k in S.EMISSION] + [0.0])
        out["evaluator_notes"] = (ev.get("notes") or [])[:12]
        out["fidelity"] = "full"
    except Exception as e:  # noqa: BLE001 (one trial's failure is recorded, the rest go on)
        import traceback
        out["judge_error"] = f"{type(e).__name__}: {e}"[:300]
        out["tb"] = traceback.format_exc()[-800:]
    out["judge_s"] = round(time.time() - t0, 1)
    out["rejudged"] = True
    shutil.rmtree(work, ignore_errors=True)
    return out


def judge(a):
    import search as S
    from haslam.board.kicad_file import load
    from haslam.circuit.brief import build
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    tmp = Path(os.environ.get("HASLAMQ_SCRATCH") or tempfile.mkdtemp())
    src = CORPUS / "boards" / a.board / "board.kicad_pcb"
    b = load(str(src))
    cells = [s for s in build(b, facts=False).get("structures") or [] if s.get("kind") == "commutation_cell"]
    from haslam.intent.facts import facts_of
    # the search's own facts and operating point (stored), plus this checkout's datasheet thermal facts for keys they
    # do not state: the same call as stage_scoreboard.py --facts F --thermal-facts makes for the yardstick
    facts = S.evaluator_facts(src, b, cells, base=facts_of(json.loads(Path(a.facts).read_text())))
    want = set(a.cells.split(",")) if a.cells else None
    for cell in cells:
        if want and cell["id"] not in want:
            continue
        tag = f"{a.board}.{cell['id'].replace(':', '_')}"
        tp = Path(a.search_dir) / f"{tag}.trials.jsonl"
        if not tp.exists():
            continue
        rows = stored_trials(tp)
        rows = [r for r in rows if os.path.exists(r["board"])]
        pj = Path(a.search_dir) / f"{tag}.pareto.json"
        par = json.loads(pj.read_text()) if pj.exists() else {}
        meta = dict(board=a.board, cell=cell["id"], stored=len(rows), only=a.only,
                    facts=a.facts, operating_point_stored=par.get("operating_point"),
                    operating_point_now=__import__("haslam.stage.cells", fromlist=["x"])._operating_point(b, cell, facts))
        if a.only == "front":
            keep = front_without_pickup(rows, (par.get("yardstick") or {}).get("limit_u") or {},
                                        par.get("objectives") or list(BINARY))
            meta["not_rejudged"] = sorted(r["trial"] for r in rows if r["trial"] not in keep)
            rows = [r for r in rows if r["trial"] in keep]
        if a.limit:
            meta["not_rejudged"] = sorted(set(meta.get("not_rejudged") or []) | {r["trial"] for r in rows[a.limit:]})
            rows = rows[:a.limit]
        op = out / f"{tag}.trials.jsonl"
        done = set()
        if op.exists():
            done = {json.loads(l)["trial"] for l in open(op) if '"judge_error"' not in l}
        (out / f"{tag}.rejudge.json").write_text(json.dumps(meta, indent=1, default=str))
        jobs = [(r, a.board, cell["id"], facts, str(tmp / f"{tag}.t{r['trial']}")) for r in rows
                if r["trial"] not in done]
        with ProcessPoolExecutor(max_workers=a.batch) as pool:
            for rec in pool.map(judge_one, jobs):
                with open(op, "a") as fh:
                    fh.write(json.dumps(rec, default=str) + "\n")
    return 0


def stored_facts(search_dir, board, fallback_dir=None):
    """The facts a stored search judged `board` with, as one haslam.intent facts dict: the facts its Pareto files
    record (the cells' datasheet thermal facts) plus each cell's operating point as it was resolved then
    (cells.<id>.I_out_A, V_in_V, V_out_V, f_sw_Hz from the stored operating_point), so an evaluator whose default
    loads differ still judges the same operating point. A board with no Pareto file (a search that did not
    finish): fallback_dir/<board>.facts.json as it stands. (facts, source) or (None, why)."""
    out, n = {}, 0
    for pj in sorted(Path(search_dir).glob(f"{board}.*.pareto.json")):
        d = json.loads(pj.read_text())
        if d.get("board") != board:
            continue
        n += 1
        for sec, items in (d.get("facts") or {}).items():
            for k, v in items.items():
                out.setdefault(sec, {}).setdefault(k, {}).update(v) if isinstance(v, dict) else out.setdefault(sec, {}).update({k: v})
        op = d.get("operating_point") or {}
        c = out.setdefault("cells", {}).setdefault(d["cell"], {})
        for key, src in (("I_out_A", "I"), ("V_in_V", "V"), ("V_out_V", "V_out"), ("f_sw_Hz", "f")):
            if op.get(src) is not None:
                c.setdefault(key, op[src])
        c.setdefault("why", "the operating point the stored search resolved (its Pareto file's operating_point)")
    if n:
        return out, "stored search"
    fb = Path(fallback_dir) / f"{board}.facts.json" if fallback_dir else None
    if fb and fb.exists():
        d = json.loads(fb.read_text())
        return d.get("facts", d), str(fb)
    return None, "no Pareto file and no fallback facts"


def bus_volt_facts(board_path, facts):
    """`facts` plus each commutation cell's bus voltage as its rail's volts (nets.<bus>.V_V, range_V), where the
    evaluator resolves one on the board as given (its ledger's V_V from the board's rails, names and dividers; not a
    prior) and the facts do not state it. A trial board or a stage cut out of the board (haslam.stage.alone) keeps
    the same circuit but not always the evidence the voltage was read from (the source rail's parts are gone; a
    net's role follows how its copper is drawn), and the overshoot bound and the losses scale with it: stated, every
    layout of the circuit is judged at one voltage. Returns (facts, {cell id: (net, typ, lo, hi) or why not})."""
    import copy
    from haslam.board.kicad_file import load
    from haslam.circuit import brief as B
    from haslam.excite import models as M
    from haslam.excite import sources as SR
    from haslam.excite.beliefs import board_facts
    from haslam.excite.evaluate import ledger_for
    f = copy.deepcopy(facts or {})
    b = load(str(board_path))
    intent = board_facts(f, str(board_path))
    br = B.build(b, facts=intent or None)
    bd = M.build(b, br)
    srcs = SR.add_all(bd, br, intent=intent)
    P, _ = ledger_for(bd, br, srcs, intent)
    st = {s["id"]: s for s in br.get("structures") or [] if s.get("kind") == "commutation_cell"}
    said = {}
    for s in srcs:
        cid = s.meta.get("cell") if s.kind == "cell" else None
        if cid not in st:
            continue
        c = st[cid]
        bus = c.get("rail") if c.get("class") in ("buck", "half_bridge") else c.get("vout") or c.get("rail")
        v = P[s.name].get("V")
        if v is None or v.source == "prior" or not bus:
            said[cid] = "no voltage resolved on the board (a prior)"
            continue
        d = f.setdefault("nets", {}).setdefault(bus, {})
        if "V_V" in d:
            said[cid] = "stated already"
            continue
        d.update(V_V=v.typ, range_V=[v.lo, v.hi])
        d.setdefault("why", f"bus of {cid}: the voltage the evaluator resolves on the board as given ({v.basis}), "
                            f"stated so every layout of this circuit is judged at it")
        said[cid] = (bus, v.typ, v.lo, v.hi)
    return f, said


def facts_cmd(a):
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    for board in a.boards:
        f, src = stored_facts(a.search_dir, board, a.fallback)
        if f is not None and a.bus_volts:
            f, said = bus_volt_facts(CORPUS / "boards" / board / "board.kicad_pcb", f)
            src = f"{src}; bus volts {said}"
        print(board, "<-", src)
        if f is not None:
            (out / f"{board}.facts.json").write_text(json.dumps(f, indent=1))
    return 0


# ---- report (arithmetic only) ----

def _human(dirs, board, cell):
    for d in dirs if isinstance(dirs, (list, tuple)) else [dirs]:
        p = Path(d) / f"{board}.human.jsonl"
        if p.exists():
            for line in open(p):
                r = json.loads(line)
                if r.get("arm") == "human" and "error" not in r and cell in (r.get("cells") or {}):
                    return r["cells"][cell]
    return None


BINARY = ("watts", "emission", "resources", "margin")       # the stored searches' objectives (limits as a gate)
GRADED = ("watts", "emission", "resources", "limits")       # limits as a graded objective, no gate


def price_worst(u):
    """The graded price of a record that kept one worst u per limit: sum of phi(u_worst) over overshoot, pickup and
    junction temperature (terms.graded on a compact row; exact CVaR 20 % needs u at every corner)."""
    import search as S
    from haslam.stage import terms as T
    return T.graded(dict(limit_u=u or {}), S.OTHER)["_total"]["price"]


def cell_table(rows, yard, objectives, tol, k_dev=None, human_cap=True, graded=False):
    """Feasible set, Pareto set, binding limits and the lowest feasible watts of judged trial records against the
    yardstick view `yard` (compact scoreboard cell). human_cap False: limits capped at 1 (no yardstick term).
    graded: no limit is a gate (every DRC-clean trial is in), and the "limits" objective is price_worst."""
    import search as S
    from haslam.stage import terms as T
    ref_u = dict((yard or {}).get("limit_u") or {}) if human_cap else {}
    feas, bind = [], {}
    for r in rows:
        u = r.get("limit_u") or {}
        r["_watts"] = r["cost_W"] if k_dev is None else T.cost_from_terms(r.get("terms") or {}, k_dev)
        r["_margin"] = S.margin_u(u, ref_u)
        r["_excess"] = S._limits_ok(u, ref_u, S.OTHER, tol)
        b = max(S.OTHER, key=lambda k: (u.get(k) or 0.0) / max(1.0, ref_u.get(k, 0.0)))
        r["_bind"] = b if u.get(b) else None
        bind[r["_bind"]] = bind.get(r["_bind"], 0) + 1
        r["_price"] = r["limit_price"] if r.get("limit_price") is not None else price_worst(u)
        if r.get("drc_excess", 1) == 0 and (graded or r["_excess"] <= 0) and r["_watts"] is not None:
            feas.append(r)
    pts = []
    for r in feas:
        got = dict(watts=r["_watts"], emission=r.get("emission_u", 0.0), margin=r["_margin"], limits=r["_price"],
                   resources=(r.get("resources") or {}).get("objective_mm2", S.FAILED["resources"]))
        pts.append(tuple(got[o] for o in objectives))
    par = [feas[i] for i in S.nondominated(pts)]
    best = min(feas, key=lambda r: r["_watts"]) if feas else None
    yw = None
    if yard:
        yw = yard.get("cost_W") if k_dev is None else T.cost_from_terms(T.compact_terms(yard), k_dev)
    return dict(judged=len(rows), feasible=len(feas), pareto=sorted(r["trial"] for r in par), binding=bind,
                human_price=price_worst((yard or {}).get("limit_u")) if yard else None,
                best_trial=best and best["trial"], best_W=best and best["_watts"], human_W=yw,
                ratio=(best["_watts"] / yw) if best and yw else None,
                infeasible_by={k: sum(1 for r in rows if r.get("drc_excess", 1) == 0 and r["_excess"] > 0
                                      and r["_bind"] == k) for k in S.OTHER},
                pareto_rows=par, feasible_rows=feas)


def exchange_rate(par_rows):
    """Watts per mm^2 of displaced routing along the feasible Pareto set: from the lowest-watts member to the next
    member using less routing room, the smallest dW / dR (integrate.exchange_rate's rule); None without one."""
    if not par_rows:
        return None
    best = min(par_rows, key=lambda r: r["_watts"])
    r0 = (best.get("resources") or {}).get("objective_mm2")
    out = None
    for r in par_rows:
        rr = (r.get("resources") or {}).get("objective_mm2")
        if r is best or rr is None or r0 is None or rr >= r0:
            continue
        lam = (r["_watts"] - best["_watts"]) / (r0 - rr)
        out = lam if out is None else min(out, lam)
    return out


def own_pin_observers(board_id, cell_id):
    """The supply observers' names at the cell's own switch or controller on the cell's own bus net (corpus board)."""
    from haslam.board.kicad_file import load
    from haslam.circuit.brief import build
    br = build(load(str(CORPUS / "boards" / board_id / "board.kicad_pcb")), facts=False)
    st = next((s for s in br.get("structures") or [] if s.get("id") == cell_id), None) or {}
    refs = {(br.get("parts") or {}).get(u, {}).get("ref") for u in [st.get("controller")] + list((st.get("switches") or {}).values()) if u}
    return {f"supply:{r}:{st.get('rail')}" for r in refs if r}


def drop_supply(rec, own):
    """rec's supply u without the observers in `own` (rec["limits"]["supply"]: label '<observer> <- <source>')."""
    obs = (rec.get("limits") or {}).get("supply")
    if not obs:
        return
    keep = [o for o in obs if o["label"].split(" <- ")[0] not in own]
    if len(keep) == len(obs):
        return
    rec["limits"]["supply"] = keep
    lu = rec.setdefault("limit_u", {})
    if keep:
        lu["supply"] = max(o["u"] for o in keep)
    else:
        lu.pop("supply", None)
    rec["emission_u"] = max([lu.get(k, 0.0) for k in ("cable_cm", "supply")] + [0.0])


def report(a):
    import search as S
    out = Path(a.out_dir)
    ks = [float(x) for x in a.k_dev.split(",") if x]
    res = []
    for mp in sorted(out.glob("*.rejudge.json")):
        meta = json.loads(mp.read_text())
        board, cell = meta["board"], meta["cell"]
        tag = mp.name[:-len(".rejudge.json")]
        old = stored_trials(Path(a.search_dir) / f"{tag}.trials.jsonl")
        new = [json.loads(l) for l in open(out / f"{tag}.trials.jsonl")] if (out / f"{tag}.trials.jsonl").exists() else []
        new = [r for r in new if r.get("cost_W") is not None]
        if a.drop_own_pin_supply:
            # the supply observer at the cell's own switch on its own bus reads the cell's own loop voltage, which the
            # overshoot observation judges (and exists only where the input net is read as a rail): left out of the
            # stored records' supply u, for trials and yardstick alike
            own = own_pin_observers(board, cell)
            for rec_ in new:
                drop_supply(rec_, own)
        pj = Path(a.search_dir) / f"{tag}.pareto.json"
        par = json.loads(pj.read_text()) if pj.exists() else {}
        objectives = par.get("objectives") or list(BINARY)
        y_old = _human(a.human, board, cell) or dict((par.get("yardstick") or {}))
        y_new = _human(a.human_new, board, cell)
        if a.drop_own_pin_supply and y_new:
            drop_supply(y_new, own_pin_observers(board, cell))
        row = dict(board=board, cell=cell, not_rejudged=meta.get("not_rejudged") or [],
                   failed=[r.get("trial") for r in (json.loads(l) for l in open(out / f"{tag}.trials.jsonl"))
                           if r.get("judge_error")] if (out / f"{tag}.trials.jsonl").exists() else [],
                   operating_point=(meta.get("operating_point_stored"), meta.get("operating_point_now")),
                   yard_old=dict(cost_W=(y_old or {}).get("cost_W"), limit_u=(y_old or {}).get("limit_u")),
                   yard_new=dict(cost_W=(y_new or {}).get("cost_W"), limit_u=(y_new or {}).get("limit_u")))
        strip = lambda t: {k: v for k, v in t.items() if not k.endswith("_rows")}   # noqa: E731
        # before and after both at the K_DEV the stored search was judged under, so the table shows the evaluator's
        # change alone; the K_DEV table below re-prices the re-judged trials
        row["before"] = strip(cell_table(old, y_old, objectives, a.tol, k_dev=a.k_before))
        t_new = cell_table(new, y_new, objectives, a.tol, k_dev=a.k_before)
        row["after"] = strip(t_new)
        row["after_cap1"] = strip(cell_table(new, y_new, objectives, a.tol, k_dev=a.k_before, human_cap=False))
        from haslam.stage import terms as T
        same = [T.same_bus_volts(r, y_new) for r in new]
        row["bus_V"] = dict(yardstick=(y_new or {}).get("bus_V"), trials_differing=sum(1 for x in same if x is False),
                            trials_unknown=sum(1 for x in same if x is None))
        tg = cell_table(new, y_new, list(GRADED), a.tol, k_dev=a.k_graded, graded=True)
        tb = cell_table(new, y_new, list(BINARY), a.tol, k_dev=a.k_graded)
        pick_b = min(tb["feasible_rows"], key=lambda r: r["_watts"]) if tb["feasible_rows"] else None
        lw = min(tg["pareto_rows"], key=lambda r: r["_watts"]) if tg["pareto_rows"] else None
        ll = min(tg["pareto_rows"], key=lambda r: r["_price"]) if tg["pareto_rows"] else None
        hw, hp = tg["human_W"], tg["human_price"]
        mem = lambda r: None if r is None else dict(trial=r["trial"], W=r["_watts"], price=r["_price"],   # noqa: E731
                                                    limit_u=r.get("limit_u"))
        row["graded"] = dict(
            k_dev=a.k_graded, basis="phi(u_worst) per limit (the records kept one worst u per limit)",
            front=tg["pareto"], legal=tg["feasible"], human=dict(W=hw, price=hp),
            binary_pick=mem(pick_b), binary_pick_on_graded_front=bool(pick_b) and pick_b["trial"] in tg["pareto"],
            lowest_watts=mem(lw), lowest_limits=mem(ll),
            front_outside_binary_feasible=[r["trial"] for r in tg["pareto_rows"]
                                           if r["trial"] not in {x["trial"] for x in tb["feasible_rows"]}],
            better_than_human_on_both=[r["trial"] for r in tg["pareto_rows"]
                                       if hw and hp is not None and r["_watts"] <= hw and r["_price"] <= hp])
        from haslam.stage import front as FR
        legal = [(f"t{r['trial']}", r) for r in new if r.get("drc_excess", 1) == 0]
        # the yardstick as a point needs its area and displaced routing too (the stored search measured them)
        y_pt = dict(y_new, resources=(par.get("yardstick") or {}).get("resources")) if y_new else None
        fr = FR.summarize(legal, yard=y_pt, k_dev=a.k_graded,
                          disagreement=y_pt if a.disagreement == "yardstick" else None)
        op = meta.get("operating_point_now") or {}

        def fix_w(rec):          # the watts a slower edge would cost to bring the worst-corner overshoot to its bound (of a record whose u
            # is the ring over that bound; a share of the rating does not say it without its corner's bus: None)
            ov, u = ((rec or {}).get("cell_row") or {}).get("overshoot_V") or {}, ((rec or {}).get("limit_u") or {}).get("overshoot")
            if not (ov.get("worst") and u and op.get("V") and op.get("I") and op.get("f") and op.get("t_i")):
                return None
            return T.overshoot_exchange_W(ov["worst"], ov["worst"] / u, op["V"], op["I"], op["f"], op["t_i"])
        byname = dict(legal)
        if fr.get("pick"):
            fr["pick"]["overshoot_fix_W"] = fix_w(byname.get(fr["pick"]["name"]))
        if fr.get("yardstick"):
            fr["yardstick"]["overshoot_fix_W"] = fix_w(y_new)
        if pick_b:
            fr["binary_pick"] = dict(name=f"t{pick_b['trial']}", on_front=any(m["name"] == f"t{pick_b['trial']}"
                                                                              for m in fr["members"]),
                                     vector=FR.clean(FR.vector(pick_b, a.k_graded)))
        row["front"] = fr
        row["k_dev"] = {}
        for k in ks:
            t = cell_table(new, y_new, objectives, a.tol, k_dev=k)
            row["k_dev"][str(k)] = dict(strip(t), exchange_W_per_mm2=exchange_rate(t["pareto_rows"]),
                                        loop_share=(lambda r: (k * (r["terms"].get("loss.loop") or 0.0)) / r["_watts"]
                                                    if r and r["_watts"] else None)(
                                            min(t["feasible_rows"], key=lambda r: r["_watts"]) if t["feasible_rows"] else None))
        res.append(row)
    (out / "report.json").write_text(json.dumps(res, indent=1, default=str))
    f = lambda x, n=3: "—" if x is None else f"{x:.{n}g}"   # noqa: E731
    from haslam.stage import front as FR_

    def pb(t):      # P(the search's best is truly lower in watts than the yardstick), the judge's noise model
        if not t.get("ratio"):
            return "—"
        return f"{t['ratio']:.3g} (P {FR_.confidence({'W.total': t['best_W']}, {'W.total': t['human_W']})['W.total']:.2f})"
    print("| board.cell | judged old/new | feasible old/new (new, cap 1) | Pareto old -> new | binding old -> new | "
          "best/human old -> new (P = probability the search's watts are truly lower, judge noise) | not re-judged |")
    print("|---|---|---|---|---|---|---|")
    for r in res:
        b, n = r["before"], r["after"]
        bb = lambda t: ", ".join(f"{k} {v}" for k, v in sorted(t["binding"].items(), key=lambda kv: -kv[1]))  # noqa: E731
        print(f"| {r['board'][:28]}.{r['cell'].split(':')[-1]} | {b['judged']}/{n['judged']} | "
              f"{b['feasible']}/{n['feasible']} ({r['after_cap1']['feasible']}) | {b['pareto']} -> {n['pareto']} | "
              f"{bb(b)} -> {bb(n)} | {pb(b)} -> {pb(n)} | {len(r['not_rejudged'])} |")
    print(f"\nGraded reading (no limit is a gate; K_DEV {a.k_graded:g}; price = sum of phi(u_worst) over overshoot, "
          f"pickup, junction temperature: a re-grade of stored worst-corner u, not CVaR 20 %):\n")
    print("| board.cell | human W, price | binary pick: t, W, price | on graded front | graded front (n; outside the "
          "binary-feasible set) | lowest watts: t, W, price | lowest price: t, W, price | better than human on both |")
    print("|---|---|---|---|---|---|---|---|")
    m_ = lambda d: "—" if not d else f"t{d['trial']}, {f(d['W'])}, {f(d['price'])}"   # noqa: E731
    for r in res:
        g = r["graded"]
        print(f"| {r['board'][:28]}.{r['cell'].split(':')[-1]} | {f(g['human']['W'])}, {f(g['human']['price'])} | "
              f"{m_(g['binary_pick'])} | {'yes' if g['binary_pick_on_graded_front'] else 'no'} | "
              f"{len(g['front'])}; {g['front_outside_binary_feasible']} | {m_(g['lowest_watts'])} | "
              f"{m_(g['lowest_limits'])} | {len(g['better_than_human_on_both'])} of {len(g['front'])} |")
    print(f"\nFull-vector fronts (front.py; K_DEV {a.k_graded:g}; every limit its own objective, u = worst corner as "
          f"stored; strict dominance on the point estimates; confidences from the judge's noise model (haslam.stage.front.NOISE); pick = reference point with each limit at "
          f"its bound):\n")
    print("| board.cell | front n / judged | added per batch (last 4) | pick (binary pick; same?) | P(pick holds vs "
          "runner-up; vs yardstick) | pick binds on | "
          "pick's limits above 1 | knee | yardstick vs front (better on) | W to fix overshoot by a slower edge: pick, "
          "yardstick |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    for r in res:
        fr = r.get("front") or {}
        if not fr.get("pick"):
            continue
        bp, y = fr.get("binary_pick") or {}, fr.get("yardstick") or {}
        ex = ", ".join(f"{k_[2:]} {v:.2g}" for k_, v in fr["pick"]["exceeds"].items()) or "none"
        if fr["pick"].get("no_candidate_inside"):
            ex += "; NO CANDIDATE INSIDE: " + ", ".join(f"{k_[2:]} (best u {v:.2g})"
                                                         for k_, v in fr["pick"]["no_candidate_inside"].items())
        print(f"| {r['board'][:28]}.{r['cell'].split(':')[-1]} | {len(fr['members'])} / {fr['judged']} | "
              f"{fr['growth_per_batch'][-4:]} | {fr['pick']['name']} ({bp.get('name', '—')}; "
              f"{'same' if bp.get('name') == fr['pick']['name'] else 'different'}) | "
              f"{f((fr['pick'].get('runner_up') or {}).get('p_pick_holds'), 2)} ({(fr['pick'].get('runner_up') or {}).get('name')}); "
              f"{f(y.get('p_pick_holds'), 2)} | {fr['pick']['binding']} | {ex} | "
              f"{(fr.get('knee') or {}).get('name', '—')} | {y.get('state', '—')} ({', '.join(y.get('best_on') or []) or 'nothing'}) | "
              f"{f(fr['pick'].get('overshoot_fix_W'))}, {f(y.get('overshoot_fix_W'))} |")
    for r in res:
        if r["bus_V"]["trials_differing"]:
            print(f"\nNOT COMPARABLE: {r['board']} {r['cell']}: {r['bus_V']['trials_differing']} trial(s) were judged at "
                  f"another bus voltage than the yardstick ({r['bus_V']['yardstick']}); state it in the facts")
    print("\nK_DEV sensitivity (re-judged trials; pick = lowest-watts feasible Pareto member):\n")
    print("| board.cell | " + " | ".join(f"k={k:g}: pick, W, best/human, loop share, W/mm2" for k in ks) + " |")
    print("|---|" + "---|" * len(ks))
    for r in res:
        cs = []
        for k in ks:
            t = r["k_dev"][str(k)]
            cs.append(f"t{t['best_trial']}, {f(t['best_W'])}, {pb(t)}, {f(t['loop_share'], 2)}, "
                      f"{f(t['exchange_W_per_mm2'])}")
        print(f"| {r['board'][:28]}.{r['cell'].split(':')[-1]} | " + " | ".join(cs) + " |")
    return 0


def reprice(par, rows, k_dev):
    """A search's Pareto file under another K_DEV and with its limits graded, from its trials' stored terms (no
    evaluation): every judged trial's watts re-priced (terms.cost_from_terms); no limit is a gate (the stored
    "margin" objective becomes "limits", terms.graded; a record that kept one worst u per limit is graded at it and
    marked); every DRC-clean judged trial is a candidate and the non-dominated set is taken again. Members keep the fields search.py writes. The search itself was steered by the
    watts of its own K_DEV: the trials it chose to judge are not re-chosen."""
    import search as S
    from haslam.stage import terms as T
    free = par.get("context") == "free"
    # limits graded, not a gate: the stored "margin" objective becomes "limits", every DRC-clean judged trial is in
    objectives = ["limits" if o == "margin" else o for o in par["objectives"]]
    old = {m["trial"]: m for m in par.get("pareto") or []}
    full = [r for r in rows if isinstance(r.get("trial"), int) and r.get("fidelity") == "full" and r.get("terms")]
    for r in full:
        r["_w"] = T.cost_from_terms(r["terms"], k_dev)
        if r.get("limit_price") is None:          # a record with one worst u per limit: graded at that corner
            g = T.graded(dict(limit_u=r.get("limit_u") or {}), S.OTHER)
            r["limit_price"] = g.pop("_total")["price"]
            r["limits_graded"] = dict(g, **{k: x for k, x in T.graded(dict(limit_u=r.get("limit_u") or {}),
                                                                       S.EMISSION).items() if k != "_total"})
            r["limit_price_basis"] = "phi(u_worst): re-graded from the stored worst-corner u, not CVaR 20 %"
        res = r.get("resources") or {}
        if free and res.get("area_taken_mm2") is None and res.get("objective_kind", "").startswith("area"):
            # a file written before the two quantities had two names: its objective_mm2 holds the area
            res["area_taken_mm2"], res["objective_mm2"], res["routing_mm2"] = res.get("objective_mm2"), None, None
    feas = [r for r in full if (r.get("constraints") or [1])[0] <= 0 and r.get("drc_excess", 0) == 0]
    vals = []
    for r in feas:
        v = dict(watts=r["_w"], emission=r.get("emission_u", 0.0), limits=r["limit_price"],
                 resources=S.study_resources(r) if S.study_resources(r) is not None else S.FAILED["resources"])
        v["area"] = v["resources"]
        vals.append(v)
    objectives = [S.FREE_OBJECTIVE.get(o, o) if free else o for o in objectives]
    keep = S.nondominated([tuple(v[o] for o in objectives) for v in vals])
    members = []
    for i in keep:
        r, v = feas[i], vals[i]
        m = dict(old.get(r["trial"]) or {}, trial=r["trial"], values=[v[o] for o in objectives],
                 objectives={o: v[o] for o in objectives}, watts=r["_w"], resources=r.get("resources"),
                 area_mm2=(r.get("resources") or {}).get("taken_mm2"), limit_u=r.get("limit_u"), board=r.get("board"),
                 bus_V=r.get("bus_V"), limit_price=r["limit_price"], limits_graded=r.get("limits_graded"),
                 limit_us=r.get("limit_us"), limit_price_basis=r.get("limit_price_basis", "CVaR 20 % of phi(u)"),
                 exceeded=r.get("exceeded") if r.get("exceeded") is not None else
                 [dict(limit=k_, u=u_, by=u_ - 1.0) for k_, u_ in (r.get("limit_u") or {}).items() if u_ > 1.0],
                 ports=r.get("ports"))
        m.setdefault("knobs", r.get("knobs"))
        m.pop("split_W", None)
        members.append(m)
    if free:
        par = dict(par, objectives=objectives, resources_objective=dict(
            name="area", unit="mm^2 of copper area the stage takes, summed over the copper layers (per layer in each "
                              "member's area_mm2). NOT haslam.stage.resources' displaced routing: objective_mm2 is "
                              "null and no exchange rate in that unit follows from this file"))
    from haslam.stage import front as FR
    par = dict(par, objectives=objectives, port_classes=S.port_classes(full), legal=len(feas),
               front=FR.summarize([(f"t{r['trial']}", r) for r in sorted(feas, key=lambda r: r["trial"])], k_dev=k_dev),
               limits=dict(reading="graded, not a gate: 'limits' = haslam.stage.terms.graded of overshoot, pickup, "
                                   "temp.junction; every member lists the limits above 1 (exceeded)",
                           graded=list(S.OTHER), emission_objective=list(S.EMISSION),
                           not_evaluated=(par.get("limits") or {}).get("not_evaluated")))
    par.pop("best_margin", None)
    par.pop("feasible", None)
    out = dict(par, pareto=members, k_dev=dict(typ=k_dev, range=list(T.K_DEV_RANGE)),
               repriced=dict(from_k_dev=(par.get("k_dev") or {}).get("typ", 1.0), to_k_dev=k_dev,
                             pareto_before=sorted(old), pareto_after=sorted(m["trial"] for m in members)))
    return out


def reprice_cmd(a):
    from haslam.stage import terms as T
    k = T.K_DEV if a.k_dev is None else a.k_dev
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    for pj in sorted(Path(a.search_dir).glob("*.pareto.json")):
        par = json.loads(pj.read_text())
        tp = pj.with_name(pj.name[:-len(".pareto.json")] + ".trials.jsonl")
        if par.get("error") or not tp.exists():
            (out / pj.name).write_text(pj.read_text())
            continue
        rows = [json.loads(l) for l in open(tp)]
        last = {r["trial"]: r for r in rows if isinstance(r.get("trial"), int)}     # a restarted job logs a trial twice
        rows = [r for r in rows if not isinstance(r.get("trial"), int)] + [last[t] for t in sorted(last)]
        if a.ports:                                   # port geometry of stored boards that have none (geometry only)
            from haslam.board.kicad_file import load
            from haslam.circuit.brief import build
            from haslam.stage import alone as AL
            for r in rows:
                if r.get("fidelity") == "full" and r.get("board") and not r.get("ports") and os.path.exists(r["board"]):
                    b = load(r["board"])
                    c = next((x for x in build(b, facts=False).get("structures") or [] if x.get("id") == par["cell"]), None)
                    if c:
                        r["ports"] = AL.port_geometry(b, c, (r.get("knobs") or {}).get("margin", 1.0))
        new = reprice(par, rows, k)
        (out / pj.name).write_text(json.dumps(new, indent=1, default=str))
        for f in list(pj.parent.glob(pj.name[:-len(".pareto.json")] + ".t*.kicad_pcb")) + [tp]:
            if not (out / f.name).exists():
                os.symlink(f, out / f.name)
        print(pj.name[:-len(".pareto.json")], "pareto", new["repriced"]["pareto_before"], "->",
              new["repriced"]["pareto_after"])
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    j = sub.add_parser("judge")
    j.add_argument("out_dir")
    j.add_argument("search_dir")
    j.add_argument("board")
    j.add_argument("--cells", default="")
    j.add_argument("--batch", type=int, default=2)
    j.add_argument("--only", default="all", choices=("all", "front"))
    j.add_argument("--limit", type=int, default=0)
    j.add_argument("--facts", required=True, help="facts JSON (rejudge.py facts): the stored search's own")
    fc = sub.add_parser("facts")
    fc.add_argument("out_dir")
    fc.add_argument("search_dir")
    fc.add_argument("boards", nargs="+")
    fc.add_argument("--fallback", default="", help="folder of <board>.facts.json for boards with no Pareto file")
    fc.add_argument("--bus-volts", action="store_true",
                    help="also state each cell's bus voltage as the evaluator resolves it on the board as given")
    r = sub.add_parser("report")
    r.add_argument("out_dir")
    r.add_argument("search_dir")
    r.add_argument("--human", required=True)
    r.add_argument("--human-new", required=True)
    r.add_argument("--tol", type=float, default=0.02)
    r.add_argument("--k-dev", default="1,2,2.5")
    r.add_argument("--k-before", type=float, default=1.0, help="K_DEV of the before/after table (the stored search's)")
    r.add_argument("--k-graded", type=float, default=2.0, help="K_DEV of the graded-reading table")
    r.add_argument("--drop-own-pin-supply", action="store_true",
                   help="leave the supply observer at each cell's own switch on its own bus out of the stored records")
    r.add_argument("--disagreement", default="", choices=("", "yardstick"),
                   help="scale the pick by a disagreement point: the yardstick (analysis only: the human layout then "
                        "sets the pick's scale)")
    rp = sub.add_parser("reprice")
    rp.add_argument("out_dir")
    rp.add_argument("search_dir")
    rp.add_argument("--k-dev", type=float, default=None, help="default: haslam.stage.terms.K_DEV")
    rp.add_argument("--ports", action="store_true", help="read each judged board's port geometry and classes")
    a = ap.parse_args(argv)
    return dict(judge=judge, report=report, facts=facts_cmd, reprice=reprice_cmd)[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
