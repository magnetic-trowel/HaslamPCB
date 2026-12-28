# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""One reading of a stage's terms (PST2, docs/topics/architecture/power-stage-synthesis.md) from the evaluators, shared by the scoreboard and the P2 drivers, so every
candidate, control and human board is judged the same way.

Sources:
- haslam.excite.evaluate (full scope): per cell its hotloop row (L_loop, R_loop, overshoot), loss.loop,
  loss.loop_ac, loss.copper_ac (inductor ripple), loss.swnode (C_sw V^2 f), overshoot.peak, pickup.peak and
  supply.peak it causes (magnetic and capacitive at the fundamental and edge bands); board-level loss.copper (DC and
  switching harmonics), drop.rail, temp.junction, heat.track, cable_cm.v.
- haslam.excite.wideband (finalists): radiated:loop (the board's loop magnetic dipole at 10 m against CISPR 32 B,
  over every harmonic), and victim pickup including the switch node's voltage edge through mutual capacitance.

Observation fields (haslam.excite.observe.observation): values[0] is the typical point, values[1:] the corners;
u = value / bound per corner; reference.value the bound (None for priced losses).

Objective (PST2, lexicographic): limits are u-type terms that must stay at or below 1, or not get worse than the
reference board's where it already exceeds 1: overshoot (the switch's rating), junction temperature (part class
rating), pickup and supply noise on named victims, radiated loop emission, cable common mode. Cost: layout watts at
the typical point = the cell's loss.loop + loss.loop_ac + loss.copper_ac + loss.swnode + the board's loss.copper
(the rest of the board is identical between candidates, so its copper loss differs only by the stage) + loss.part_temp:
the cell's own parts' loss at the junction temperature their heat path gives over the same parts at ambient (a
switch's R_on(T), its inductor winding's copper; haslam.excite.heat, loss.part's scope loss_at_ambient): the watts a
layout that cools its parts worse costs. A view from an evaluator before that term has none (it adds nothing).
"""
import math

CELL_COST = ("loss.loop", "loss.loop_ac", "loss.copper_ac", "loss.swnode")
THERMAL_COST = ("loss.part_temp",)
# an overshoot's limit by the scale of its u (haslam.excite.harm.on_rating): RATING, the share of the switch's rating, else "overshoot" of a
# record from before it, the ring over the headroom to 0.85 of the rating. Two names, so that no comparison sets one against the other
RATING = "overshoot.rating"
LIMITS = (RATING, "overshoot", "temp.junction", "pickup", "supply", "radiated", "cable_cm")


def _norm(o):
    vals = [v for v in (o.get("values") or []) if v is not None]
    us = [u for u in (o.get("u") or []) if u is not None]
    return dict(id=o.get("id"), typ=vals[0] if vals else None, worst=max(vals, key=abs) if vals else None,
                u_typ=us[0] if us else None, u_worst=max(us) if us else None, us=[float(u) for u in us],
                bound=(o.get("reference") or {}).get("value"), open=bool(o.get("open")),
                implausible=o.get("implausible"), u_scale=o.get("u_scale"), scope={k: (o.get("scope") or {}).get(k) for k in (
                    "kind", "observer", "source", "from_struct", "part", "nets", "by_net", "dc_other_W", "ac_W")},
                label=(o.get("label") or "")[:90])


def _is_cell(source, cell_id):
    return source in (cell_id, f"cell:{cell_id}")


_PARTS = {}


def stage_parts(board, cell):
    """Refs of the cell's own parts: controller, switches, rectifier, inductor and its capacitors."""
    by = {fp.uuid: fp.ref for fp in board.footprints}
    us = [cell.get("controller"), cell.get("inductor"), cell.get("rectifier")]
    us += list((cell.get("switches") or {}).values())
    for k in ("caps", "input_caps", "output_caps"):
        us += list(cell.get(k) or [])
    return {by[u] for u in us if u in by}


def _cell_of(path, cell_id):
    """(stage_parts, own nets) of `cell_id` on the board at `path`, cached per (path, mtime). Own nets: the cell's
    input, output and switch nets (dict vin, vout, sw); ground is shared with the rest of the board and is not one."""
    import os
    key = (str(path), os.path.getmtime(path) if path and os.path.exists(path) else None, cell_id)
    if key not in _PARTS:
        from haslam.board.kicad_file import load
        from haslam.circuit.brief import build
        b = load(str(path))
        cell = next((s for s in build(b, facts=False).get("structures") or [] if s.get("id") == cell_id), None)
        _PARTS[key] = (stage_parts(b, cell), own_nets(cell)) if cell else (None, None)
    return _PARTS[key]


def own_nets(cell):
    """The cell's own power nets: dict(vin, vout, sw), absent ones left out."""
    d = dict(vin=cell.get("vin") or cell.get("rail"), vout=cell.get("vout"), sw=cell.get("sw"))
    return {k: v for k, v in d.items() if v}


def _parts_of(path, cell_id):
    """stage_parts of `cell_id` on the board at `path`."""
    return _cell_of(path, cell_id)[0]


def bus_volts(ev, cell_id):
    """The switched voltage the evaluation judged the cell at: dict(typ, lo, hi, source) of its ledger's V_V, None when
    the result carries no ledger. Two layouts of one circuit are comparable only at the same one: the overshoot bound
    and every loss scale with it (same_bus_volts)."""
    for p in ev.get("ledger") or []:
        if isinstance(p, dict) and p.get("name") in ("V_V", "V") and _is_cell(str(p.get("subject", "")), cell_id):
            return {k: p.get(k) for k in ("typ", "lo", "hi", "source")}
    return None


def same_bus_volts(a, b, rel=1e-6):
    """True when two views (full or compact) were judged at the same switched voltage interval; None when either
    does not say."""
    x, y = (a or {}).get("bus_V"), (b or {}).get("bus_V")
    if not x or not y:
        return None
    return all(abs((x[k] or 0.0) - (y[k] or 0.0)) <= rel * max(abs(x[k] or 0.0), abs(y[k] or 0.0), 1e-12)
               for k in ("typ", "lo", "hi"))


def full_view(ev, cell_id, parts=None, nets=None):
    """The cell's terms from a full-scope haslam.excite.evaluate result. `nets`: the cell's own nets (own_nets; default
    read from the evaluated board), for cost_split.

    temp.junction counts only the cell's own parts (`parts`, refs; default: stage_parts of the evaluated board): every
    other limit is the cell's own observation, and the hottest part elsewhere on the board (a processor, an LDO) is not
    something the stage's layout sets."""
    from haslam.excite import harm as HA
    if (parts is None or nets is None) and ev.get("board"):
        try:
            p_, n_ = _cell_of(ev["board"], cell_id)
            parts, nets = (p_ if parts is None else parts), (n_ if nets is None else nets)
        except Exception:  # noqa: BLE001 (no board to read: every junction counts, as before)
            pass
    row = next((r for r in ev.get("cells") or [] if _is_cell(r.get("source"), cell_id)), None) or {}
    v = dict(cell_row={k: row.get(k) for k in ("state", "why", "L_loop_nH", "R_loop_mohm", "overshoot_V")},
             cost_terms={}, limits={}, board={}, obs=[], nets=nets, bus_V=bus_volts(ev, cell_id))
    for o in ev.get("observations") or []:
        n = _norm(o)
        sc = n["scope"]
        own = sc.get("from_struct") == cell_id or _is_cell(sc.get("source"), cell_id)
        if n["id"] in CELL_COST and own:
            v["cost_terms"].setdefault(n["id"], []).append(n)
        elif n["id"] == "overshoot.peak" and own:
            v["limits"].setdefault(RATING if HA.on_rating(n) else "overshoot", []).append(n)
        elif n["id"] in ("pickup.peak", "supply.peak") and own and not n["implausible"]:
            v["limits"].setdefault(n["id"].split(".")[0], []).append(n)
        elif n["id"] == "temp.junction" and (parts is None or n["scope"].get("part") in parts):
            v["limits"].setdefault("temp.junction", []).append(n)
        elif n["id"] == "loss.part" and parts is not None and n["scope"].get("part") in parts:
            amb = (o.get("scope") or {}).get("loss_at_ambient")
            if not amb or n["typ"] is None:
                continue
            t = dict(n, id="loss.part_temp", typ=n["typ"] - amb[0], worst=None, label=f"{n['label'][:60]}: over ambient")
            v["cost_terms"].setdefault("loss.part_temp", []).append(t)
            v["obs"].append(t)
            continue
        elif n["id"] == "cable_cm.v" and own:
            v["limits"].setdefault("cable_cm", []).append(n)
        elif n["id"] in ("loss.copper", "drop.rail", "heat.track"):
            v["board"].setdefault(n["id"], []).append(n)
        else:
            continue
        v["obs"].append(n)
    return v


def wideband_view(res, cell_id):
    """Radiated loop emission and the cell's victim pickup (with the voltage edge) from haslam.excite.wideband."""
    out = {}
    for h in res.get("harms") or []:
        if h.get("kind") == "radiated":
            out.setdefault("radiated", []).append(dict(u_typ=h.get("u"), u_worst=h.get("u_hi"),
                                                       f_worst_MHz=h.get("f_worst_MHz")))
        elif h.get("kind") == "victim" and _is_cell(h.get("source"), cell_id):
            out.setdefault("pickup_wb", []).append(dict(u_typ=h.get("u"), u_worst=h.get("u_hi"),
                                                        observer=h.get("observer"), source=h.get("source")))
    return out


# PST2: layout switching loss = K_DEV x loss.loop (the evaluator's 1/2 L_loop I_pk^2 f_sw, the loop's energy lost once per
# cycle). Measured, the loss per nH of loop inductance is about twice that (EPC WP009/WP010: 0.4 W/nH at 20 A and 1 MHz
# against 0.2 W/nH from the formula): the loop rings at both edges and its voltage adds to the switch's overlap loss.
# The design's sourced prior is 2.0 [1.0, 2.5] per device class (docs/topics/architecture/power-stage-synthesis.md);
# 1.0, the evaluator's own number, is the low end of that interval and no source's value. One GaN slope at 20 A stands
# behind it: K_DEV_RANGE is carried (cost_range) so a choice that turns on it is seen, and M4's measurements replace it.
K_DEV = 2.0
K_DEV_RANGE = (1.0, 2.5)


def cost_W(view, k_dev=None):
    """Layout watts at the typical point under `k_dev` (default K_DEV); None when the cell is open or a term is
    missing. A compact view (as stored by the scoreboard) is priced from its stored terms; one without terms, or of
    an open cell, as stored."""
    if "limit_u" in view and "obs" not in view:      # a compact view
        if view.get("cost_W") is None or not view.get("cost_terms"):
            return view.get("cost_W")
        # its stored terms priced under the K_DEV asked (a row stored under another K_DEV is not read as stored: the
        # yardstick and every candidate are priced alike)
        return cost_from_terms(compact_terms(view), k_dev)
    if (view.get("cell_row") or {}).get("state") not in (None, "ok"):
        return None
    k_dev = K_DEV if k_dev is None else k_dev
    tot = 0.0
    for t in CELL_COST + THERMAL_COST:
        for n in view["cost_terms"].get(t) or []:
            if n["open"] or n["typ"] is None:
                return None
            tot += n["typ"] * (k_dev if t == "loss.loop" else 1.0)
    for n in view["board"].get("loss.copper") or []:
        if n["typ"] is not None:
            tot += n["typ"]
    return tot


def cost_range(view):
    """dict(lo, typ, hi): cost_W at the ends of K_DEV_RANGE and at K_DEV (None each when the cell is open)."""
    return dict(lo=cost_W(view, K_DEV_RANGE[0]), typ=cost_W(view, K_DEV), hi=cost_W(view, K_DEV_RANGE[1]))


def term_sums(view):
    """{term: W at the typical point} of a full view: the cell's cost terms and the board's loss.copper, as a trial
    record stores them (cost_from_terms re-prices them under another K_DEV without a new evaluation)."""
    out = {t: sum(n["typ"] or 0.0 for n in ns) for t, ns in view["cost_terms"].items()}
    out["loss.copper"] = sum(n["typ"] or 0.0 for n in view["board"].get("loss.copper") or [])
    return out


def compact_terms(cell):
    """term_sums of a compact scoreboard cell (cost_terms {term: [W]}, board_terms {loss.copper: [{typ}]})."""
    out = {t: sum(x or 0.0 for x in xs) for t, xs in (cell.get("cost_terms") or {}).items()}
    out["loss.copper"] = sum((n.get("typ") or 0.0) for n in (cell.get("board_terms") or {}).get("loss.copper") or [])
    return out


def cost_from_terms(terms, k_dev=None):
    """cost_W from stored term sums (term_sums, compact_terms) under `k_dev`: the same sum as cost_W for a closed cell."""
    k_dev = K_DEV if k_dev is None else k_dev
    return sum((v or 0.0) * (k_dev if t == "loss.loop" else 1.0) for t, v in terms.items()
               if t in CELL_COST + THERMAL_COST + ("loss.copper",))


def cost_split(view, k_dev=None):
    """cost_W in three parts (W at the typical point), so a stage's quality reads apart from the board's routing:

    - stage_W: the cell's own loss terms (CELL_COST, loss.loop x K_DEV) and its parts' temperature loss (THERMAL_COST);
    - feed_W: the board's DC copper loss in copper of the cell's own nets (input, output, switch node: own_nets),
      wherever on the board that copper is: the stage's own pours and the paths that feed it and carry its output;
    - rest_W: the board's remaining loss.copper (ground, which every circuit shares, every other net, via barrels and
      the switching harmonics' copper loss);
    - total_W = cost_W.

    feed_W and rest_W are None when the evaluator gave no breakdown by net (an evaluation from before it, or a
    compact view): total_W and stage_W stand. All None when the cell is open."""
    total = cost_W(view, k_dev)
    out = dict(stage_W=None, feed_W=None, rest_W=None, total_W=total, feed_by_net=None)
    if total is None or "obs" not in view:
        return out
    k = K_DEV if k_dev is None else k_dev
    out["stage_W"] = sum((n["typ"] or 0.0) * (k if t == "loss.loop" else 1.0)
                         for t in CELL_COST + THERMAL_COST for n in view["cost_terms"].get(t) or [])
    cu = view["board"].get("loss.copper") or []
    copper = sum(n["typ"] or 0.0 for n in cu)
    sc = cu[0]["scope"] if cu else {}
    by, nets = sc.get("by_net"), view.get("nets")
    if not cu:
        out.update(feed_W=0.0, rest_W=0.0, feed_by_net={})
    elif by is not None and nets:
        # shares of the typical point's loss as the evaluator split it (a temperature correction applied to the
        # observation afterwards scales every share alike)
        whole = sum(by.values()) + (sc.get("dc_other_W") or 0.0) + (sc.get("ac_W") or 0.0)
        f = {r: (copper * by.get(n, 0.0) / whole if whole > 0 else 0.0) for r, n in nets.items()}
        out.update(feed_by_net=f, feed_W=sum(f.values()), rest_W=copper - sum(f.values()))
    return out


ALONE_NOT_EVALUATED = {
    "temp.junction": "the board's copper is the stage's heat sink: a stage alone cools through its own copper only, "
                     "so its junction temperatures say nothing about the placed stage; checked on the board",
    "loss.part_temp": "the parts' loss over ambient follows from those junction temperatures",
    "loss.copper (temperature)": "the stage's DC copper loss is taken at ambient copper temperature",
    "pickup, supply, cable_cm of parts that are not stage members": "the victims are not on the board",
    "feed and load copper": "the paths to the source and the loads belong to the board",
}


def alone_view(view):
    """The view of a stage judged alone (haslam.stage.alone): what a board-less evaluation cannot know is taken out
    and named in view["not_evaluated"] (ALONE_NOT_EVALUATED), never left in as a number:

    - temp.junction is no limit and loss.part_temp no cost;
    - the board's loss.copper is the stage's own DC conduction loss, at ambient copper temperature (the evaluator's
      split by net plus the via and bridge share: the solve before its temperature correction); the switching
      harmonics' share stays.
    Everything else (the cell's loss terms, overshoot, and the pickup and supply observers on the stage's own pins) is
    the evaluator's. Returns a new view; cost_W, limit_u and cost_split read it as any other."""
    import copy
    v = copy.deepcopy(view)
    v["limits"].pop("temp.junction", None)
    v["cost_terms"].pop("loss.part_temp", None)
    for n in v["board"].get("loss.copper") or []:
        sc = n["scope"]
        if sc.get("by_net") is not None:
            n["typ"] = sum(sc["by_net"].values()) + (sc.get("dc_other_W") or 0.0) + (sc.get("ac_W") or 0.0)
            n["worst"] = None
    v["obs"] = [o for o in v["obs"] if o.get("id") not in ("temp.junction", "loss.part_temp")]
    v["not_evaluated"] = dict(ALONE_NOT_EVALUATED)
    return v


def exceeded(view, tol=1e-6):
    """[dict(limit, u, by)] of the limits above 1, worst first (`by` = u - 1): what a stage that cannot meet its
    limits is returned with."""
    out = [dict(limit=k, u=round(float(u), 4), by=round(float(u) - 1.0, 4)) for k, u in limit_u(view).items() if u > 1 + tol]
    return sorted(out, key=lambda d: -d["u"])


def limit_phi(limit, u):
    """The evaluator's price (haslam.excite.harm.price) of a stage limit at u."""
    from haslam.excite import harm as HA
    return HA.price("overshoot", u) if limit == RATING else HA.phi(u)


def graded(view, limits=None):
    """Each limit of the cell read as a graded cost, not a pass/fail line: {limit: dict(u_typ, u_worst, price, over,
    excess)} and the cell's whole price under "_total".

    The price is the evaluator's own (haslam.excite.harm.price): phi(u) = u up to the bound, u + 4 (u - 1)^2 beyond it; an overshoot's u is the
    share of the switch's rating, and it costs nothing up to it, phi(u) - 1 beyond
    (continuous in value and slope at 1: u = 1.05 costs a little more than 0.95, not categorically more), summed over
    the limit's observations at each operating corner, and over the corners the mean of the worst fifth
    (harm.robust, CVaR 20 %): how much of the corner distribution lies above the bound, and by how much, is in the
    number. over = the share of corners with any observation above 1; excess = the mean of max(u - 1, 0) over the
    corners (worst observation per corner). "_total" is the same CVaR of the per-corner sum over all `limits`
    (default every limit of the view): the evaluator's total restricted to this cell.

    The price is in units of u, every observation weighted alike: no rate to watts exists without a board's intent
    (haslam.intent.objective prices u only where an intent gives a rate), so it stays an objective of its own.
    Physical costs a limit already has are in cost_W, not here: junction temperature through R_on(T) and DCR(T)
    (loss.part_temp), the loop's energy through loss.loop. The price sums limits at equal weight per unit of u: it is
    a reported number, never the decision (tools/research/power/front.py keeps each limit's u as its own objective;
    u_cvar20 here is that per-limit value). A compact view (worst u per limit only) is graded at that
    worst corner: phi(u_worst), a pessimistic stand-in, marked basis "worst corner"."""
    from haslam.excite import harm as HA
    out = {}
    if "obs" not in view:                                   # compact: one worst u per limit
        lu = {k: v for k, v in (view.get("limit_u") or {}).items() if limits is None or k in limits}
        for k, u in lu.items():
            out[k] = dict(u_typ=None, u_worst=u, price=limit_phi(k, u), over=None, excess=max(u - 1.0, 0.0),
                          basis="worst corner")
        out["_total"] = dict(price=sum(v["price"] for v in out.values()), basis="worst corner")
        return out
    per_corner = None
    for k, ns in (view.get("limits") or {}).items():
        if limits is not None and k not in limits:
            continue
        us = [n["us"] for n in ns if n.get("us")]
        if not us:
            continue
        nc = min(len(u) for u in us)
        tot = [sum(limit_phi(k, u[c]) for u in us) for c in range(nc)]
        top = [max(u[c] for u in us) for c in range(nc)]
        out[k] = dict(u_typ=top[0], u_worst=max(top), u_cvar20=HA.robust(top)[0], price=HA.robust(tot)[0],
                      over=sum(1 for x in top if x > 1.0) / nc, excess=sum(max(x - 1.0, 0.0) for x in top) / nc,
                      basis="CVaR 20 % of phi(u) over the corners")
        per_corner = tot if per_corner is None else [a + b for a, b in zip(per_corner, tot)]
    out["_total"] = dict(price=HA.robust(per_corner)[0] if per_corner else 0.0,
                         basis="CVaR 20 % over the corners of the sum of phi(u)")
    return out


def overshoot_exchange_W(v_edge, bound, V, I_off, f_sw, t_i):
    """Watts it costs to bring an edge overshoot back to its bound by the one mitigation the evaluator's own model
    has: a slower edge. The evaluator's overshoot is V_f + L_loop I_off / t_i (haslam.excite.harm.peak: a
    fundamental term and an L di/dt edge term; it has no ring: no C_oss, no damping). At fixed layout the edge term
    falls as 1 / t_i, so reaching `bound` from `v_edge` needs t_i' = t_i v_edge / bound, and a hard-switched edge
    dissipates 1/2 V I t f while voltage and current overlap:

        dP = 1/2 V I_off f_sw t_i (v_edge / bound - 1)      for v_edge > bound, else 0

    0 inside the bound: margin beyond a rating's derating has no physical price (how much margin is enough is a
    policy, its own axis). Every input is the cell's own (ledger V, I, f_sw, t_i). What this is not: the price of an
    RC snubber (about C_snub V^2 f_sw with C_snub a few C_oss), which needs the ring the evaluator does not model."""
    if not (v_edge and bound and v_edge > bound):
        return 0.0
    return 0.5 * abs(V) * I_off * f_sw * t_i * (v_edge / bound - 1.0)


def limit_price(view, limits=None):
    """graded(view)["_total"]["price"]: the cell's limits as one graded number (u units, lower is better)."""
    return graded(view, limits)["_total"]["price"]


def limit_u(view):
    """{limit: worst u over its observations} (wideband pickup folds into pickup)."""
    if "limit_u" in view and "obs" not in view:
        return dict(view["limit_u"] or {})
    out = {}
    for k, ns in (view.get("limits") or {}).items():
        us = [n["u_worst"] for n in ns if n.get("u_worst") is not None]
        if us:
            out[k] = max(us)
    for k, ns in (view.get("wideband") or {}).items():
        us = [n["u_worst"] for n in ns if n.get("u_worst") is not None]
        if us:
            kk = "pickup" if k == "pickup_wb" else k
            out[kk] = max(out.get(kk, 0.0), max(us))
    return out


def margin_dB(u):
    return None if not u or u <= 0 else round(-20 * math.log10(u), 2)


def eligible(view, ref_view, tol=1e-6):
    """True when no limit is above max(1, the reference board's u) (PST2's limits tier); the breaches as a list."""
    a, r = limit_u(view), limit_u(ref_view)
    bad = []
    for k, u in a.items():
        cap = max(1.0, r.get(k, 0.0))
        if u > cap + tol:
            bad.append(dict(limit=k, u=round(u, 4), cap=round(cap, 4)))
    return not bad, bad


def choose(cands, ref_view):
    """The eligible candidate with the lowest cost_W (None if none): cands = [(name, view)]."""
    best = None
    for name, v in cands:
        ok, _ = eligible(v, ref_view)
        c = cost_W(v)
        if ok and c is not None and (best is None or c < best[1]):
            best = (name, c)
    return best
