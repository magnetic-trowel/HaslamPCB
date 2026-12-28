# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Stage ledger (PST1) with operating facts from datasheets (PST18): docs/topics/architecture/power-stage-synthesis.md
section 3, docs/topics/architecture/power-stage-human-parity.md.

`stage_facts(board, cell, sources)` gives one commutation cell's operating point and device facts, each as

    {"value": typ, "interval": [lo, hi], "source": SOURCE, "basis": "...", "cite": "datasheet page/url" | None}

keyed by haslam.intent.facts CELL_KEYS (V_V, I_A, f_sw_Hz, t_i_s, v_sw_max_V, I_out_A, V_in_V, V_out_V, eta,
I_switch_A), plus `device` facts the evaluator has no facts path for yet (R_on_ohm, C_oss_F, L_pkg_H, V_ref_V).
SOURCE is one of SOURCES, tried in PST1's order: the intent (the commander's facts), the datasheet (the haslamsynth
datasheet library, ~/haslam-datasheets/facts/*.json, kae.part-facts/1, verified values only), the part table
(haslam/src/haslam/parts/board and haslam.circuit.part_limits' SWITCHER_TABLE), schematic inference (rail names,
regulators, a feedback divider times the controller's datasheet V_ref, an input capacitor's voltage rating), and
the class prior (PRIORS: generic part-class intervals, flagged). A value derived by physics from other
facts (the commutated current from I_out through the topology) carries the weakest source among its inputs and
`derived: true`.

`to_intent_cells(ledger)` turns a ledger into a haslam.intent facts `cells.<id>` entry (class priors left out), the
existing path by which facts reach the evaluator: `haslam.excite.evaluate.evaluate(path, intent={"cells": {cid:
entry}})`, or a `<board>.haslam_intent.json` sidecar. Nothing in the default flow calls this module (research,
opt-in); scoring is unchanged.
"""
from __future__ import annotations

import functools
import glob
import json
import math
import os
import re
from pathlib import Path

from haslam.circuit import cellid
from haslam.excite.params import T_I
from haslam.intent.facts import CELL_VALUE_KEYS, PART_CELL_KEYS, facts_of, four_switch_rails, interval, part_number, part_text

SOURCES = ("intent", "datasheet", "part table", "schematic inference", "class prior")
RANK = {s: i for i, s in enumerate(SOURCES)}
# Generic part-class priors: intervals used when no intent, datasheet, part table or schematic fact gives a value.
# Class ranges only, no part- or board-specific data. Sources: excite/params.py (V, f_sw, I, t_i, R_on C_oss figure
# of merit), physics/converter.py (eta), power-stage-synthesis.md section 3 (package L, the V_abs rule).
PRIORS = {
    "V_in_V": [3.3, 12.0, 48.0],
    "V_out_V": {"buck": [0.8, 3.3, 24.0], "boost": [3.3, 12.0, 48.0]},
    "f_sw_Hz": [0.3e6, 1e6, 3e6],
    "I_frac_of_rating": [0.15, 0.6, 1.0],
    "I_rating_A": {"buck": 1.0, "boost": 0.5, "half_bridge": 5.0, "default": 1.0},
    "t_i_s": T_I,
    "fom_ron_coss_ohm_pF": (4.0, 15.0),
    "eta_datasheet_band": (0.08, 0.03),     # a datasheet's efficiency is at its own point: -8 / +3 points here
    "divider_tolerance": 0.02,              # two 1 % resistors
    "buck_vin_over_vout_min": 1.05,
    "v_abs_over_v": 1.25,
    "standard_ratings_V": (6, 7, 10, 12, 16, 20, 25, 30, 36, 40, 42, 60, 65, 80, 100, 150, 200, 400, 650),
    "package_classes": (
        ("flip-chip", r"flip[- ]?chip|WCSP|DSBGA|\bCSP\b|BGA|HotRod"),
        ("qfn", r"QFN|LFCSP|DFN|\bW?V?SON\b|SOT-?5[68]3|MLP|\bCP_\d"),
        ("leaded", r"SO-?8|SOIC|SOT-?23|TSOT|SOT-?223|TO-?2\d\d|TO263|TO252|DPAK|MSOP|TSSOP|ESOP|HSOP|\bSOP|DIP"),
    ),
    "L_pkg_H": {"flip-chip": (0.1e-9, 0.5e-9), "qfn": (0.1e-9, 0.5e-9), "leaded": (1e-9, 5e-9)},
}
DEFAULT_LIBRARY = os.environ.get("HASLAM_DATASHEETS", "~/haslam-datasheets")
# kae.part-facts/1 kinds whose values describe a converter's controller or a power switch
_CTRL_KINDS = ("switching_regulator", "charger", "driver", "module", "mosfet", "diode", None)
_VREF_WORDS = re.compile(r"adjust|feedback|\bFB\b|V_?FB|reference|VREF|regulation voltage", re.I)


def _rec(typ, lo, hi, source, basis, cite=None, **kw):
    lo, hi = sorted((float(lo), float(hi)))
    typ = min(max(float(typ), lo), hi)
    return dict(value=typ, interval=[lo, hi], source=source, basis=basis, cite=cite, **kw)


def _weakest(*recs):
    return max((r["source"] for r in recs if r), key=RANK.get)


# ------------------------------------------------------------------ datasheet library

@functools.lru_cache(maxsize=4)
def library(path=DEFAULT_LIBRARY):
    """Identified kae.part-facts/1 documents of the datasheet library at `path` (its facts/*.json)."""
    out = []
    for p in sorted(glob.glob(os.path.join(os.path.expanduser(str(path)), "facts", "*.json"))):
        try:
            d = json.loads(Path(p).read_text())
        except (OSError, ValueError):
            continue
        if d.get("identified") and (d.get("match") or d.get("part")):
            out.append(d)
    return tuple(out)


def datasheet_for(text, value=None, lib=()):
    """The library document whose `match` names the part best (haslam.excite.beliefs.best_match), or None."""
    from haslam.excite.beliefs import best_match
    return best_match(lib, lambda d: d.get("match") or re.escape(d.get("part") or ""), text, value,
                      name_of=lambda d: d.get("part"))


def ds_value(doc, key, verified=True):
    """(typ, lo, hi, cite, conditions) of a datasheet value (verified on its page unless verified=False), or None.
    A value with only max (a rating) or only min reads as that point; min/max without typ: typical = geometric mean."""
    v = ((doc or {}).get("values") or {}).get(key)
    if not isinstance(v, dict) or (verified and not v.get("verified")):
        return None
    n = {k: v[k] for k in ("min", "typ", "max") if isinstance(v.get(k), (int, float)) and not isinstance(v.get(k), bool)}
    if not n:
        return None
    lo, hi = n.get("min", n.get("typ", n.get("max"))), n.get("max", n.get("typ", n.get("min")))
    lo, hi = sorted((lo, hi))
    typ = n.get("typ", math.sqrt(lo * hi) if lo > 0 else (lo + hi) / 2)
    ds = doc.get("datasheet") or {}
    cite = f"{doc.get('part') or doc.get('query')} datasheet p.{v.get('page')} ({v.get('table') or ''}) {ds.get('url') or ''}".strip()
    return float(typ), float(lo), float(hi), cite, v.get("conditions") or ""


_NUM = r"(\d+(?:\.\d+)?)"


def cond_min(cond, hi):
    """The lower end of a range written in a value's conditions ("supply voltage 1.8 to 5.5 V") whose upper end is
    `hi`, or None."""
    for m in re.finditer(_NUM + r"\s*V?\s*(?:to|-|\.\.)\s*" + _NUM + r"\s*V", cond or ""):
        lo, h = float(m.group(1)), float(m.group(2))
        if abs(h - hi) <= 1e-6 * max(1.0, hi) and 0 < lo < h:
            return lo
    return None


def cond_vref(cond):
    """(typ, lo, hi) of a feedback voltage written in conditions ("feedback voltage 495/500/505 mV", "VFB = 800 mV"),
    or None. A lone value gets +-1.5 %."""
    m = re.search(r"(?:feedback|V_?FB)[^0-9;]{0,20}?" + _NUM + r"(?:\s*/\s*" + _NUM + r"\s*/\s*" + _NUM + r")?\s*(mV|V)\b",
                  cond or "", re.I)
    if not m:
        return None
    k = 1e-3 if m.group(4) == "mV" else 1.0
    if m.group(2):
        lo, typ, hi = (float(m.group(i)) * k for i in (1, 2, 3))
    else:
        typ = float(m.group(1)) * k
        lo, hi = typ * 0.985, typ * 1.015
    return (typ, lo, hi) if 0.1 < typ < 3.0 and lo <= typ <= hi else None


