# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Controlled heat-path variants of one power stage, judged by the evaluator (haslam.excite.evaluate, scope "losses"),
to see whether the stage's junction temperatures and layout watts move with its heat path.

Each variant edits the loaded board in memory (its vias, KiCad's refilled pours), the parts' poses untouched:

    base            the board as it is
    no_vias         the stage-ground vias within VIA_REACH_MM of the controller's pads removed
    vias_N          those removed, then N ground vias (drill/size: VIA_DRILL/VIA_SIZE) on the controller's ground copper
                    nearest its centre (in the exposed pad where it has one)
    spread          no_vias plus top-layer ground copper over a SPREAD_MM box around the controller (other nets' copper
                    kept clear by CLEAR_MM): spreading in the top layer instead of vias
    pour_R          the ground pour on every layer other than the controller's cut to a box R mm around it
    (stored)        search candidates (--extra), as they are

Usage (from haslam/, PYTHONPATH=src, KiCad env for the refill):
    thermal_variants.py BOARD CELL_ID OUT.jsonl [--extra cand.kicad_pcb ...] [--facts ledger] [--variants a,b]
--facts ledger: the stage ledger's datasheet thermal facts (haslam.stage.ledger.thermal_facts) merged into the board's
own facts. Prints and appends one JSON record per variant.
"""
import argparse
import copy
import json
import os
import sys
import time
import uuid as U

VIA_DRILL, VIA_SIZE = 0.3, 0.6      # mm: JLCPCB's standard via (no hardware-specific stackup: JLC defaults)
VIA_REACH_MM = 1.5                  # "in or around" the controller: vias within this of its pads
SPREAD_MM = 6.0
CLEAR_MM = 0.25


def _ctrl(b, cell):
    by = {fp.uuid: fp for fp in b.footprints}
    return by.get(cell.get("controller"))


def _pads(fp, layer=None):
    from haslam.board import transform
    from haslam.place.legalize import pad_shape
    out = []
    for p in fp.pads:
        for l in [x for x in p.layers if x.endswith(".Cu")]:
            if layer is None or l == layer:
                out.append((p, l, transform.place_geom(pad_shape(p, l), fp.x, fp.y, fp.rot, fp.side)))
    return out


def _gnd_net(fp):
    """The controller's ground: the net of its largest pad when that is a ground, else its pads' ground net."""
    pads = sorted(_pads(fp), key=lambda t: -t[2].area)
    nets = [p.net for p, _, _ in pads if p.net]
    for n in nets:
        if "GND" in n.upper() or n.upper() in ("VSS", "0V"):
            return n
    return nets[0] if nets else None


def variant(b, fills, cell, name):
    """(board, fills) of variant `name` (copies; the inputs untouched)."""
    from shapely.geometry import LineString, Point, box
    from shapely.ops import unary_union
    from haslam.board.model import Via
    b = copy.deepcopy(b)
    fills = copy.deepcopy(fills)
    fp = _ctrl(b, cell)
    gnd = _gnd_net(fp)
    top = "F.Cu" if fp.side == "F" else "B.Cu"
    padu = unary_union([g for _, _, g in _pads(fp)])
    cx, cy = padu.centroid.x, padu.centroid.y
    near = padu.buffer(VIA_REACH_MM)
    if name == "base":
        return b, fills, {}
    info = {}
    if name.startswith(("no_vias", "vias_", "spread")):
        keep = [v for v in b.vias if not (v.net == gnd and near.contains(Point(v.x, v.y)))]
        info["removed_vias"] = len(b.vias) - len(keep)
        b.vias = keep
    if name.startswith("vias_"):
        n = int(name.split("_")[1])
        own = unary_union([g for p, l, g in _pads(fp, top) if p.net == gnd])
        pour = unary_union((fills.get(gnd) or {}).get(top, []) + [own])
        other = unary_union([g for f in b.footprints for p, l, g in _pads(f, top) if p.net != gnd] +
                            [LineString([t.start, t.end]).buffer(t.width / 2) for t in b.tracks if t.layer == top and t.net != gnd] +
                            [pg for net, per in fills.items() if net != gnd for pg in per.get(top, [])])
        ok = pour.buffer(-VIA_SIZE / 2 * 0.99).difference(other.buffer(VIA_SIZE / 2 + CLEAR_MM))
        ep = max(((p, g) for p, l, g in _pads(fp, top) if p.net == gnd), key=lambda t: t[1].area, default=None)
        pts = []
        step = VIA_SIZE + 0.4          # 1.0 mm pitch
        import numpy as np
        x0, y0, x1, y1 = near.bounds
        for x in np.arange(x0, x1, step / 4):
            for y in np.arange(y0, y1, step / 4):
                q = Point(x, y)
                if ok.contains(q) and near.contains(q):
                    pts.append((q.distance(ep[1]) if ep else q.distance(Point(cx, cy)), x, y))
        chosen = []
        for _, x, y in sorted(pts):
            if all((x - a) ** 2 + (y - c) ** 2 >= step ** 2 for a, c in chosen):
                chosen.append((x, y))
            if len(chosen) == n:
                break
        layers = [b.stackup.copper[0], b.stackup.copper[-1]]
        for x, y in chosen:
            b.vias.append(Via(uuid=str(U.uuid4()), net=gnd, x=float(x), y=float(y), size=VIA_SIZE, drill=VIA_DRILL,
                              layers=layers))
        info["added_vias"] = len(chosen)
        info["via_xy"] = [(round(x, 3), round(y, 3)) for x, y in chosen]
    if name.startswith("spread"):
        other = unary_union([g for f in b.footprints for p, l, g in _pads(f, top) if p.net != gnd] +
                            [LineString([t.start, t.end]).buffer(t.width / 2) for t in b.tracks if t.layer == top and t.net != gnd] +
                            [pg for net, per in fills.items() if net != gnd for pg in per.get(top, [])])
        reg = box(cx - SPREAD_MM, cy - SPREAD_MM, cx + SPREAD_MM, cy + SPREAD_MM).difference(other.buffer(CLEAR_MM))
        old = unary_union((fills.get(gnd) or {}).get(top, []))
        new = unary_union([old, reg])
        info["added_top_mm2"] = round(new.area - old.area, 2)
        fills.setdefault(gnd, {})[top] = [g for g in getattr(new, "geoms", [new]) if g.area > 0]
    if name.startswith("pour_"):
        R = float(name.split("_")[1])
        clip = box(cx - R, cy - R, cx + R, cy + R)
        was = 0.0
        now = 0.0
        for l, pgs in list((fills.get(gnd) or {}).items()):
            if l == top:
                continue
            u = unary_union(pgs)
            was += u.area
            c = u.intersection(clip)
            now += c.area
            fills[gnd][l] = [g for g in getattr(c, "geoms", [c]) if g.area > 0]
        info["pour_mm2"] = [round(was, 1), round(now, 1)]
    return b, fills, info


def judge(path, cell_id, b=None, fills=None, intent=None):
    from haslam.excite.evaluate import evaluate
    from haslam.stage import terms as T
    t0 = time.time()
    ev = evaluate(path, b=b, fills=fills, log=lambda *a: None, scope="losses", drc=False,
                  **({"intent": intent} if intent is not None else {}))
    parts = T._parts_of(path, cell_id)
    v = T.full_view(ev, cell_id, parts=parts)
    rec = dict(cost_W=T.cost_W(v), limit_u=T.limit_u(v), judge_s=round(time.time() - t0, 1),
               terms={t: sum(n["typ"] or 0.0 for n in ns) for t, ns in v["cost_terms"].items()})
    rec["terms"]["loss.copper"] = sum(n["typ"] or 0.0 for n in v["board"].get("loss.copper") or [])
    st = {}
    for o in ev.get("observations") or []:
        sc = o.get("scope") or {}
        if sc.get("part") in (parts or ()) and o["id"] in ("temp.junction", "temp.rise", "loss.part"):
            d = st.setdefault(sc["part"], {})
            d[o["id"]] = [round(o["values"][0], 4), round(max(o["values"]), 4)]
            if o["id"] == "loss.part" and sc.get("loss_at_ambient") is not None:
                d["loss.at_amb"] = round(sc["loss_at_ambient"][0], 5)
    rec["stage"] = st
    rec["notes"] = [n for n in ev.get("notes") or [] if n.startswith("thermal")][:8]
    return rec


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("board")
    ap.add_argument("cell")
    ap.add_argument("out")
    ap.add_argument("--extra", nargs="*", default=[])
    ap.add_argument("--facts", default=None)
    ap.add_argument("--variants", default="base,no_vias,vias_2,vias_6,spread,pour_4,pour_10")
    ap.add_argument("--tag", default="")
    ap.add_argument("--load", nargs="*", default=[], help="REF:NET:A what-if sustained loads")
    ap.add_argument("--tempco", default=None, help="JSON {parts: {value prefix: {R_on_tc_per_K}}} (datasheet figures)")
    a = ap.parse_args()
    from haslam.board.kicad_file import load
    from haslam.circuit.brief import build
    from haslam.route.critical_recheck import fills_of
    b0 = load(a.board)
    cell = next(s for s in build(b0, facts=False).get("structures") or [] if s.get("id") == a.cell)
    fills0 = fills_of(a.board)

    def facts_for(path, b):
        if a.facts != "ledger" and not a.load:
            return None
        from haslam.intent import facts as F
        base, _ = F.for_board(path)
        f = copy.deepcopy(F.facts_of(base) or {})
        for spec in a.load or []:
            # a what-if load: parts.<REF>.I_sustained_A_by_rail.<NET> = A (the stage at a stated output current)
            ref, net, amps = spec.rsplit(":", 2)
            for key in ("I_A_by_rail", "I_sustained_A_by_rail"):     # the DC band's range and the heat band's draw
                f.setdefault("parts", {}).setdefault(ref, {}).setdefault(key, {})[net] = float(amps)
        if a.facts != "ledger":
            return f
        from haslam.stage.ledger import thermal_facts
        for ref, d in thermal_facts(b, cell).items():
            d = {k: v for k, v in d.items() if k != "exposed_pad"}
            f.setdefault("parts", {}).setdefault(ref, {}).update({k: v for k, v in d.items() if k not in f["parts"][ref]})
        if a.tempco:
            # R_DS(on) vs T_J read from datasheet figures, kept beside the library (haslam.stage.ledger reads the
            # library's R_on_tc_per_K once it carries one)
            tc = json.load(open(a.tempco))["parts"]
            by = {fp.uuid: fp for fp in b.footprints}
            fp = by.get(cell.get("controller"))
            hit = next((v for k, v in tc.items() if fp is not None and str(fp.value).upper().startswith(k.upper())), None)
            if hit:
                f.setdefault("parts", {}).setdefault(fp.ref, {})["R_on_tc_per_K"] = hit["R_on_tc_per_K"]
        return f
    jobs = [(n, a.board) for n in a.variants.split(",") if n] + [("stored:" + os.path.basename(p), p) for p in a.extra]
    for name, path in jobs:
        try:
            if name.startswith("stored:"):
                bb = load(path)
                cc = next(s for s in build(bb, facts=False).get("structures") or [] if s.get("id") == a.cell)
                rec = judge(path, a.cell, intent=facts_for(path, bb))
                info = {}
            else:
                bb, ff, info = variant(b0, fills0, cell, name)
                rec = judge(a.board, a.cell, b=bb, fills=ff, intent=facts_for(a.board, bb))
        except Exception as e:  # noqa: BLE001
            import traceback
            traceback.print_exc()
            rec, info = dict(error=f"{type(e).__name__}: {e}"[:300]), {}
        rec = dict(board=os.path.basename(os.path.dirname(a.board)), cell=a.cell, variant=name, tag=a.tag, info=info, **rec)
        print(json.dumps(rec), flush=True)
        with open(a.out, "a") as fh:
            fh.write(json.dumps(rec) + "\n")


if __name__ == "__main__":
    sys.exit(main())
