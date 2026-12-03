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
reference board's where it already exceeds 1: overshoot (0.85 V_abs line), junction temperature (part class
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
LIMITS = ("overshoot", "temp.junction", "pickup", "supply", "radiated", "cable_cm")


def _norm(o):
    vals = [v for v in (o.get("values") or []) if v is not None]
    us = [u for u in (o.get("u") or []) if u is not None]
    return dict(id=o.get("id"), typ=vals[0] if vals else None, worst=max(vals, key=abs) if vals else None,
                u_typ=us[0] if us else None, u_worst=max(us) if us else None,
                bound=(o.get("reference") or {}).get("value"), open=bool(o.get("open")),
                implausible=o.get("implausible"), scope={k: (o.get("scope") or {}).get(k) for k in (
                    "kind", "observer", "source", "from_struct", "part", "nets")}, label=(o.get("label") or "")[:90])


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


def _parts_of(path, cell_id):
    """stage_parts of `cell_id` on the board at `path`, cached per (path, mtime)."""
    import os
    key = (str(path), os.path.getmtime(path) if path and os.path.exists(path) else None, cell_id)
    if key not in _PARTS:
        from haslam.board.kicad_file import load
        from haslam.circuit.brief import build
        b = load(str(path))
        cell = next((s for s in build(b, facts=False).get("structures") or [] if s.get("id") == cell_id), None)
        _PARTS[key] = stage_parts(b, cell) if cell else None
    return _PARTS[key]


def full_view(ev, cell_id, parts=None):
    """The cell's terms from a full-scope haslam.excite.evaluate result.

    temp.junction counts only the cell's own parts (`parts`, refs; default: stage_parts of the evaluated board): every
    other limit is the cell's own observation, and the hottest part elsewhere on the board (a processor, an LDO) is not
    something the stage's layout sets."""
    if parts is None and ev.get("board"):
        try:
            parts = _parts_of(ev["board"], cell_id)
        except Exception:  # noqa: BLE001 (no board to read: every junction counts, as before)
            parts = None
    row = next((r for r in ev.get("cells") or [] if _is_cell(r.get("source"), cell_id)), None) or {}
    v = dict(cell_row={k: row.get(k) for k in ("state", "why", "L_loop_nH", "R_loop_mohm", "overshoot_V")},
             cost_terms={}, limits={}, board={}, obs=[])
    for o in ev.get("observations") or []:
        n = _norm(o)
        sc = n["scope"]
        own = sc.get("from_struct") == cell_id or _is_cell(sc.get("source"), cell_id)
        if n["id"] in CELL_COST and own:
            v["cost_terms"].setdefault(n["id"], []).append(n)
        elif n["id"] == "overshoot.peak" and own:
            v["limits"].setdefault("overshoot", []).append(n)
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


K_DEV = 1.0   # PST2: layout switching loss = K_DEV x loss.loop (1/2 L I^2 f); EPC WP009/WP010 measured ~2x (0.4 W/nH
#               at 20 A, 1 MHz), prior 2.0 [1.0, 2.5] per device class; 1.0 keeps the evaluator's own number (default)


def cost_W(view, k_dev=None):
    """Layout watts at the typical point; None when the cell is open or a term is missing. A compact view (as
    stored by the scoreboard, with cost_W and limit_u already computed) is read as stored."""
    if "cost_terms" in view and isinstance(next(iter(view["cost_terms"].values()), None), list) and \
            "limit_u" in view and "obs" not in view:
        return view.get("cost_W")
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