# ------------------------------------------------------------------ board access

class _Ctx:
    def __init__(self, board, brief, intent=None):
        self.brief, self.intent = brief, intent or {}
        self.nl = None
        if board is not None:
            from haslam.circuit.netlist import Netlist
            from haslam.intent.facts import named
            with named(board, self.intent):              # the parts the facts state, as the brief was built with them
                self.nl = Netlist.from_board(board)
        self.by_uuid = {p.uuid: p for p in self.nl.parts.values()} if self.nl else {}

    def part(self, uuid):
        return (self.brief.get("parts") or {}).get(uuid) or {}

    def ref(self, uuid):
        return self.part(uuid).get("ref")

    def text(self, uuid):
        p = self.by_uuid.get(uuid)
        if p is None:
            return part_text(self.part(uuid), self.intent)
        return p.text()

    def stated(self, uuid):
        """The part number the facts state for it, or None."""
        return part_number(self.part(uuid), self.intent)

    def part_numbers(self, uuid):
        """Its value with its part-number fields: what names the part, without the footprint."""
        from haslam.circuit.roles import part_number_text
        p = self.by_uuid.get(uuid)
        return self.stated(uuid) or (part_number_text(p) if p is not None else str(self.part(uuid).get("value") or ""))

    def value(self, uuid):
        return self.stated(uuid) or self.part(uuid).get("value")

    def volts(self, net):
        """(typ, lo, hi, basis) of a rail's volts as the brief reads them (name, regulator, divider), or None."""
        d = (self.brief.get("nets") or {}).get(net) or {}
        if d.get("volts") is None or (d.get("volts_assumed") or {}).get("source") == "prior":
            return None     # a class prior (circuit.resolve) is no reading: the datasheet's range and the parts bound it
        b = d.get("volts_belief") or {}
        lo, hi = b.get("interval") or [d["volts"], d["volts"]]
        return float(d["volts"]), float(lo), float(hi), str(b.get("relative_to") or "rail")

    def cap_rating(self, net, gnd):
        """The lowest voltage rating written on a capacitor from `net` to ground (value or fields), or None."""
        if self.nl is None:
            return None
        best = None
        for p in self.nl.parts.values():
            if not p.prefix.startswith("C") or net not in p.nets or not (p.nets & ({gnd} if gnd else p.nets)):
                continue
            txt = " ".join([p.value] + [str(v) for k, v in p.fields.items() if k not in ("Footprint", "Datasheet")])
            for m in re.finditer(r"(?<![\w.])(\d+(?:\.\d+)?)\s*V(?:DC)?(?![a-zA-Z0-9])", txt):
                v = float(m.group(1))
                if 2.5 <= v <= 1000 and (best is None or v < best[0]):
                    best = (v, p.refdes)
        return best


def _brief_and_board(board, sources):
    if isinstance(sources.get("brief"), dict):
        bd = None if isinstance(board, dict) else board
        if isinstance(bd, (str, Path)):
            from haslam.board.kicad_file import load
            bd = load(str(bd))
        return sources["brief"], bd
    if isinstance(board, dict) and "structures" in board:
        return board, None
    from haslam.board.kicad_file import load
    from haslam.circuit.brief import build
    bd = load(str(board)) if isinstance(board, (str, Path)) else board
    return build(bd, facts=False), bd


# ------------------------------------------------------------------ the ledger

def stage_facts(board, cell, sources=None):
    """One commutation cell's ledger (module docstring).

    board: a .kicad_pcb path, a haslam.board Board, or a brief (haslam.brief/1; then part text is value + lib_id).
    cell: the cell's id ("cell:buck:U1") or its brief structure.
    sources: {"intent": facts dict (haslam.intent facts; cells.<id>, parts.<ctrl>, nets.<rail>),
              "datasheets": library dir (default $HASLAM_DATASHEETS or ~/haslam-datasheets) or a list of documents,
              "use": the subset of SOURCES to consult (default all; ablation),
              "brief": a prebuilt brief for `board`}.
    """
    sources = dict(sources or {})
    use = set(sources.get("use") or SOURCES)
    use.add("class prior")
    brief, bd = _brief_and_board(board, sources)
    cid = cell if isinstance(cell, str) else cell.get("id")
    st = next((s for s in brief.get("structures") or [] if s.get("id") == cid), None)
    if st is None:
        raise KeyError(f"{cid}: no such commutation cell")
    lib = sources.get("datasheets")
    lib = tuple(lib) if isinstance(lib, (list, tuple)) else library(lib or DEFAULT_LIBRARY)
    if "datasheet" not in use:
        lib = ()
    intent = facts_of(sources.get("intent")) if "intent" in use else {}
    ctx = _Ctx(bd, brief, intent)
    pr = PRIORS
    cls = st.get("class") or ""
    ctrl = st.get("controller")
    ctrl_ref = ctx.ref(ctrl)
    ctext = ctx.text(ctrl) if ctrl else ""
    ds = datasheet_for(ctext, ctx.value(ctrl), lib) if ctrl and lib else None
    fi = dict(((intent.get("parts") or {}).get(ctrl_ref) or {}) if ctrl_ref else {})
    fi = {k: v for k, v in fi.items() if k in PART_CELL_KEYS}
    fi.update(cellid.entry(intent, cid))
    fnets = intent.get("nets") or {}
    out, notes = {}, []

    def stated(key, what):
        if key in fi:
            t, lo, hi = interval(fi[key], f"cells.{cid}.{key}")
            return _rec(t, lo, hi, "intent", f"{what} stated in the intent")
        return None

    # ---- rails: which net is the converter's input and which its output
    from haslam.physics import converter as CV
    structs = brief.get("structures") or []
    if st.get("topology") == "buck_boost_4switch":
        in_net,out_net = four_switch_rails(st,structs)
    elif cls == "boost":
        in_net, out_net = st.get("vin"), st.get("rail")
    else:
        in_net, out_net = st.get("rail"), st.get("vout")
    # A sense shunt or filter can separate the winding from the stated
    # system boundary. Follow the same explicit rail bindings as facts.apply.
    stated_rails = {}
    for key in ("vin", "vout"):
        if key in fi:
            if fi[key] not in brief.get("nets", {}):
                raise ValueError(f"{cid}.{key}: unknown rail {fi[key]}")
            stated_rails[key] = fi[key]
    in_net = stated_rails.get("vin",in_net)
    out_net = stated_rails.get("vout",out_net)
    sv = lambda n: (ctx.volts(n) or (None,))[0] if n else None
    top, leg = CV.topology_of(cls, st, sv(out_net), sv(in_net))
    floating = top=="floating_buck"
    step_down = top in CV.STEP_DOWN or (top is None and cls in ("buck", "half_bridge"))

    # ---- V_ref (device): the controller's feedback reference
    vref = None
    if ds:
        v = ds_value(ds, "V_out_V")
        # a reference is a tight value (a few %); an adjustable output RANGE (2.5-5.5 V) is not one
        if v and _VREF_WORDS.search(v[4]) and v[0] < 3.0 and v[2] - v[1] <= 0.1 * v[0]:
            vref = _rec(v[0], v[1], v[2], "datasheet", f"feedback reference ({v[4][:80]})", v[3])
        elif v and cond_vref(v[4]):
            t, lo, hi = cond_vref(v[4])
            vref = _rec(t, lo, hi, "datasheet", f"feedback reference in the output's conditions ({v[4][:80]})", v[3])
    if vref is None and ctrl and "part table" in use:
        from haslam.circuit.structures import VREF_TABLE
        m = next((vr for p_, vr in VREF_TABLE if re.search(p_, ctext, re.I)), None)
        if m:
            vref = _rec(m, m * 0.985, m * 1.015, "part table", "VREF_TABLE (haslam.circuit.structures), +-1.5 %")

    def divider_volts(net):
        for x in structs:
            d = x.get("divider") or {}
            if x.get("class") != "feedback" or x.get("ic") != ctrl or d.get("sense_net") != net or not d.get("ratio"):
                continue
            if vref is None:
                return None
            r = float(d["ratio"])
            tol = pr["divider_tolerance"]           # two 1 % resistors: the ratio's (r - 1) part moves by ~2 %
            lo = vref["interval"][0] * (1 + (r - 1) * (1 - tol))
            hi = vref["interval"][1] * (1 + (r - 1) * (1 + tol))
            return _rec(vref["value"] * r, lo, hi, "schematic inference",
                        f"feedback divider {ctx.ref(d.get('top'))}/{ctx.ref(d.get('bottom'))} ratio {r:.4g} x V_ref "
                        f"{vref['value']:g} V ({vref['source']})", vref.get("cite"))
        return None

    def rail_rec(net, role):
        if not net:
            return None
        if "intent" in use and (fnets.get(net) or {}).get("V_V") is not None:
            d = fnets[net]
            t, lo, hi = interval(d.get("range_V", d["V_V"]), f"nets.{net}.range_V")
            return _rec(abs(float(d["V_V"])), abs(lo), abs(hi), "intent", f"nets.{net}.V_V stated in the intent")
        if "schematic inference" not in use:
            return None
        dv = divider_volts(net) if role == "out" else None
        rv = ctx.volts(net)
        if rv:
            r = _rec(abs(rv[0]), abs(rv[1]), abs(rv[2]), "schematic inference", f"rail {net}: {rv[3]}")
            if dv and abs(dv["value"] - r["value"]) > 0.08 * r["value"]:
                notes.append(f"{net}: rail reads {r['value']:g} V but {dv['basis']} gives {dv['value']:.3g} V; rail kept")
            elif dv:
                return dv
            return r
        return dv

    # ---- V_out
    bus = stated("V_V", "V_V")
    vo = stated("V_out_V", "differential V_out_V" if floating else "V_out_V")
    if floating:
        if vo is None:
            notes.append(f"Missing differential V_out_V across {out_net} and {st.get('output_return')}")
    elif vo is None:
        vo = rail_rec(out_net,"out")
    if top=="boost" and bus and (not vo or vo["source"]!="intent"):
        vo = dict(bus,basis="boost output bus stated in the intent")
    if vo is None and ds and step_down and not floating:
        v = ds_value(ds, "V_out_V")
        if v and not _VREF_WORDS.search(v[4]):
            vo = _rec(v[0], v[1], v[2], "datasheet", f"fixed output ({v[4][:80]})", v[3])
    # ---- V_in
    vi = stated("V_in_V", "V_in_V") or rail_rec(in_net, "in")
    if top in ("buck","floating_buck") and bus and (not vi or vi["source"]!="intent"):
        vi = dict(bus,basis="buck input bus stated in the intent")
    vin_rng = ds_value(ds, "V_in_max_V") if ds else None
    if vi is None:
        # bounds: (lo or None, hi or None, source, why); the tightest consistent set, datasheet ones dropped on conflict
        bounds = []
        if vin_rng:
            v = ((ds.get("values") or {}).get("V_in_max_V") or {})
            vmin = v.get("min") if isinstance(v.get("min"), (int, float)) else cond_min(vin_rng[4], vin_rng[2])
            bounds.append((vmin, vin_rng[2], "datasheet", f"the controller's input range {vmin:g}-{vin_rng[2]:g} V"
                           if vmin else f"the controller's input max {vin_rng[2]:g} V"))
        cap = ctx.cap_rating(in_net, st.get("gnd")) if in_net and "schematic inference" in use else None
        if cap:
            bounds.append((None, cap[0], "schematic inference", f"at most {cap[1]}'s {cap[0]:g} V rating"))
        if vo and vo["source"] != "class prior" and step_down:
            bounds.append((vo["interval"][1] * pr["buck_vin_over_vout_min"], None, vo["source"],
                           f"above V_out {vo['interval'][1]:.3g} V (step-down)"))
        if vo and vo["source"] != "class prior" and top == "boost":
            bounds.append((None, vo["interval"][0], vo["source"], f"below V_out {vo['interval'][0]:.3g} V (boost)"))
        for bs in (bounds, [b for b in bounds if b[2] != "datasheet"]):
            los, his = [b for b in bs if b[0]], [b for b in bs if b[1]]
            if his and not los and any(b[2] == "datasheet" for b in his):
                # only upper ends, one of them the controller's own: the class prior's lower end (or half the top)
                h = min(b[1] for b in his)
                los = [(min(pr["V_in_V"][0], h / 2), None, "class prior", "lower end from the class prior")]
                bs = bs + los
            if not los or not his:
                continue
            lo, hi = max(b[0] for b in los), min(b[1] for b in his)
            if 0 < lo < hi:
                src = "datasheet" if any(b[2] == "datasheet" for b in bs) else \
                    _weakest(*[dict(source=b[2]) for b in bs if b[2] != "class prior"])
                vi = _rec(math.sqrt(lo * hi), lo, hi, src, "V_in bounded by " + "; ".join(b[3] for b in bs),
                          vin_rng[3] if vin_rng and src == "datasheet" else None)
                break
            notes.append(f"V_in bounds conflict ({'; '.join(b[3] for b in bs)})")
    if vi is None:
        p = pr["V_in_V"]
        vi = _rec(p[1], p[0], p[2], "class prior", "input voltage unknown (excite.params bus prior)")
    if vo is None:
        p = pr["V_out_V"]["boost" if top == "boost" else "buck"]
        lo, hi = p[0], p[2]
        if top == "boost":
            lo = max(lo, vi["interval"][1] * 1.05)
        elif step_down:
            hi = min(hi, vi["interval"][1] * 0.95)
        vo = _rec(math.sqrt(lo * hi) if lo < hi else p[1], lo, max(hi, lo), "class prior",
                  f"output voltage unknown ({'boost' if top == 'boost' else 'step-down'} class range)")
    out["V_in_V"], out["V_out_V"] = vi, vo

    # ---- V_V: the voltage the switch node swings
    if bus:
        out["V_V"] = bus
    elif top == "inverting_buck_boost":
        out["V_V"] = _rec(vi["value"] + abs(vo["value"]), vi["interval"][0] + abs(vo["interval"][0]),
                          vi["interval"][1] + abs(vo["interval"][1]), _weakest(vi, vo),
                          "V_in + |V_out| (inverting)", derived=True)
    else:
        b = vo if top == "boost" or (top == "buck_boost_4switch" and cls == "boost") else vi
        out["V_V"] = dict(b, basis=f"the bus: {'V_out' if b is vo else 'V_in'} ({b['basis']})")

    # ---- f_sw
    rec = stated("f_sw_Hz", "f_sw_Hz")
    if rec is None and ds:
        v = ds_value(ds, "f_sw_Hz")
        if v:
            prog = re.search(r"programm|adjust|RT\b|resistor", v[4], re.I) and "typ" not in ds["values"]["f_sw_Hz"]
            rec = _rec(v[0], v[1], v[2], "datasheet",
                       ("programmable range, set by a resistor the ledger does not read: " if prog else "") + v[4][:100], v[3])
    if rec is None and ctrl and "part table" in use:
        from haslam.excite.beliefs import lookup
        table = lookup(ctext, value=ctx.part_numbers(ctrl))
        t = table.get("f_sw_Hz")
        if t:
            rec = _rec(t[0], t[1], t[2], "part table", t[3][:120])
        elif (st.get("excite") or {}).get("f_sw_Hz"):
            f = float(st["excite"]["f_sw_Hz"])
            assumed = (st["excite"].get("assumed") or {}).get("f_sw_Hz")
            if assumed:
                rec = _rec(f,*assumed["interval"],"class prior",assumed["basis"])
            elif "f_start_Hz" not in table:
                rec = _rec(f, f, f, "part table", "SWITCHER_TABLE (haslam.circuit.part_limits)")
    if rec is None:
        p = pr["f_sw_Hz"]
        rec = _rec(p[1], p[0], p[2], "class prior", "switching frequency unknown (excite.params prior)")
    out["f_sw_Hz"] = rec

    # ---- switch rating: the controller's SW pin, else its external switches' ratings
    rec = stated("v_sw_max_V", "v_sw_max_V")
    ratings = []
    if rec is None and lib:
        if ds:
            v = ds_value(ds, "V_sw_max_V")
            if v:
                ratings.append((v[2], f"{ds.get('part')} SW abs max", v[3]))
        for role, u in ((st.get("switches") or {}).items()):
            if not u or u == ctrl:
                continue
            d2 = datasheet_for(ctx.text(u), ctx.value(u), lib)
            for key in ("V_ds_max_V", "V_rrm_V"):
                v = ds_value(d2, key) if d2 else None
                if v:
                    ratings.append((v[2], f"{role} {ctx.ref(u)} ({d2.get('part')}) {key}", v[3]))
        if ratings:
            r = min(ratings)
            rec = _rec(r[0], r[0], r[0], "datasheet", f"lowest switch rating: {r[1]}", r[2])
    if rec is None and ctrl and "part table" in use:
        from haslam.excite.beliefs import lookup
        t = lookup(ctext, value=ctx.part_numbers(ctrl)).get("v_sw_max_V")
        if t:
            rec = _rec(t[1], t[1], t[2], "part table", t[3][:120])
    if rec is None and vin_rng and top != "boost":
        # the SW pin of an integrated step-down follows its input: its abs max is at least the operating V_in max
        rec = _rec(vin_rng[2], vin_rng[2], vin_rng[2], "datasheet",
                   "the controller's operating V_in max as a lower bound of its SW rating (no SW abs max stated)",
                   vin_rng[3])
    if rec is None:
        need = pr["v_abs_over_v"] * out["V_V"]["interval"][1]
        std = next((s for s in pr["standard_ratings_V"] if s >= need), pr["standard_ratings_V"][-1])
        rec = _rec(std, std, std, "class prior", f"smallest standard rating >= {pr['v_abs_over_v']:g} x V {need / pr['v_abs_over_v']:.3g} V")
    out["v_sw_max_V"] = rec

    # ---- eta
    rec = stated("eta", "eta")
    if rec is None and not floating and "intent" in use and out_net and (fnets.get(out_net) or {}).get("eta") is not None:
        t, lo, hi = interval(fnets[out_net]["eta"], f"nets.{out_net}.eta")
        rec = _rec(t, lo, hi, "intent", f"nets.{out_net}.eta stated in the intent")
    if rec is None and ds:
        v = ds_value(ds, "eta")
        if v:
            d_lo, d_hi = pr["eta_datasheet_band"]
            rec = _rec(v[0], max(0.3, v[1] - d_lo), min(0.99, v[2] + d_hi), "datasheet",
                       f"datasheet efficiency at its own conditions, -{d_lo:g}/+{d_hi:g} for this board's ({v[4][:80]})", v[3])
    if rec is None:
        rec = _rec(CV.ETA[1], CV.ETA[0], CV.ETA[2], "class prior", "efficiency unknown (haslam.physics.converter.ETA)")
    out["eta"] = rec

    # ---- I_out: stated, else a fraction of a rating (the datasheet's, the inductor's, the table's), else the class
    rec = stated("I_out_A", "I_out_A")
    if rec is None and not floating and "intent" in use and out_net and (fnets.get(out_net) or {}).get("I_A") is not None:
        t, lo, hi = interval(fnets[out_net]["I_A"], f"nets.{out_net}.I_A")
        rec = _rec(t, lo, hi, "intent", f"nets.{out_net}.I_A stated in the intent")
    f_lo, f_typ, f_hi = pr["I_frac_of_rating"]
    rating = None
    if rec is None and ds and top != "boost":
        v = ds_value(ds, "I_out_max_A")
        if v:
            rating = (v[2], "datasheet", f"{ds.get('part')} I_out max {v[2]:g} A", v[3])
    if rec is None and rating is None and "schematic inference" in use:
        b = "; ".join(x for x in (st.get("excite") or {}).get("basis") or [] if "rating in" in x)
        m = re.search(r"the ([\d.]+) A rating", b)
        if m:
            rating = (float(m.group(1)), "schematic inference", f"inductor rating {m.group(1)} A in its value", None)
    if rec is None and rating is None and "part table" in use:
        b = "; ".join(x for x in (st.get("excite") or {}).get("basis") or [] if "rated output of" in x)
        m = re.search(r"\(([\d.]+) A\)", b)
        if m:
            rating = (float(m.group(1)), "part table", f"SWITCHER_TABLE rated output {m.group(1)} A", None)
    if rec is None and rating:
        R, src, why, cite = rating
        rec = _rec(f_typ * R, f_lo * R, f_hi * R, src, f"{f_lo:g}-{f_hi:g} x {why} (the load is not on the board)", cite,
                   bound=True)
    if rec is None:
        R = pr["I_rating_A"].get(cls, pr["I_rating_A"]["default"])
        rec = _rec(f_typ * R, f_lo * R, f_hi * R, "class prior", f"{f_lo:g}-{f_hi:g} x a {R:g} A class rating")
    out["I_out_A"] = rec

    # ---- commutated current (I_switch_A = I_A): stated, else I_out through the topology at V_in/V_out/eta
    rec = stated("I_switch_A", "I_switch_A") or stated("I_A", "I_A")
    if rec is not None:
        rec["stated_key"] = "I_switch_A" if "I_switch_A" in fi else "I_A"
    if rec is None and top:
        ic = {k: [out[k]["interval"][0], out[k]["value"], out[k]["interval"][1]] for k in ("I_out_A", "eta")}
        ic["V_in_V"] = [vi["interval"][0], vi["value"], vi["interval"][1]]
        ic["V_out_V"] = [abs(vo["interval"][0]), abs(vo["value"]), abs(vo["interval"][1])]
        ic["V_out_V"].sort()
        ic["V_out_V"][1] = min(max(abs(vo["value"]), ic["V_out_V"][0]), ic["V_out_V"][2])
        try:
            cc = CV.from_intent(ic, top, leg)
        except (ValueError, ZeroDivisionError) as e:
            cc = None
            notes.append(f"current from the operating point failed: {e}")
        if cc is not None:
            # a buck's switch carries its output current whatever V and eta are; other topologies scale it by them
            used = [out["I_out_A"]] if top in CV.STEP_DOWN else [out["I_out_A"], out["eta"], vi, vo]
            rec = _rec(*cc.I, _weakest(*used), f"{top}: " + cc.basis.replace("intent eta", "ledger eta")[:200],
                       derived=True)
    if rec is None:
        rec = dict(out["I_out_A"], basis=f"I_out as the commutated current (no DC-DC topology): {out['I_out_A']['basis']}")
    out["I_switch_A"] = rec
    out["I_A"] = dict(rec)

    # ---- t_i: current commutation time
    rec = stated("t_i_s", "t_i_s")
    if rec is None and ds:
        v = ds_value(ds, "t_r_s") or ds_value(ds, "t_f_s")
        if v:
            rec = _rec(v[0], v[1], v[2], "datasheet", f"switch edge ({v[4][:80]})", v[3])
    if rec is None:
        sw = st.get("switches") or {}
        ext = [u for k, u in sw.items() if u and u != ctrl and k in ("high", "low")]
        gan = re.search(r"EPC|GaN|LMG", " ".join([ctext] + [ctx.text(u) for u in sw.values() if u]))
        klass = "gan" if gan else ("discrete" if ext or not ctrl else "integrated")
        lo, hi = pr["t_i_s"][klass]
        rec = _rec(math.sqrt(lo * hi), lo, hi, "class prior", f"current commutation of a {klass} switch (class range)")
    out["t_i_s"] = rec

    # ---- device facts the cell facts path does not carry (yet)
    dev = {}
    if vref:
        dev["V_ref_V"] = vref
    if ds:
        v = ds_value(ds, "R_on_high_ohm") or ds_value(ds, "R_ds_on_ohm") or ds_value(ds, "R_on_ohm")
        if v:
            dev["R_on_ohm"] = _rec(v[0], v[1], v[2], "datasheet", f"high-side on-resistance ({v[4][:60]})", v[3])
    coss = None
    for u in [ctrl] + [x for x in (st.get("switches") or {}).values() if x and x != ctrl]:
        d2 = ds if u == ctrl else (datasheet_for(ctx.text(u), ctx.value(u), lib) if lib else None)
        v = ds_value(d2, "C_oss_F") if d2 else None
        if v:
            coss = _rec(v[0], v[1], v[2], "datasheet", f"C_oss of {ctx.ref(u)} ({v[4][:60]})", v[3])
            break
    if coss is None and "R_on_ohm" in dev:
        r = dev["R_on_ohm"]["value"]
        lo, hi = (x / r * 1e-12 for x in pr["fom_ron_coss_ohm_pF"])
        coss = _rec(math.sqrt(lo * hi), lo, hi, "datasheet", f"C_oss from datasheet R_on {r * 1e3:g} mOhm by the "
                    f"R_on C_oss figure of merit {pr['fom_ron_coss_ohm_pF']} ohm pF", dev["R_on_ohm"]["cite"], derived=True)
    if coss:
        dev["C_oss_F"] = coss
    pkg = ""
    if ds:
        pkg = str(((ds.get("values") or {}).get("package") or {}).get("typ") or "")
    fp = (ctx.part(ctrl).get("lib_id") or "") if ctrl else ""
    for klass, pat in pr["package_classes"]:
        m = re.search(pat, pkg, re.I) or re.search(pat, fp, re.I)
        if m:
            lo, hi = pr["L_pkg_H"][klass]
            src = "datasheet" if re.search(pat, pkg, re.I) else "schematic inference"
            dev["L_pkg_H"] = _rec(math.sqrt(lo * hi), lo, hi, src, f"{klass} package class ({pkg or fp}): class interval")
            break
    if "L_pkg_H" not in dev:
        lo, hi = pr["L_pkg_H"]["leaded"]
        dev["L_pkg_H"] = _rec(math.sqrt(lo * hi), lo, hi, "class prior", "package unknown: the leaded class interval")
    assert set(out) <= set(CELL_VALUE_KEYS)
    return dict(out, cell=cid, controller=ctrl_ref, topology=top, leg=leg, in_net=in_net, out_net=out_net,
                datasheet=(ds or {}).get("datasheet", {}).get("url") if ds else None,
                datasheet_part=(ds or {}).get("part") if ds else None, device=dev, notes=notes,
                stated_rails=stated_rails)


# ------------------------------------------------------------------ thermal facts (the heat band's, haslam.excite.heat)

_NUMRX = re.compile(r"(\d+(?:\.\d+)?)")
_EP_WORDS = re.compile(r"exposed|thermal pad|power ?pad|\bEP\b|die attach pad|heat ?slug", re.I)


def jc_bottom(v):
    """theta_JC(bottom) (K/W) from a datasheet's theta_jc value record (ds_value's tuple), or None. Datasheets list
    junction-to-case top and bottom in one table row; the library keeps one as the value and the other in its
    conditions ("RthetaJC(top); RthetaJC(bot) 16.1", "Junction-to-case (top); bottom is 7.9", "junction-to-case
    (bottom); 18.7 C/W junction-to-case (top)": the value itself is the bottom one there)."""
    if not v:
        return None
    segs = [x for x in re.split(r"[;,]", v[4] or "")]
    for k, seg in enumerate(segs):
        if not re.search(r"bot", seg, re.I):
            continue
        m = _NUMRX.findall(seg.split(re.search(r"bot\w*", seg, re.I).group(0), 1)[1])
        if m:
            return float(m[0])
        if k == 0:                      # the record's own value is the bottom one
            return v[0]
    return None


def psi_jb(v):
    """psi_JB (K/W) named in a datasheet's theta_jb record's conditions ("RthetaJB (psiJB 12.4)"), or None."""
    m = re.search(r"psi\s*_?\s*JB\D{0,8}?(\d+(?:\.\d+)?)", (v or (None,) * 5)[4] or "", re.I)
    return float(m.group(1)) if m else None


def thermal_facts(board, cell, sources=None):
    """{ref: haslam.intent parts.<ref> facts} for the heat band (haslam.excite.heat): each part of the cell whose datasheet
    the library holds, its junction-to-pads resistance in heat.JUNCTION_KEYS order where the datasheet gives it
    (theta_jc_bot_C_W: theta_JC(bottom); psi_jb_C_W: psi_JB; theta_jb_C_W: theta_JB, JEDEC JESD51-14/-12/-8) and its
    switches' R_on temperature coefficient (R_on_tc_per_K, from the datasheet's R_DS(on) vs T_J curve, library key
    R_on_tc_per_K). theta_JA is never used: it is the JEDEC test board's junction to air (JESD51-2/-7), mostly that
    board's spreading and convection, which the evaluator computes for the board at hand; no theta_JC or psi is derived
    from it. Each entry carries `why` (citations) and `exposed_pad` when the datasheet's package text names one.
    Values without a verified datasheet record are left out: the heat band keeps its flagged class prior for them."""
    sources = dict(sources or {})
    brief, bd = _brief_and_board(board, sources)
    cid = cell if isinstance(cell, str) else cell.get("id")
    st = next((x for x in brief.get("structures") or [] if x.get("id") == cid), None)
    if st is None:
        raise KeyError(f"{cid}: no such commutation cell")
    ctx = _Ctx(bd, brief, facts_of(sources.get("intent")))
    lib = sources.get("datasheets")
    lib = tuple(lib) if isinstance(lib, (list, tuple)) else library(lib or DEFAULT_LIBRARY)
    us = [st.get("controller"), st.get("rectifier"), st.get("inductor")] + list((st.get("switches") or {}).values())
    out = {}
    for u in dict.fromkeys(x for x in us if x):
        ref = ctx.ref(u)
        ds = datasheet_for(ctx.text(u), ctx.value(u), lib) if lib and ref else None
        if not ds:
            continue
        d, why = {}, []
        jc, jb = ds_value(ds, "theta_jc_C_W"), ds_value(ds, "theta_jb_C_W")
        bot, psi = jc_bottom(jc), psi_jb(jb)
        if bot:
            d["theta_jc_bot_C_W"] = bot
            why.append(f"theta_JC(bottom) {bot:g} K/W: {jc[3]}")
        if psi:
            d["psi_jb_C_W"] = psi
            why.append(f"psi_JB {psi:g} K/W: {jb[3]}")
        if jb:
            d["theta_jb_C_W"] = jb[0]
            why.append(f"theta_JB {jb[0]:g} K/W: {jb[3]}")
        tc = ds_value(ds, "R_on_tc_per_K")
        if tc:
            d["R_on_tc_per_K"] = [tc[1], tc[0], tc[2]] if tc[1] != tc[2] else tc[0]
            why.append(f"R_on tempco {tc[0]:g}/K: {tc[3]}")
        pkg = ((ds.get("values") or {}).get("package") or {})
        if _EP_WORDS.search(f"{pkg.get('typ') or ''} {pkg.get('conditions') or ''}"):
            d["exposed_pad"] = True
        if d:
            d["why"] = "stage ledger thermal facts: " + "; ".join(why)
            out[ref] = d
    return out


# keys passed to the evaluator: the commutated current is left to the evaluator's own conversion (from_intent), so
# the ledger and the evaluator cannot disagree on it
INTENT_KEYS = ("V_V", "V_in_V", "V_out_V", "I_out_A", "eta", "f_sw_Hz", "t_i_s", "v_sw_max_V")


def to_intent_cells(ledger, include_priors=False, keys=None):
    """A haslam.intent facts `cells.<id>` entry from a ledger: [lo, typ, hi] per key, class priors left out unless
    include_priors (the evaluator then keeps its own priors for them). Pass it as
    evaluate(path, intent={"cells": {ledger["cell"]: entry}}) or write it into the board's intent sidecar."""
    out, why = {}, []
    explicit = ledger.get("I_switch_A",{}).get("stated_key")
    if keys is None:
        keys = INTENT_KEYS
        out.update(ledger.get("stated_rails",{}))
        if explicit:
            keys = (*keys, explicit)
    for k in keys:
        r = ledger.get(k)
        if not r or (r["source"] == "class prior" and not include_priors):
            continue
        if explicit and k=="I_out_A" and r["source"]!="intent":
            # A fraction of current rating is not a second, simultaneous load.
            continue
        lo, hi = r["interval"]
        out[k] = r["value"] if lo == hi else [lo, r["value"], hi]
        why.append(f"{k}: {r['source']}")
    if out:
        out["why"] = "stage ledger (haslam.stage.ledger): " + "; ".join(why)
    return out


def coverage(ledgers, keys=CELL_VALUE_KEYS):
    """{key: {source: count}} over ledgers."""
    out = {k: {} for k in keys}
    for led in ledgers:
        for k in keys:
            s = led[k]["source"]
            out[k][s] = out[k].get(s, 0) + 1
    return out
