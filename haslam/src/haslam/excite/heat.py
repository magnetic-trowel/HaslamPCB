# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Where the board's power turns into heat, and how hot each part gets (haslam.em.thermal).

Heat, per corner of the ledger (the DC band's operating point, haslam.excite.dc):

    copper       I^2 R of every bar of the DC flow, half to each of its two cells; a lumped part's own
                 DC loss (an inductor's winding) at its pads
    linear feed  (V_in - V_out) I at the regulator's pads (LDO, charger, load switch IC, series diode);
                 a transistor the facts give as a rail's switch: I^2 R_on
    switching    (1/eta - 1) P_out at the regulator's pads (no cell model)
    cell         switch conduction I_L^2 R_on D, switching (V I_L t_i + C_sw V^2) f_sw at the controller's
                 pads, or at its external switch FETs', each with its own R_on (switch_parts); the rectifier's V_f I_out at its pads, or, synchronous (no rectifier part), its
                 conduction I_L^2 R_on (1 - D) at the controller's pads too (one R_on for both switches);
                 a 4-switch buck-boost: 2 I_L^2 R_on, and the switching of the leg that switches;
                 with the facts' efficiency (nets.<rail>.eta): (1/eta - 1) P_out instead; without it,
                 at most (1/0.75 - 1) P_out (haslam.excite.dc.ETA's low end: a working converter);
                 a cell whose rail has no load at all (not a charger, whose load is its battery): V_in I_q
                 at the controller (its quiescent draw, NOLOAD_IQ_A or the facts' parts.<ctrl>.I_A), no inductor
                 current, no switching or hot-loop loss
                 a controller of external FETs also heats by its own draw: V_supply (I_q + f_sw sum Q_g) of the
                 gates it switches, or V_supply I_A where the facts state its draw (own_draw)
    load         V I of every load at its pads (an export through a connector or a stated port leaves the board)
    ac           each part's loss from the switching harmonics (haslam.excite.spectrum), when given

Each dissipating part is a junction node of the board's conduction network (haslam.em.thermal), its heat put there
and joined to the cells under its pads through its junction-to-pads resistance R_jp (JUNCTION_KEYS: the datasheet's
theta_JC(bottom), psi_JB or theta_JB through the facts, else a class prior by pin count), and to the ambient where it
has a second way out (a heat sink on it, a module's own board); its bound is its class's rating above ambient. A
switch's conduction loss and an inductor winding's loss rise with their junction's temperature (R_on(T), copper TCR),
solved to the steady state together with the copper's own TCR (etc_solve). Ambient, the surface's cooling, R_jp and
R_on's temperature coefficient are flagged priors in the ledger; the intent file can state them.
"""
from __future__ import annotations

import math
import re

import numpy as np

from haslam import materials as MAT
from haslam.physics import converter as CV

from . import generics, quantity as QT
from .beliefs import Param, Parts, corners, intent_value, n_points

T_MAX = {"ic": 125.0, "module": 85.0, "diode": 125.0, "transistor": 125.0, "inductor": 125.0,
         "capacitor": 105.0, "resistor": 125.0, "ferrite": 125.0, "led": 85.0, "connector": 85.0}
V_F = (0.3, 0.4, 0.5)           # V, a small Schottky's forward drop (lo, typ, hi), where part_heat is given none
R_ON = (0.03, 0.1, 0.3)         # ohm, an integrated switch's on-resistance without a datasheet value
# parts that pass the power they draw on to another rail or a battery: what they draw is not their heat
# (a charger's or regulator's own loss is its conversion loss, haslam.excite.dc's feeds)
PASS_ON = ("charger", "regulator_linear", "regulator_switching", "regulator_module", "pmic", "load_switch",
           "charge_pump")


# A switching converter's input current with no load (A: lo, typ, hi), its controller's quiescent draw where the facts
# give none: at no load it skips pulses (PFM, burst) or idles, so the class switching priors, sized for a current it
# commutes, do not apply. Range from datasheets: LTC3130 1.6 uA (Burst Mode), TPS62933 12 uA, LM2596 5 mA typ and
# 10 mA max (a non-skipping buck); typical the geometric mean of 1 uA .. 10 mA.
NOLOAD_IQ_A = (1e-6, 1e-4, 1e-2)
# A controller of external FETs while it switches (A: lo, typ, hi), without its gates' charge: the not-switching supply
# current of the parts library's five (TPS40210 1.5, LT3757 1.6, LM5146 1.8, LM3478 2.7, LM5122 4.0 mA)
CONTROLLER_IQ_A = (1.5e-3, 1.8e-3, 4e-3)


MODULE_AREA_MM2 = 1500.0   # a part this large (its body, else its footprint) has a board of its own that cools it


def rail_demand(dcp, rail, load_amps, depth=0):
    """Sustained current (A) a rail delivers: its loads (load_amps(ld) each) and, through the regulators and
    converters it feeds, what their rails deliver (a linear one passes its output current through; a switching
    one or a cell draws output power / (efficiency x input voltage))."""
    if depth > 6:
        return 0.0
    # a split-supply load (haslam.excite.dc: an op-amp across +-12 V) draws from its negative rail as well
    tot = sum(load_amps(ld) for ld in dcp.loads if ld["rail"] == rail or ld.get("ret") == rail)
    # magnitudes: dcp.volts carries each rail's sign, and a -12 V rail's power is |V| I as a +12 V one's
    v_in = abs(dcp.volts.get(rail) or 0.0)
    for r2, f in dcp.feeds.items():
        c = f.get("cell")
        if f["kind"] == "cell" and c and c.get("vin") == rail and r2 != rail:
            d = rail_demand(dcp, r2, load_amps, depth + 1)
            tot += d * (abs(dcp.volts.get(r2) or 0.0) or v_in) / (feed_eta(f) * max(v_in, 0.5)) if v_in else d
        elif f.get("rin") == rail and r2 != rail and f["kind"] in ("linear", "switching"):
            d = rail_demand(dcp, r2, load_amps, depth + 1)
            tot += d if f["kind"] == "linear" else d * (abs(dcp.volts.get(r2) or 0.0) or v_in) / (feed_eta(f) * max(v_in, 0.5)) if v_in else d
    return tot


def feed_eta(f):
    """The typical efficiency of a converter feed: the facts' (nets.<rail>.eta or cells.<id>.eta, the feed's eta
    parameter), else its class prior (a cell's: haslam.physics.converter.ETA through its source; a switching
    regulator's: haslam.excite.dc.ETA). rail_demand used 0.88 and 0.85 whatever the facts stated."""
    from . import dc as DC
    if f.get("eta") is not None:
        return float(f["eta"].typ)
    if f["kind"] == "cell":
        return float((f.get("cell") or {}).get("eta") or CV.ETA[1])
    return DC.ETA[1]


THETA_CS = (0.5, 0.2, 1.0)  # K/W, case to sink through grease or a thermal pad (class range)
THETA_JC = (5.0, 1.0, 20.0)  # K/W, junction to case without a datasheet value (power packages to small SMD)


def heatsinks(intent):
    """The operating facts' heat sinks (requirements.thermal.heatsinks): on a part ({part, theta_sa_C_W,
    theta_cs_C_W?, theta_jc_C_W?}) or under a region of one face ({side: top|bottom, region: "board" | [x0, y0,
    x1, y1] mm, theta_C_W (the whole interface to the sink) or h_W_m2K (a stronger surface cooling, e.g. a fan),
    T_C?: the sink's temperature, default ambient})."""
    th = (((intent or {}).get("requirements") or {}).get("thermal") or {})
    return [h for h in (th.get("heatsinks") or []) if isinstance(h, dict)]


def _rng(v):
    """(typ, lo, hi) of a positive fact (a number, [lo, hi] or [lo, typ, hi]; haslam.intent.facts.interval), or None.
    A [lo, typ, hi] heat sink or cooling value was dropped (only two values were read)."""
    from haslam.intent.facts import FactsError, interval
    try:
        t = interval(v)
    except FactsError:
        return None
    return t if t[1] > 0 else None


def sustained_A(intent, ref, rail=None, share=1.0):
    """The facts' typical draw (A) of part ref on rail `rail`, or None: its own on that rail
    (parts.<ref>.I_sustained_A_by_rail.<rail>), else `share` (the rail's share of its supply pads, haslam.excite.dc)
    of its whole draw (parts.<ref>.I_sustained_A), except on a rail whose DC current the facts state on its own
    (I_A_by_rail; there the DC band's typical stands). Each a number, [lo, hi] or [lo, typ, hi], its typical value: a
    listed one was ignored."""
    from haslam.intent.facts import interval
    d = ((intent or {}).get("parts") or {}).get(ref) or {}
    br = d.get("I_sustained_A_by_rail")
    if rail is not None and isinstance(br, dict) and br.get(rail) is not None:
        t = interval(br[rail], f"facts.parts.{ref}.I_sustained_A_by_rail.{rail}")
        return t[0] if t[0] >= 0 else None
    if rail is not None and rail in (d.get("I_A_by_rail") or {}):
        return None
    if d.get("I_sustained_A") is None:
        return None
    t = interval(d["I_sustained_A"], f"facts.parts.{ref}.I_sustained_A")
    return t[0] * share if t[0] >= 0 else None


# A part's junction-to-pads resistance without a datasheet value (K/W: typ, lo, hi), by pin count: the median and
# quartiles of the verified theta_JB (JESD51-8) of the datasheet library's parts (haslam.stage.ledger.library, Dec 2026):
# 41 packages of <= 8 pins (SOT-23, SOT-223, SOIC-8, WSON, HSOIC PowerPAD, TO-220/252; 5.3 .. 106 K/W) and 39 of more
# (QFN, TSSOP, QFP; 4.4 .. 77 K/W). The class range it replaced (60, 30 .. 120 K/W for <= 8 pins) had no source and sat
# above three quarters of the measured small packages.
THETA_JB_PRIOR = {"small": (29.7, 16.4, 45.8), "large": (21.4, 13.0, 29.0)}


def _theta_jb(npins):
    """(typ, lo, hi) K/W junction to board by package size (THETA_JB_PRIOR)."""
    return THETA_JB_PRIOR["small" if npins <= 8 else "large"]


# A part's junction-to-pads resistance R_jp (K/W): the package's own path from its die into the copper under it, which
# the board's network then carries. The facts' keys in the order taken (JEDEC JESD51 package numbers, the part's
# datasheet through the stage ledger or the intent file); theta_JA is never one: it is the JEDEC test board's
# (JESD51-2/-7) junction to air, mostly that board's own spreading and convection, which this network computes for
# the board at hand.
JUNCTION_KEYS = (
    ("theta_jc_bot_C_W", "theta_JC(bottom) (JESD51-14): junction to the package's soldered face"),
    ("psi_jb_C_W", "psi_JB (JESD51-12): junction over the board beside the package per watt; the pads stand for that "
                   "board point, warmer than it, so an upper bound"),
    ("theta_jb_C_W", "theta_JB (JESD51-8): junction to a ring-cooled board, which includes spreading in the board this "
                     "network computes again: an upper bound"),
)
# A switch's on-resistance rises with its junction temperature, R_on(T) = R_on(T_ref) (1 + alpha (T - T_ref)), T_ref the
# datasheet's 25 C. alpha (1/K: lo, typ, hi) without a datasheet curve: the slope of a straight line through the -40 C
# and 125 C ends of integrated buck switches' R_DS(on) vs T_J curves over its own 25 C value: TPS56C230 (SLUSDE4A
# Fig. 6-7) 0.00285 high side / 0.00283 low side, ADP2384 (Rev. 0 Fig. 16) 0.00316 / 0.00356, AP63205 (DS41326 Rev. 3-2
# Fig. 9) 0.00415 / 0.00422; typical their median.
R_ON_TC = (0.0028, 0.0034, 0.0042)
R_ON_T_REF_C = 25.0


def junction_param(bd, intent, ref):
    """Param heat:<ref>.R_jp: the first of JUNCTION_KEYS the facts give for the part, else the class prior by pin count."""
    why = ((intent or {}).get("provenance") or {}).get("why", {})
    for key, basis in JUNCTION_KEYS:
        iv = intent_value(intent, "parts", ref, key)
        if iv:
            src = why.get(f"parts.{ref}.{key}") or (((intent or {}).get("parts") or {}).get(ref) or {}).get("why") or "the facts"
            return Param(f"heat:{ref}", "R_jp", *iv, "K/W", "intent", f"{basis} ({str(src)[:300]})")
    npins = sum(1 for t in bd.net_of if t.rsplit(".", 1)[0] == ref)
    typ, lo, hi = _theta_jb(npins)
    return Param(f"heat:{ref}", "R_jp", typ, lo, hi, "K/W", "prior",
                 f"junction to its pads by package size ({npins} pins; class range), no datasheet value: state "
                 f"parts.{ref}.theta_jc_bot_C_W, psi_jb_C_W or theta_jb_C_W")


DIODE_KINDS = {"schottky": ("Schottky",), "rectifier": ("PN",), "signal": ("PN",), "bridge": ("PN",), "zener": ("PN",), "tvs": ("PN",), "esd_array": ("PN",)}


_MAKER = re.compile(r"(manufacturer|mfr\.?|mfg\.?|maker|brand)([ _]?name)?$", re.I)      # the footprint field that names a part's maker


def forward_drop(ref, intent, text, amps, subtype=None, fields=None, values=None):
    """Param heat:<ref>.V_f_V of a rectifying diode, at the current it carries: the intent file's parts.<ref>.V_f_V, else the library record its text
    names (haslam.parts.board.forward_V), else generic_drop where kind and ratings are known, else the range over the records of its kind (kind_V):
    the kind the board's text tells (haslam.circuit.roles' subtype), both kinds where it tells none. A drop that rests on an assumption, on several
    records or on a kind is a prior, so the ledger asks for it. text, amps, fields, values: {ref: value, footprint name and part-number fields}, {ref: A},
    {ref: footprint fields}: a field may name the maker of the part, and the description its ratings; {ref: the words that name the part}, which decide."""
    from haslam.parts import board as part_records
    from .beliefs import intent_value, lookup
    iv = intent_value(intent, "parts", ref, "V_f_V")
    if iv:
        return Param(f"heat:{ref}", "V_f_V", *iv, "V", "intent", "the intent file")
    i = (amps or {}).get(ref) or None
    at = f"forward drop at {f'the {i:.3g} A it carries' if i else 'its rated current'}"
    name, own = (text or {}).get(ref, ""), (fields or {}).get(ref) or {}
    v = lookup(name, i, next((str(x) for k, x in own.items() if x and _MAKER.match(k)), ""), (values or {}).get(ref) or (name.rsplit(" ", 1)[0] if " " in name else None)).get("vf_V")
    if v:
        open_ = "ASSUMED" in v[3] or "AMBIGUOUS" in v[3]
        ask = f" (state parts.{ref}.V_f_V{' or its full part number' if 'AMBIGUOUS (variant)' in v[3] else ' or its maker and full part number' if 'AMBIGUOUS (maker)' in v[3] else ''})" if open_ else ""
        return Param(f"heat:{ref}", "V_f_V", *v[:3], "V", "prior" if open_ else "part_table", f"{at}{ask}: {v[3]}")
    kinds = DIODE_KINDS.get(subtype, ("Schottky", "PN"))
    says = part_records.stated(f"{name} {own.get('Description') or ''}")
    if subtype not in NO_RECTIFIER and (drop := generic_drop(ref, name, i, kinds[0] if len(kinds) == 1 else None, says)):
        if subtype == "bridge":
            drop = Param(drop.subject, "V_f_V", 2 * drop.typ, 2 * drop.lo, 2 * drop.hi, "V", "prior", "two diodes of the bridge in series, each: " + drop.basis)
        return drop
    got = [part_records.kind_V(k, i, **says) for k in kinds]
    n = 2 if subtype == "bridge" else 1             # a bridge conducts through two of its diodes in series
    return Param(f"heat:{ref}", "V_f_V", n * math.prod(g[0] for g in got) ** (1 / len(got)), n * min(g[1] for g in got), n * max(g[2] for g in got),
                 "V", "prior", f"{at} (state parts.{ref}.V_f_V or its part number): ASSUMED: no record names it; the range over "
                 + " and ".join(f"{g[3]} {k} record{'s' * (g[3] > 1)}" + f" of {g[4]}" * bool(g[4]) for k, g in zip(kinds, got)) + ("" if len(kinds) == 1 else ", as its text tells no kind"))


NO_RECTIFIER = ("zener", "tvs", "esd_array")      # no records of rectifiers and switching diodes speak for their forward drop's spread


def generic_drop(ref, text, amps=None, kind=None, says=None):
    """The drop at `amps` (None: the rated current) of a diode whose record states none, or that has no record, where its kind and its ratings are
    known, from text or record, else from the board (kind, says: haslam.parts.board.stated): the range over comparable records (haslam.parts.generic),
    which holds at the rated current, moved to `amps` as the records' curves of that kind go from the one to the other (haslam.parts.board.moved_V).
    None where kind, voltage or current rating is unknown: the range over the kind at the carried current (kind_V) says more then. Where nobody knows
    the part, the drop is one value with its junction capacitance (`unknown`: the same possible part gives both)."""
    from haslam.parts import generic as G
    from .beliefs import Unknown, best_record, gap_of, part_records, recorded
    gap = recorded(text) and gap_of(text, best_record(text), {})
    asked = generics._lacking(text, G.library.ROOT, gap) if gap else None if recorded(text) else generics._asked(text, G.library.ROOT)
    pop = None if gap or not asked else generics.population(text).get("V_f_V")
    if not asked and not recorded(text) and kind and says:
        signal = G.SIGNAL if generics.SIGNAL_RX.search(text) else 1.0
        asked = "diode", kind, dict(vrrm_V=says["V"], if_avg_A=says["A"], area_mm2=G.package_area("diode", text, G.library.ROOT), signal=signal if kind == "PN" else None)
    if not asked or asked[0] != "diode" or not asked[2].get("vrrm_V") or not asked[2].get("if_avg_A"):
        return None
    e, rated = G.estimate("diode", "vf_V", asked[2], asked[1]), asked[2]["if_avg_A"]
    if not e or not (move := part_records.moved_V(asked[1], amps / rated if amps else 1.0)):
        return None
    k, lo, hi, n = move
    span = lambda way, a, b: k * e.typ * math.exp(way * math.hypot(math.log(a), math.log(b / k)))      # the two spreads are independent
    return Param(f"heat:{ref}", "V_f_V", k * e.typ, span(-1, e.low / e.typ, lo), span(1, e.high / e.typ, hi), "V", "prior",
                 (f"record {gap[0]} states no forward drop; " if gap else "") + f"forward drop at the rated current: {e.basis}"
                 + (f"; at the {amps:.3g} A it carries {k:.2g} x that ({lo:.2g} .. {hi:.2g} over the curves of {n} {asked[1]} records)" if n else "")
                 + f"; state parts.{ref}.V_f_V or its part number", pop and Unknown(pop[0], pop[1], pop[2] * k, text, ref))


def _subtype(bd, ref):
    k = bd.part_kind.get(ref) or ()
    return k[1] if len(k) > 1 else None


def rectified_A(bd, dcp, cv):
    """{diode ref: A} while it conducts, at a corner cv of the DC flow: the inductor current of the cell it rectifies, what a rail fed
    through it draws."""
    from . import dc as DC
    out, inj = {}, None
    for r, f in dcp.feeds.items():
        if f["kind"] == "cell" and f["cell"]["rect"]:
            i, ref = (cv.get(f["cell"]["src"]) or {}).get("I_A", 0.0), f["cell"]["rect"]
        elif f["kind"] == "linear" and bd.part_kind.get(f["ref"], ("",))[0] == "diode":
            inj = DC.injections(dcp, cv) if inj is None else inj
            i, ref = DC._sign(dcp, r) * sum(inj.get(q, 0.0) for q in f.get("out") or []), f["ref"]
        else:
            continue
        out[ref] = max(out.get(ref, 0.0), i)
    return out


def part_texts(board, intent=None):
    """({ref: value, footprint, part-number fields and what the facts say it is}, {ref: the words that decide which part it is}) of a board's
    parts (haslam.excite.evaluate.part_texts, part_values)."""
    from haslam.circuit import values as V
    from . import evaluate as EV
    parts = {"parts": {fp.ref: dict(ref=fp.ref, value=fp.value, lib_id=fp.lib_id, text=V.part_text(fp.value, fp.lib_id, fp.fields).strip())
                       for fp in board.footprints}}
    return EV.part_texts(parts, intent), EV.part_values(parts, intent)


def params(bd, dcp, P, intent=None, text=None, amps=None, fields=None, values=None):
    """The heat band's own parameters: ambient, surface cooling, rectifier drops, switches' R_on, every
    dissipating part's junction-to-pads R_jp, every controller's R_on temperature coefficient. text, amps, fields, values: forward_drop."""
    from .beliefs import intent_value
    text = text or {}
    out = []
    iv = intent_value(intent, "requirements", "thermal", "T_amb_C")
    out.append(Param("heat", "T_amb_C", *(iv or (25.0, 25.0, 50.0)), "C", "intent" if iv else "prior",
                     "ambient air temperature" + ("" if iv else " (unknown: 25-50 C)")))
    air = _rng((((intent or {}).get("requirements") or {}).get("thermal") or {}).get("airflow_h_W_m2K"))
    out.append(Param("heat", "h_W_m2K", *air, "W/m^2/K", "intent", "forced air over the board (the intent file)") if air else
               Param("heat", "h_W_m2K", MAT.H_AIR, 8.0, 20.0, "W/m^2/K", "prior",
                     "still-air cooling of the board's faces, convection plus radiation (haslam.materials.H_AIR)"))
    for k, hs in enumerate(heatsinks(intent)):
        why = hs.get("why") or "the intent file"
        if hs.get("part"):
            sa = _rng(hs.get("theta_sa_C_W"))
            if sa is None:
                continue
            cs = _rng(hs.get("theta_cs_C_W")) or THETA_CS
            jc = _rng(hs.get("theta_jc_C_W")) or intent_value(intent, "parts", hs["part"], "theta_jc_C_W") or THETA_JC
            # stated only when theta_JC and theta_CS are stated too: a class prior in the sum (5 K/W theta_JC against a
            # stated 2 K/W sink) is a prior, and the ledger asks for it
            stated = _rng(hs.get("theta_cs_C_W")) is not None and (
                _rng(hs.get("theta_jc_C_W")) is not None or intent_value(intent, "parts", hs["part"], "theta_jc_C_W") is not None)
            out.append(Param(f"heat:{hs['part']}", "R_sink", sa[0] + cs[0] + jc[0], sa[1] + cs[1] + jc[1], sa[2] + cs[2] + jc[2],
                             "K/W", "intent" if stated else "prior",
                             f"junction to air through its heat sink: theta_JC + theta_CS + theta_SA ({why}"
                             + ("" if stated else "; theta_JC or theta_CS a class prior") + ")"))
        elif _rng(hs.get("theta_C_W")):
            t, lo, hi = _rng(hs["theta_C_W"])
            out.append(Param(f"heat:sink{k}", "G_W_K", 1 / t, 1 / hi, 1 / lo, "W/K", "intent",
                             f"{hs.get('side', 'bottom')} face to its heat sink ({why})"))
        elif _rng(hs.get("h_W_m2K")):
            out.append(Param(f"heat:sink{k}", "h_W_m2K", *_rng(hs["h_W_m2K"]), "W/m^2/K", "intent",
                             f"extra surface cooling over a region of the {hs.get('side', 'top')} face ({why})"))
    hot = {ld["ref"] for ld in dcp.loads if bd.part_kind.get(ld["ref"], ("",))[0] != "connector" and not ld.get("off_board")}
    hot |= {sl["ref"] for sl in getattr(dcp, "self_loads", [])}
    for f in dcp.feeds.values():
        # a cell's inductor heats by its winding's DC loss (lumped_heat): its R_jp is a prior like any part's (it
        # took the 2-pin class value at its typical point only, never sampled and never asked for)
        # (and the cell's external switch FETs, which take its switch losses: switch_parts)
        hot |= {f["cell"]["ctrl"], f["cell"]["rect"], f["cell"].get("ind")} | _switch_refs(f["cell"]) \
            if f["kind"] == "cell" else \
            ({f["ref"]} if f["kind"] in ("linear", "switching") else set())
    for ref in sorted(r for r in hot if r):
        out.append(junction_param(bd, intent, ref))
    for f in dcp.feeds.values():
        if f["kind"] == "linear" and bd.part_kind.get(f["ref"], ("",))[0] == "diode":
            drop = forward_drop(f["ref"], intent, text, amps, _subtype(bd, f["ref"]), fields, values)
            if (d := f.get("named_drop_V")) and drop.source != "intent":       # what the names of its two rails say (haslam.excite.dc._lower_rails)
                drop = Param(drop.subject, "V_f_V", d, min(d, drop.lo), max(d, drop.hi), "V", "prior",
                             f"the names of the rails before and behind it differ by {d:.3g} V: ASSUMED to be its drop (state parts.{f['ref']}.V_f_V); "
                             f"without them {drop.typ:.3g} V, {drop.basis}")
            if (drop.subject, drop.name) not in {(p.subject, p.name) for p in out}:
                out.append(drop)
        if f["kind"] == "linear" and bd.part_kind.get(f["ref"], ("",))[0] == "transistor":
            t = f.get("ron") or ((*iv, "intent", "the intent file") if (iv := intent_value(intent, "parts", f["ref"], "R_on_ohm")) else None)
            out.append(Param(f"heat:{f['ref']}", "R_on_ohm", *t[:3], "ohm", *t[3:]) if t else
                       Param(f"heat:{f['ref']}", "R_on_ohm", R_ON[1], R_ON[0], R_ON[2], "ohm", "prior",
                             "load switch on-resistance (switch class range); no datasheet value"))
        own = next((e.par for e in bd.circuit.elems if e.name == f["ref"] and e.par.get("R")), None) if f.get("conducts") else None
        if own and f"heat:{f['ref']}" not in {p.subject for p in out if p.name == "R_on_ohm"}:
            # its loss is this resistance times the rail's current squared (lumped_ratios)
            out.append(Param(f"heat:{f['ref']}", "R_on_ohm", *own["R"], "ohm", own["R_source"], own["R_basis"]))
        if f["kind"] != "cell":
            continue
        c = f["cell"]
        if c["rect"]:
            out.append(forward_drop(c["rect"], intent, text, amps, _subtype(bd, c["rect"]), fields, values))
        out += own_draw_params(c, intent, {(p.subject, p.name) for p in out})
        have = {(p.subject, p.name) for p in out}
        for ref, t in sorted((c.get("ron") or {}).items()):
            # external switch FETs: each one's own on-resistance (haslam.excite.params.fet_on_resistance) and tempco
            if (f"heat:{ref}", "R_on_ohm") in have:
                continue
            out.append(Param(f"heat:{ref}", "R_on_ohm", *t[:3], "ohm", *t[3:]))
            iv = intent_value(intent, "parts", ref, "R_on_tc_per_K")
            out.append(Param(f"heat:{ref}", "R_on_tc_per_K", *iv, "1/K", "intent", "R_DS(on) vs T_J (the facts)") if iv else
                       Param(f"heat:{ref}", "R_on_tc_per_K", R_ON_TC[1], R_ON_TC[0], R_ON_TC[2], "1/K", "prior",
                             f"switch R_on temperature coefficient from 25 C (heat.R_ON_TC); state parts.{ref}.R_on_tc_per_K"))
        if all(ref in (c.get("ron") or {}) for ref in _switch_refs(c)):
            continue                    # no switch inside the controller
        ron = (P.get(c["src"]) or {}).get("R_on")
        out.append(Param(f"heat:{c['ctrl']}", "R_on_ohm", ron.typ, ron.lo, ron.hi, "ohm", ron.source, ron.basis, ron.unknown) if ron else
                   Param(f"heat:{c['ctrl']}", "R_on_ohm", R_ON[1], R_ON[0], R_ON[2], "ohm", "prior",
                         "switch on-resistance (integrated switch class range); no datasheet value"))
        iv = intent_value(intent, "parts", c["ctrl"], "R_on_tc_per_K")
        if (f"heat:{c['ctrl']}", "R_on_tc_per_K") not in {(p.subject, p.name) for p in out}:
            out.append(Param(f"heat:{c['ctrl']}", "R_on_tc_per_K", *iv, "1/K", "intent", "R_DS(on) vs T_J (the facts)") if iv
                       else Param(f"heat:{c['ctrl']}", "R_on_tc_per_K", R_ON_TC[1], R_ON_TC[0], R_ON_TC[2], "1/K", "prior",
                                  "switch R_on temperature coefficient from 25 C (three integrated bucks' R_DS(on) vs T_J "
                                  "curves, heat.R_ON_TC); no datasheet curve: state parts.%s.R_on_tc_per_K" % c["ctrl"]))
    return out


def own_draw_params(c, intent, have=()):
    """Ledger parameters of cell c's controller's own supply draw while it switches: the facts' parts.<ctrl>.I_A (its
    whole draw, gate drive included), else, driving external FETs, CONTROLLER_IQ_A and each FET's gate charge
    (haslam.excite.params.fet_gate_charge). An integrated switch without a stated draw has none: no class value of its
    gate charge is known."""
    ctrl, out = c["ctrl"], []
    iv = intent_value(intent, "parts", ctrl, "I_A")
    if iv:
        out.append(Param(f"heat:{ctrl}", "I_own_A", *iv, "A", "intent", "the intent file (the part's own supply draw)"))
    elif c.get("qg"):
        lo, typ, hi = CONTROLLER_IQ_A
        out.append(Param(f"heat:{ctrl}", "I_bias_A", typ, lo, hi, "A", "prior", "supply current of a controller of external "
                         f"FETs, not switching (library range); state parts.{ctrl}.I_A, its whole draw"))
        out += [Param(f"heat:{ref}", "Q_g_C", *t[:3], "C", *t[3:]) for ref, t in sorted(c["qg"].items())]
    return [p for p in out if (p.subject, p.name) not in have]


def own_draw(c, val, f_sw, boosting=False):
    """What cell c's controller turns into heat of its own while it switches (W): its supply voltage times its draw. The
    gates' charge comes from that supply too (through the controller's gate-drive regulator), f_sw Q_g of every FET that
    switches: of a 4-switch stage, one leg's two. The gate resistors' share of the drive is counted here as well."""
    ctrl = c["ctrl"]
    V = c.get("ctrl_V") or 0.0
    if (f"heat:{ctrl}", "I_own_A") in val:
        return V * val[(f"heat:{ctrl}", "I_own_A")]
    if (f"heat:{ctrl}", "I_bias_A") not in val:
        return 0.0
    e = c.get("ext")
    gates = {e.get(k) for k in (("out_low", "out_high") if boosting else ("in_high", "in_low"))} if e else {c.get("high"), c.get("low")}
    Q = sum(val.get((f"heat:{ref}", "Q_g_C"), 0.0) for ref in gates if ref)
    return V * (val[(f"heat:{ctrl}", "I_bias_A")] + f_sw * Q)


def noload_params(dcp, cells, intent=None):
    """Ledger parameters for the converter cells whose rail has no load at all (cells: their dicts): each
    controller's quiescent current, I_q (A), from the facts (parts.<ctrl>.I_A, the part's own supply draw) or
    NOLOAD_IQ_A."""
    out = []
    for ctrl in sorted({c["ctrl"] for c in cells if c.get("ctrl")}):
        iv = intent_value(intent, "parts", ctrl, "I_A")
        lo, typ, hi = NOLOAD_IQ_A
        out.append(Param(f"heat:{ctrl}", "I_q_A", *iv, "A", "intent", "the intent file (the part's own supply draw)")
                   if iv else Param(f"heat:{ctrl}", "I_q_A", typ, lo, hi, "A", "prior",
                                    "a switching converter's no-load input current (quiescent, pulse-skipping; "
                                    "class range 1 uA .. 10 mA); state parts.%s.I_A" % ctrl))
    return out


def switching_loss(V, IL, v):
    """A hard-switched cell's switching loss (W): 1/2 V I_L t f_sw over the time t in which the switch carries current and voltage at
    once, plus the switch node's charge. t is the ledger's t_overlap_s where an external switch's gate charge gives it (the current's
    and the voltage's time at both edges, haslam.parts.commutation). For a switch inside a converter no such data exist: t is then 2 t_i, the
    current's two edges, and the voltage's transition at the gate's plateau is left out (the evaluation says so). The switch
    node's charge, V I_L t_v f_sw with t_v = C_sw V / I_L (haslam.excite.params' law), i.e. C_sw V^2 f_sw, at the
    current the cell carries here. The ledger's t_v interval spans C_sw V / I over the whole current interval,
    the heat band then sets I_L to the rail's sustained demand, so a corner's light-load
    t_v (microseconds) times that current read watts in a small buck (solar-small's TPS62933: 1573 C)."""
    # the switch commutes the bus's magnitude, so a -12 V cell heats its controller as a +12 V one does (the
    # signed bus made it a negative loss)
    V = abs(V)
    f = v.get("f_sw_Hz", 1e6)
    C = v.get("C_sw_F")
    edge = C * V * V if C is not None else V * IL * v.get("t_v_s", 1e-9)
    if "t_overlap_s" in v:
        return V * IL * v["t_overlap_s"] / 2 * f + edge * f
    return V * IL * v.get("t_i_s", 3e-9) * f + edge * f


def part_draws(P, n, seed):
    """The board's unidentified switches and rectifiers at each corner (haslam.excite.beliefs.Parts), from the cells' ledger P: the same
    whichever band asks. Their harm is the watts they make, conduction I^2 R_on D in the switch and V_f I (1 - D) in the rectifier, and switching,
    summed over the cells."""
    cells = [ps for ps in P.values() if any(p.unknown for p in ps.values())]

    def watts(pt):
        total = 0.0
        for ps in cells:
            v = {p.name: pt[(p.subject, p.name)] for p in ps.values()}
            I = v.get("I_A", 0.0)
            total += I ** 2 * v.get("R_on_ohm", 0.0) * v.get("D", 0.5) + I * v.get("V_f_V", 0.0) * (1 - v.get("D", 0.5)) + switching_loss(v.get("V_V", 0.0), I, v)
        return total
    return Parts([p for ps in cells for p in ps.values()], n, seed, watts)


def recorded_inputs(dcp, P, heat_params):
    """{(subject or source, name)} of the loss inputs that are stated or recorded, not assumed: part_heat's efficiency cap leaves what they give alone."""
    known = {(p.subject, p.name) for p in heat_params if p.source != "prior"}
    for f in dcp.feeds.values():
        for src in (f["cell"]["src"], f["cell"].get("src2")) if f["kind"] == "cell" else ():
            known |= {(src, p.name) for p in (P.get(src) or {}).values() if p.source != "prior"}
    return known


def part_heat(bd, dcp, cv, val, inj, ac_parts=None, losses=None, tsens=None, recorded=(), evidence=None):
    """{part ref: W} at one corner. cv: the DC band's corner (haslam.excite.dc); val: {(subject, name): value}
    of the heat parameters; inj: the DC flow's injections at this corner. losses: a dict that gets each
    part's loss alone (the heat without the loads' own consumption, which is the board's purpose, not a loss).
    recorded: recorded_inputs. Optional evidence receives cell inputs and allocations before temperature feedback."""
    from . import dc as DC
    out = {}

    def add(ref, w, loss=True):
        if ref and w > 0:
            out[ref] = out.get(ref, 0.0) + w
            if loss and losses is not None:
                losses[ref] = losses.get(ref, 0.0) + w

    def drop(f, I):
        """The drop (V) at I amperes of a linear feed that is no regulator and has no resistance in the circuit."""
        kind = bd.part_kind.get(f["ref"], ("",))[0]
        if kind == "diode":
            return val.get((f"heat:{f['ref']}", "V_f_V"), V_F[1])
        # a load switch's channel: I^2 R_on (the facts' rail voltages are rounded, not its drop)
        return I * val.get((f"heat:{f['ref']}", "R_on_ohm"), R_ON[1]) if kind == "transistor" else 0.0
    xs, left = DC.load_currents(dcp, cv), DC.left_volts(dcp, cv, drop)

    def volts(ld):
        """The load's voltage, less what the parts that feed its rails drop."""
        return DC.load_volts(dcp, ld) - sum(DC.rail_mag(dcp, r) - left[r] for r in (ld["rail"], ld.get("ret")) if r in left)

    for ld, x in zip(dcp.loads, xs):
        pk = bd.part_kind.get(ld["ref"], ("", None))
        if ld.get("series_R"):
            remaining = x * volts(ld)
            for ref, ohms in ld["series_R"].items():
                add(ref, x*x*ohms)
                remaining -= x*x*ohms
            add(ld["ref"], remaining, loss=False)
        elif "own_share" in ld:                          # a motor driver: its own current, all of it where the motor's gave way
            add(ld["ref"], min(x, cv.get(ld["key"], x) * ld["own_share"]) * volts(ld), loss=False)
        elif not ld.get("pass_through") and not ld.get("off_board") and pk[0] != "connector" and (pk[1] if len(pk) > 1 else None) not in PASS_ON:
            add(ld["ref"], x * volts(ld), loss=False)
    # One switch conducts on each physical output. A paired winding
    # contributes two half paths, never a full HS+LS path per output.
    for source,(ref,_) in getattr(dcp,"bridge_legs",{}).items():
        leg = cv.get(source,{})
        if "R_path_ohm" in leg:
            add(ref,.5*leg["R_path_ohm"]*leg["I_A"]**2)
    for sl in getattr(dcp, "self_loads", []):
        # a part powered from off the board (its own USB): its own draw at its rail's voltage, all heat
        add(sl["ref"], cv.get(sl["key"], 0.0) * DC.rail_mag(dcp, sl["rail"]), loss=False)
    for r, f in dcp.feeds.items():
        if f["kind"] == "cell":
            c = f["cell"]
            v = cv.get(c["src"]) or {}
            # the cell's ledger corner (haslam.excite.params); a corner without V_V reads the fed rail's brief volts
            IL, D, V = v.get("I_A", 1.0), min(max(v.get("D", 0.5), 0.02), 0.98), v.get("V_V")
            V = DC.rail_mag(dcp, r) if V is None else V      # a floating output has no volts of its own to ground
            if "I_q_A" in v:
                # its rail has no load (heat.evaluate): the converter idles; its controller draws its quiescent
                # current from the input and turns all of it into heat (it delivers nothing)
                # in magnitude: on a -12 V input the signed product was negative and add() dropped it
                vin = abs(dcp.volts.get(c.get("vin")) or V)
                add(c["ctrl"], vin * v["I_q_A"])
                if evidence is not None:
                    evidence.append(dict(rail=r, source=c["src"], model="idle", vin_V=vin, iq_A=v["I_q_A"],
                                         allocated_W={c["ctrl"]: vin * v["I_q_A"]}))
                continue
            src = c["src"]
            ron_at = (src, "R_on_ohm") if "R_on_ohm" in v else (f"heat:{c['ctrl']}", "R_on_ohm")
            ron = v.get("R_on_ohm", val.get(ron_at, R_ON[1]))
            # each switch conducts I_L at its own R_on: the cell's stated or tabled one (main switch R_on, synchronous
            # R_sync), else the external FET's own parameter, else the controller's (an integrated switch).
            # I_L^2 D and I_L^2 (1 - D) include both the average and the alternating part of the pulsed channel currents
            sws = switch_parts(c, D)

            def r_on(ref, key=None):
                """(ohm, is it recorded): the cell's own value `key`, else the part's, else the main switch's."""
                if key in v:
                    return v[key], (src, key) in recorded
                at = (f"heat:{ref}", "R_on_ohm")
                return (val[at], at in recorded) if at in val else (ron, ron_at in recorded)
            r_main, r_sync = r_on(sws[0][0], "R_on_ohm"), r_on(sws[-1][0], "R_sync_ohm")
            legs = [IL ** 2 * r_main[0] * D, 0.0 if c["rect"] else IL ** 2 * r_sync[0] * (1 - D)]
            fixed = [w * known for w, (_, known) in zip(legs, (r_main, r_sync))]      # W of recorded resistances, which no prior caps
            chan = legs
            if len(sws) == 1:
                chan, fixed = [sum(legs)], [sum(fixed)]
            cond = sum(chan)
            top = c.get("top") or c["cls"]
            I_out = CV.output_from_inductor(top, IL, D)
            vo = abs(dcp.volts.get(r) or 0.0) or None              # magnitudes: dcp.volts carries the rail's sign
            if f.get("eta") and vo:
                # the facts state the converter's efficiency: its loss is (1/eta - 1) P_out (the DC flow's input
                # current is P_out / eta, haslam.excite.dc), the rectifier's V_f I share of it at the rectifier;
                # the class priors (R_on, C_sw up to 1.3 nF) read a 1 W loss in a 1.4 W converter of 80-93 %
                eta = cv.get((f["eta"].subject, "eta"), f["eta"].typ)
                if c["cls"] == "buckboost":
                    I_out = IL / max(1.0, DC._ratio(dcp, r, cv))
                loss = max(1 / eta - 1, 0.0) * vo * I_out
                rw = 0.0
                if c["rect"]:
                    rw = min(loss, val.get((f"heat:{c['rect']}", "V_f_V"), V_F[1]) * CV.rectifier_current(top, IL, D))
                    add(c["rect"], rw)
                # the stated efficiency counts every loss of the converter, its inductor's winding too; that one is
                # heat at the inductor already (lumped_heat, I_L^2 DCR from the DC flow), so the controller takes the
                # rest. Counted at both, a 5 V 2 A converter at eta 0.9 put 1.31 W into the board for its 1.11 W loss
                lw = min(loss - rw, IL ** 2 * winding_R(bd, c.get("ind")))
                # the stated loss has no breakdown into conduction and switching: the switches share it by the time
                # each conducts (switch_parts), after the controller's own draw, which it includes
                boosting = False
                if c.get("ext"):
                    boosting = vo > (abs(dcp.volts.get(c["vin"]) or 0.0) or vo)
                    vb = cv.get(c.get("src2")) if boosting else None
                    sws = switch_parts(c, min(max((vb or v).get("D", 0.5), 0.02), 0.98), boosting)
                ow = min(loss - rw - lw, own_draw(c, val, v.get("f_sw_Hz", 1e6), boosting))
                add(c["ctrl"], ow)
                allocated = {c["ctrl"]: ow} if ow else {}
                for ref, kc, _ in sws:
                    w_ = kc * (loss - rw - lw - ow)
                    allocated[ref] = allocated.get(ref, 0.0) + w_
                    add(ref, w_)
                if evidence is not None:
                    evidence.append(dict(rail=r, source=c["src"], model="efficiency", eta=eta, duty=D,
                                         output_A=I_out, output_V=vo, total_W=loss, winding_credit_W=lw,
                                         rectifier=c["rect"], rectifier_W=rw, allocated_W=allocated))
                continue
            active, boosting = c["src"], False
            if c["cls"] == "buckboost":
                # a 4-switch buck-boost: one switch of each leg is on at any time (two R_on in the inductor's path);
                # the leg that switches is the input one bucking, the output one boosting (its own cell's values)
                vi = abs(dcp.volts.get(c["vin"]) or 0.0) or None
                boosting = bool(vo and vi and vi < vo and c.get("src2"))
                if boosting:
                    active = c["src2"]
                    v = dict(cv.get(active) or {}, I_A=IL)
                    V = v.get("V_V", vo)
                sws = switch_parts(c, min(max(v.get("D", 0.5), 0.02), 0.98), boosting)
                legs = [(2 * IL ** 2 * kc * r, known) for ref, kc, _ in sws for r, known in (r_on(ref),)]
                chan, fixed = [w for w, _ in legs], [w * known for w, known in legs]
                cond = sum(chan)
                I_out = IL / max(1.0, DC._ratio(dcp, r, cv))
            w_c = cond + switching_loss(V, IL, v)
            w_r = val.get((f"heat:{c['rect']}", "V_f_V"), V_F[1]) * CV.rectifier_current(top, IL, D) if c["rect"] else 0.0
            # a working converter: the switches' assumed losses are held to what the efficiency prior of a switching regulator
            # without a cell model allows (haslam.excite.dc.ETA, its low end). The class priors' corners alone (C_sw 1.3 nF, a 48 V
            # bus guessed for a 13.5 V input, 2 MHz) read 6 W in a 3.3 V, 0.35 A buck: 1332 C at its junction. A loss that recorded
            # values give stands, and so does the diode's V_f I: no guess there runs away, and a 1.2 V output with a 0.5 V diode is
            # well below that efficiency (the cap took a quarter of an SS14's 0.49 W, and more at the high corner than at the typical)
            cap = (1 / DC.ETA[0] - 1) * vo * I_out if vo and I_out > 0 else None
            raw = cond, w_c - cond
            k_s = all((active, q) in recorded for q in ("V_V", "t_i_s", "C_sw_F", "f_sw_Hz"))
            guess = cond - sum(fixed) + (0.0 if k_s else raw[1])
            k = min(1.0, cap / guess) if cap is not None and guess > 0 else 1.0
            chan = [f + k * (w - f) for w, f in zip(chan, fixed)]
            w_sw = raw[1] * (1.0 if k_s else k)
            # each switch takes its own conduction (the share of cond its on-time carries) and the main switch the
            # switching loss (it commutates; a synchronous FET turns on and off at its body diode's few hundred mV);
            # an integrated switch is the controller's. R_on(T) follows the part that conducts.
            alpha = val.get((f"heat:{c['ctrl']}", "R_on_tc_per_K"), R_ON_TC[1])
            ow = own_draw(c, val, v.get("f_sw_Hz", 1e6), boosting)       # at any load: not under the cap
            add(c["ctrl"], ow)
            allocated = {c["ctrl"]: ow} if ow else {}
            for (ref, _, main), w in zip(sws, chan):
                w_ = w + (w_sw if main else 0.0)
                allocated[ref] = allocated.get(ref, 0.0) + w_
                add(ref, w_)
                if tsens is not None and w > 0:
                    tsens.setdefault(ref, []).append((w, val.get((f"heat:{ref}", "R_on_tc_per_K"), alpha), R_ON_T_REF_C))
            add(c["rect"], w_r)
            if evidence is not None:
                evidence.append(dict(rail=r, source=c["src"], active_source=active, model="switch",
                                     topology=c["cls"], controller=c["ctrl"], external_bridge=bool(c.get("ext")),
                                     rail_input_V=dcp.volts.get(c.get("vin")), output_V=vo, output_A=I_out,
                                     inductor_A=IL, primary_duty=D, swing_V=abs(V), f_sw_Hz=v.get("f_sw_Hz", 1e6),
                                     t_i_s=v.get("t_i_s", 3e-9), t_overlap_s=v.get("t_overlap_s"), C_sw_F=v.get("C_sw_F"),
                                     fallback_t_v_s=None if "C_sw_F" in v else v.get("t_v_s", 1e-9),
                                     R_on_ohm=v.get("R_on_ohm", r_on(sws[0][0])[0]), alpha_per_K=alpha, reference_C=R_ON_T_REF_C,
                                     raw_conduction_W=raw[0], raw_switching_W=raw[1], raw_rectifier_W=w_r,
                                     cap_W=cap, scale=k, rectifier=c["rect"], rectifier_W=w_r,
                                     allocated_W=allocated))
            continue
        # the current it delivers into its rail: on a rail below ground the feed's output pads take current out of
        # the copper (a negative injection), so the sum is read in the rail's sign (signed, every negative
        # regulator's heat was skipped)
        I_out = DC._sign(dcp, r) * sum(inj.get(q, 0.0) for q in f.get("out") or [])
        if I_out <= 0:
            continue
        if f["kind"] == "linear":
            vi, vo = abs(dcp.volts.get(f["rin"]) or 0.0), abs(dcp.volts.get(r) or 0.0)
            kind = bd.part_kind.get(f["ref"], ("",))[0]
            if (not vi or not vo) and kind not in ("diode", "transistor"):
                continue            # its drop is unknown: not priced (unpriced_feeds says so), as the DC plan's own heat
            lost = drop(f, I_out) if kind in ("diode", "transistor") else max(left.get(f["rin"], vi) - left.get(r, vo), 0.0)
            if kind not in ("inductor", "ferrite", "resistor"):       # those dissipate in the DC copper model
                add(f["ref"], lost * I_out)
        elif f["kind"] == "switching":
            if not dcp.volts.get(r):
                continue            # its output power is unknown: not priced (unpriced_feeds)
            eta = cv.get((f["eta"].subject, "eta"), 0.85)
            add(f["ref"], (1 / eta - 1) * abs(dcp.volts.get(r) or 0.0) * I_out)
    for ref, w in (ac_parts or {}).items():
        add(ref, w)
    return out


def switch_parts(c, D, boosting=False):
    """[(part, share, is the main switch)] that a cell's switch losses heat: its external switch FETs where it has
    them, else the controller (an integrated switch). The main switch (a buck's high side, a boost's low side) conducts
    I_L for D, a synchronous rectifier FET (no rectifier diode) for 1 - D. These are on-time shares for allocating a
    stated efficiency's unsplit loss; where conduction is modelled separately each share also carries its own channel
    resistance. A 4-switch stage with external legs (c["ext"]) has two switches in the inductor's path at any time: bucking,
    the output leg's high side always and the input leg's two in turn; `boosting`, the input leg's high side always and
    the output leg's two in turn (D: the switching leg's). A controller driving external FETs dissipates its own
    draw only (own_draw), tens to hundreds of mW: with the switches' loss, obd-solar's 10-pin CN3767 (external PFET Q202) read
    1.36 W and 225 C."""
    D = min(max(D, 0.0), 1.0)
    e = c.get("ext")
    if e:
        on = [("in_high", 0.5, False), ("out_low", D / 2, True), ("out_high", (1 - D) / 2, False)] if boosting else \
            [("in_high", D / 2, True), ("in_low", (1 - D) / 2, False), ("out_high", 0.5, False)]
        return [(e.get(k) or c["ctrl"], w, main) for k, w, main in on]
    boost = (c.get("top") or c["cls"]) in ("boost", "boost_led")
    main, sync = (c.get("low"), c.get("high")) if boost else (c.get("high"), c.get("low"))
    main = main or c["ctrl"]
    if c.get("rect"):
        return [(main, 1.0, True)]
    sync = sync or c["ctrl"]
    if sync == main:
        return [(main, 1.0, True)]
    return [(main, D, True), (sync, 1.0 - D, False)]


def _switch_refs(c):
    """Every part switch_parts can heat for cell c."""
    return {ref for b in (False, True) for ref, _, _ in switch_parts(c, 0.5, b)}


def unpriced_feeds(bd, dcp):
    """[(rail, ref)]: linear and switching feeds whose loss part_heat cannot price because a rail's voltage is
    unknown. A linear regulator's drop V_in - V_out read an unknown output as 0 V (the whole input dropped: 0.5 W
    for 0.1 A from 5 V where its loads assumed a 3.3 V rail) and an unknown input as no loss; a switching one's
    (1/eta - 1) V_out I read 0. They are left out and named, not guessed."""
    out = []
    for r, f in sorted(dcp.feeds.items()):
        if f["kind"] == "linear" and not f.get("conducts") and bd.part_kind.get(f["ref"], ("",))[0] not in ("diode", "transistor", "inductor",
                                                                                   "ferrite", "resistor"):
            if not dcp.volts.get(f.get("rin")) or not dcp.volts.get(r):
                out.append((r, f["ref"]))
        elif f["kind"] == "switching" and not dcp.volts.get(r):
            out.append((r, f["ref"]))
    return out


def winding_R(bd, ref):
    """The DC resistance of the circuit model's inductor `ref` (0 without one)."""
    for e in getattr(getattr(bd, "circuit", None), "elems", None) or []:
        if e.name == ref and e.kind == "L":
            return float(e.z(1.0).real)         # at 1 rad/s: the winding capacitance in parallel is open
    return 0.0


def lumped_ratios(dcp, val):
    """{ref: factor} on the loss of each series part of a conducting feed at this corner: its resistance and its share of the rail's current
    here, over those the circuit was solved with. n parts side by side share the current by their conductance, so with R the
    part's and Rp the whole's the loss goes as Rp^2 / R; one part alone gives R over the solved R."""
    from . import dc as DC
    out = {}
    for f in dcp.feeds.values():
        if f.get("ohms"):
            k = (DC.series_ohm(f, val) / DC.series_ohm(f, {})) ** 2
            out.update({q: k * R / max(val.get((f"heat:{q}", "R_on_ohm"), R), 1e-6) for q, R in f["ohms"].items()})
    return out


def lumped_heat(net, x, kinds, least=0.0):
    """{lumped part name: W}: |I|^2 Re z(0) of the lumped branches of a DC solution x whose element kind
    (kinds: {name: kind}) is in haslam.excite.dc.LUMP_HEAT_KINDS (an inductor's winding, a ferrite, a shunt), of those
    that carry more than `least` amperes."""
    from . import dc as DC
    out = {}
    I = x[:net.n_br]
    for k, (_, _, q) in enumerate(net.lump):
        if kinds.get(q.name) not in DC.LUMP_HEAT_KINDS:
            continue
        w = abs(I[net.off["l"] + k]) ** 2 * q.z(0.0).real
        if abs(I[net.off["l"] + k]) > least and w > 0 and np.isfinite(w):
            out[q.name] = out.get(q.name, 0.0) + float(w)
    return out


def copper_heat(net, x, shape):
    """Q (L, ny, nx) W: I^2 R of every bar of a DC solution x (amperes in its first n_br entries), half to
    each of its two cells; vias half to each landing."""
    Q = np.zeros(shape)
    I = np.real(x[:net.n_br])
    # via segments, in Network's order (consecutive landings of one via, skipping shorted pairs)
    k = net.off["v"]
    for land in net.via_nodes:
        for (la, ca), (lb, cb) in zip(land[:-1], land[1:]):
            if int(net.node[ca]) == int(net.node[cb]):
                continue
            p = I[k] ** 2 * net.R[k]
            Q[ca] += p / 2
            Q[cb] += p / 2
            k += 1
    assert k == net.off["l"], (k, net.off["l"])
    for o, (dj, di) in (("x", (0, 1)), ("y", (1, 0))):
        f = net.fil[o]
        a0, n = net.off[o], len(f["a"])
        if not n:
            continue
        p = I[a0:a0 + n] ** 2 * net.R[a0:a0 + n]
        lay = np.zeros(n, np.int64)
        for l, subs in enumerate(net.sub_of):
            lay[np.isin(f["s"], subs)] = l
        np.add.at(Q, (lay, f["j"], f["i"]), p / 2)
        np.add.at(Q, (lay, f["j"] + dj, f["i"] + di), p / 2)
    return Q


TCR_TOL_K = 0.1         # maximum temperature error left at a certified steady state
TCR_MAX_IT = 40


def tcr_solve(th, Qp, Qc0, a0, t_sinks=None, tol=TCR_TOL_K, max_it=TCR_MAX_IT):
    """Temperature rise with hot copper (etc_solve without junction heat). Returns (T, Qc, info)."""
    T, _, Qc, _, info = etc_solve(th, Qp, Qc0, a0, t_sinks, tol=tol, max_it=max_it)
    return T, Qc, info


def etc_solve(th, Qp, Qc0, a0, t_sinks=None, pj=None, s=None, tol=TCR_TOL_K, max_it=TCR_MAX_IT):
    """Temperature rise with hot copper and hot parts. The copper's heat Qc0 (I^2 R at T_REF_C, per cell) grows with
    each cell's own temperature, Qc = Qc0 (a0 + ALPHA_CU T), a0 = 1 + ALPHA_CU (T_amb - T_REF_C), at the DC flow's
    current pattern (its redistribution toward cooler parallel copper, a stabilizing second-order effect, is left
    out). Each junction's heat (th's junction nodes) is pj at the ambient plus s (W/K) times its own rise: a switch's
    conduction loss through R_on(T), an inductor winding's through its copper's TCR.
    Bound the loop gain independently of the initial temperatures. For a stable network, a weighted
    residual bound certifies the solution, including close to unity loop gain.
    Returns (T, T_J, Qc, junction heat, dict(iters, gain, converged, runaway, dT, dTJ))."""
    nj = len(th.junctions)
    pj = np.zeros(nj) if pj is None else np.asarray(pj, float)
    s = np.zeros(nj) if s is None else np.asarray(s, float)
    Qc0 = np.where(th.substrate, Qc0, 0.0)
    d = MAT.ALPHA_CU * Qc0
    T0, TJ0 = th.solve_j(Qp + a0 * Qc0, pj, t_sinks)
    T, TJ = T0, TJ0

    def out(it, gain, converged, runaway):
        return (T, TJ, a0 * Qc0 + d * T, pj + s * TJ,
                dict(iters=it, gain=gain, converged=converged, runaway=runaway,
                     dT=float(np.max(T - T0)), dTJ=float(np.max(TJ - TJ0)) if nj else 0.0))

    if not np.any(d) and not np.any(s):
        return out(0, 0.0, True, False)

    def largest(a, b):
        return float(np.maximum(np.max(np.abs(a)), np.max(np.abs(b)) if nj else 0.0))

    abs_s = np.abs(s)
    nonnegative = np.all(s >= 0)
    weight, weight_j = np.ones(T.shape), np.ones(TJ.shape)
    gain, it = 0.0, 0
    for it in range(1, max_it + 1):
        image, image_j = th.solve_j(d * weight, abs_s * weight_j)
        # A^-1 D is similar on the heated nodes to the symmetric D^1/2 A^-1 D^1/2.
        # The Rayleigh quotient is a lower bound. The weighted infinity norm is an upper bound.
        bound = largest(image / weight, image_j / weight_j) * (1 + 1e-8)
        if not np.isfinite(bound):
            break
        dw, sw = d * weight, abs_s * weight_j
        gain = float((np.sum(dw * image) + np.sum(sw * image_j)) /
                     (np.sum(dw * weight) + np.sum(sw * weight_j)))
        if not np.isfinite(gain):
            return out(it, 0.0, False, False)
        if nonnegative and gain > 1 + 1e-8:
            return out(it, gain, False, True)
        if bound < 1:
            weight_scale = largest(weight, weight_j)
            error = largest(T0 / weight, TJ0 / weight_j) * weight_scale * bound / (1 - bound)
            if error <= tol:
                return out(it, gain, True, False)
            # Solve for the correction so the original boundary temperatures remain in T0.
            dt, dtj = th.solve_shifted(d * T0, s * TJ0, d_cells=d, d_j=s)
            T, TJ = T0 + dt, TJ0 + dtj
            rt, rj = th.solve_j(d * T, s * TJ)
            residual = largest((rt - dt) / weight, (rj - dtj) / weight_j)
            error = residual * weight_scale / (1 - bound)
            return out(it, gain, error <= tol, False)
        scale = largest(image, image_j)
        weight = np.where(image > 0, np.maximum(image / scale, 1e-12), 1.0)
        weight_j = np.where(image_j > 0, np.maximum(image_j / scale, 1e-12), 1.0)
    return out(it, gain, False, False)


def _net_factors(m, Qc, Qc0):
    """{net: its copper loss at temperature over its loss at T_REF_C} (nets with copper heat)."""
    out = {}
    for k, name in enumerate(m.nets):
        sel = m.lab == k
        q0 = float(Qc0[sel].sum())
        if q0 > 0:
            out[name] = float(Qc[sel].sum()) / q0
    return out


def cell_current_param(P, src):
    """The cell's I_A ledger parameter (haslam.excite.params), or None."""
    return next((p for p in (P.get(src) or {}).values() if getattr(p, "name", "") == "I_A"), None)


def idle_cells(bd, cell_out):
    """The converter cells that idle: their rail has no load at all and their controller is no charger (a
    charger's load is its battery, which no rail load stands for: buildacubesat's BQ25306). A cell's stated I_A
    (the facts' cells.<id>.I_A) is its operating range, not a load (a 0.6 .. 2 A buck feeding nothing)."""
    out = []
    for cell, demand in {id(v[0]): v for v in cell_out.values()}.values():
        sub = (tuple(bd.part_kind.get(cell.get("ctrl")) or ("",)) + (None,))[1]
        if demand <= 0 and sub != "charger":
            out.append(cell)
    return out


def cell_points(dcp, srcs, cps, own, cell_out, nlc, idle=(), P=None):
    """Each corner's DC point (own[c], the cells' values cps[name][c]) with each converter cell's inductor current
    set from its rail's sustained demand (cell_out: {cell source: (cell, A)}); an idle cell (idle: idle_cells)
    carries none and takes its controller's quiescent current I_q_A from nlc[c] (noload_params' corners); another
    cell whose rail has no load (a charger: its battery) takes the low end of its ledger range (P).
    Returns (the corners' points, {controller: [(I_L / I_L ledger)^2 per corner]}, its hot-loop losses' scale)."""
    from . import dc as DC
    ncp = len(own)
    cvs, ac_scale = [], {}
    for c in range(ncp):
        cv = dict(own[c])
        for s in srcs:
            if s.kind == "cell":
                cv[s.name] = {k[1]: v for k, v in cps[s.name][c].items()}
                cell, demand = cell_out.get(s.name, (None, 0.0))
                il0 = cv[s.name].get("I_A")
                if cell is None or il0 is None:
                    continue
                if demand > 0:
                    D = min(max(cv[s.name].get("D", 0.5), 0.02), 0.98)
                    if cell["cls"] == "buckboost":
                        il = demand * max(1.0, DC._ratio(dcp, cell["vout"], cv)) if cell["vout"] in dcp.feeds else demand
                    else:
                        il = CV.inductor_from_output(cell.get("top") or cell["cls"], demand, D)
                    # no more than its operating range's top (the DC flow current-limits its loads there too)
                    il = min(il, (dcp.feeds.get(cell["vout"]) or {}).get("I_hi") or il)
                elif any(cell is x for x in idle):
                    il = 0.0
                    if s.name == cell["src"] and (f"heat:{cell['ctrl']}", "I_q_A") in nlc[c]:
                        cv[s.name]["I_q_A"] = nlc[c][(f"heat:{cell['ctrl']}", "I_q_A")]
                else:
                    pi = cell_current_param(P or {}, s.name)
                    il = pi.lo if pi is not None else il0
                cv[s.name]["I_A"] = il
                if il0 > 0:
                    # every part of the cell takes its harmonic heat at this current: its controller, and the capacitors
                    # and switches of its loop (wideband's ac_parts are keyed by every part; only the controller's
                    # scaled, an input capacitor's ESR heat stayed at the ledger's current, an idle cell's too)
                    for ref in {cell.get("ctrl")} | set(cell.get("parts") or ()):
                        if ref:
                            ac_scale.setdefault(ref, [1.0] * ncp)[c] = (il / il0) ** 2
        cvs.append(cv)
    return cvs, ac_scale


def sustained_load_corner(bd, dcp, intent, corner):
    """Set the load currents for a thermal operating point, retaining the other corner parameters."""
    sustained = dict(corner)
    exports = {ld["key"] for ld in dcp.loads if ld.get("key") and bd.part_kind.get(ld["ref"], ("",))[0] == "connector"}
    share_of = {ld["key"]: ld.get("part_share", 1.0) for ld in dcp.loads if ld.get("key")}
    for p in dcp.params:
        if p.name != "I_A" or not str(p.subject).startswith("dc:"):
            continue
        ref, rail = p.subject[3:].rsplit("@", 1)
        key = (p.subject, p.name)
        iv = sustained_A(intent, ref, rail, share_of.get(key, 1.0))
        if iv is not None:
            sustained[key] = min(max(iv, p.lo), p.hi)
        elif key in exports and p.source == "prior":
            sustained[key] = p.typ
    return sustained


def _substrate_mask(m, board):
    from shapely.ops import unary_union
    from haslam.board import transform
    from haslam.place.legalize import hole_shape

    outline = unary_union(getattr(board, "outline", None) or [])
    active = np.ones(m.lab.shape[1:], bool) if outline.is_empty else m.cells_in(outline)
    for fp in board.footprints:
        for p in fp.pads:
            if p.kind == "np_thru_hole" and p.drill:
                hole = transform.place_geom(hole_shape(p), fp.x, fp.y, fp.rot, fp.side)
                active &= ~m.cells_in(hole)
    return active


def evaluate(bm, b, bd, dcp, P, net_dc, op_dc, cps, srcs, n_corners, seed, tot, notes, intent=None, ac_parts=None,
             log=print, ledger=None, obs_out=None, power_out=None, system=None, tcr_out=None, evidence_out=None, keep=None):
    """Thermal harms per part at every corner, added into the per-corner totals. ac_parts: {ref: [W per
    corner]} from the switching harmonics. obs_out: a list that gets haslam.intent observations: each
    dissipating part's junction temperature (temp.junction, C), its rise above that corner's ambient (temp.rise, K)
    and its loss (loss.part, W) per corner.
    power_out: a dict that gets each part's sustained dissipation at the typical point (W: its loss, or what a
    load turns into heat), for the placer (operating facts parts.<ref>.P_sustained_W, write_part_power.py).
    keep: a dict that gets what haslam.excite.unknowns.heat_moves reads: each corner's points, currents and losses, and the
    heat network at the typical point and at the corner with the weakest cooling."""
    import time
    from haslam.em import solve as ES
    from haslam.em import thermal as TH
    from . import dc as DC
    from . import harm as HA
    t0 = time.time()
    for feed in dcp.feeds.values():
        if feed["kind"] != "cell":
            continue
        cell = feed["cell"]
        if len(switch_parts(cell, .5)) < 2:
            continue
        if feed.get("eta") and dcp.volts.get(cell["vout"]):
            notes.append(f"{cell['src']}: efficiency gives no device breakdown; residual switch heat split by on-time")
        elif "R_sync" not in P.get(cell["src"], {}):
            notes.append(f"{cell['src']}: no separate synchronous R_on in the thermal ledger; "
                         "assumed equal to the main switch for conduction heat")
    ncp = n_points(n_corners)
    own = corners(dcp.params, n=n_corners, seed=seed + 1) if dcp.params else [{} for _ in range(ncp)]
    # a package's thermal time constant is seconds: its temperature follows the sustained draw, not a
    # radio's transmit burst or a boot peak, so the loads' currents sit at their typical point here (the
    # corners still span cooling, ambient, theta and the converters' operating points; the DC band keeps
    # the peaks for drop and heating of the copper)
    # A connector's export current that nothing states (haslam.excite.dc.EXPORT_SHARE, 1 % of its rating) is
    # not evidence of heat: a header's 3V3 pin usually feeds a sensor. Temperatures take such exports at that
    # typical value, not the DC band's top, so a guess cannot make a regulator overheat; a stated one counts.
    sustained = sustained_load_corner(bd, dcp, intent, own[0])
    for c in range(len(own)):
        own[c] = dict(own[c])
        own[c].update({k: v for k, v in sustained.items() if k[1] == "I_A" and str(k[0]).startswith("dc:")})
    # A converter cell's current is what its rail's loads sustain, not its own class prior or a guessed
    # operating point (a 600 mA buck feeding a microcontroller was heated as if it carried 2 A). Loads count at
    # their sustained draw (connector exports nobody states at 1 % of their rating); a cell whose rail has no
    # load at all and that is no charger (idle_cells; a charger's load is its battery) carries no inductor
    # current: it idles and its controller dissipates V_in I_q (noload_params), not
    # the class switching priors at a guessed current (the low end of its ledger range heated robertpheller's U401
    # at 510 mW instead of 42 mW once its rail lost its loads). Its hot-loop losses (ac_parts) scale with the
    # current squared.
    def load_amps(ld):
        if ld.get("key"):
            return sustained.get(ld["key"], 0.0)
        iv = sustained_A(intent, ld["ref"], ld["rail"], ld.get("part_share", 1.0))
        if iv is not None:
            return iv
        return ld.get("prior", 0.0)          # a connector's prior is already its unstated export (EXPORT_SHARE)
    cell_out = {}
    for f in dcp.feeds.values():
        if f["kind"] == "cell":
            cell_out[f["cell"]["src"]] = (f["cell"], rail_demand(dcp, f["cell"]["vout"], load_amps))
            if f["cell"].get("src2"):          # a buck-boost's output leg carries the same inductor current
                cell_out[f["cell"]["src2"]] = cell_out[f["cell"]["src"]]
    idle = idle_cells(bd, cell_out)
    nlp = noload_params(dcp, idle, intent)
    nlc = corners(nlp, n=n_corners, seed=seed + 3) if nlp else [{}] * ncp   # own samples: the others stay as they were
    cvs, ac_scale = cell_points(dcp, srcs, cps, own, cell_out, nlc, idle, P)
    text, values = part_texts(b, intent)
    hp = params(bd, dcp, P, intent, text, rectified_A(bd, dcp, cvs[0]), {fp.ref: fp.fields for fp in b.footprints}, values)
    for p in hp + nlp if ledger is not None else []:
        ledger.add(p)
    hc = corners(hp, n=n_corners, seed=seed + 2, parts=part_draws(P, n_corners, seed))
    known = recorded_inputs(dcp, P, hp)
    # what a series part leaves its loads, and the most they may draw, follow from the same resistance as its loss
    cvs = [{**cv, **{(f"heat:{q}", "R_on_ohm"): hc[c][f"heat:{q}", "R_on_ohm"] for f in dcp.feeds.values() for q in f.get("ohms") or ()
                     if (f"heat:{q}", "R_on_ohm") in hc[c]}} for c, cv in enumerate(cvs)]
    if ac_parts:
        ac_parts = {k: [w * ac_scale.get(k, [1.0] * ncp)[c] for c, w in enumerate(v)] for k, v in ac_parts.items()}
    m = bm.m
    up = unpriced_feeds(bd, dcp)
    if up:
        notes.append("thermal: loss not computed (a rail's voltage is unknown; state nets.<rail>.V_V): "
                     + ", ".join(f"{ref} feeding {r}" for r, ref in up))
    injs = [{q: a for q, a in DC.injections(dcp, cv).items() if q in m.terminals} for cv in cvs]
    from .evaluate import _solver_line, _solver_row
    t_band = time.time()
    if any(injs):
        res = ES.potentials_many(m, injs, 0.0, net=net_dc, op=op_dc, light=True,
                                 system=system.pop("sys", None) if isinstance(system, dict) else system)
        log("solver: " + _solver_line(_solver_row(0.0, res, time.time() - t_band, band="heat")))
    else:
        # no DC flow in the copper (only self-powered parts dissipate): no copper heat, nothing to factor
        res = [({}, dict(net=net_dc, x=np.zeros(net_dc.n_br)))] * len(injs)
    if any(V is None for V, _ in res):
        notes.append("thermal: the DC flow does not close in the copper; temperatures not computed")
        return []
    gaps = list(b.stackup.gaps) if len(b.stackup.gaps) == len(m.layers) - 1 else [1.6 / max(len(m.layers) - 1, 1)] * (len(m.layers) - 1)
    substrate = _substrate_mask(m, b)
    if not substrate.any():
        notes.append("thermal: no substrate cells resolved; temperatures not computed")
        if tcr_out is not None:
            tcr_out["incomplete"] = True
        return []
    kinds = {e.name: e.kind for e in bd.circuit.elems}
    pads_of = {}
    for t, cells in m.terminals.items():
        ref = t.rsplit(".", 1)[0]
        pads_of.setdefault(ref, []).extend((l, j, i) for l, j, i in cells if substrate[j, i])
    # heat sinks under a region of a face: their cells, on that face's layer
    L_, ny, nx = m.lab.shape
    names = [getattr(l, "name", "") for l in m.layers]
    regions = []
    for k, hs in enumerate(heatsinks(intent)):
        if hs.get("part"):
            continue
        side = (hs.get("side") or "bottom").lower()
        li = names.index("B.Cu" if side.startswith("b") else "F.Cu") if ("B.Cu" if side.startswith("b") else "F.Cu") in names \
            else (L_ - 1 if side.startswith("b") else 0)
        mask = np.zeros((ny, nx), bool)
        r = hs.get("region", "board")
        if isinstance(r, list) and len(r) == 4:
            j0, i0 = m.cell(min(r[0], r[2]), min(r[1], r[3]))
            j1, i1 = m.cell(max(r[0], r[2]), max(r[1], r[3]))
            mask[max(j0, 0):max(j1 + 1, 0), max(i0, 0):max(i1 + 1, 0)] = True
        else:
            mask[:] = True
        mask &= substrate
        if mask.any() and ((f"heat:sink{k}", "G_W_K") in hc[0] or (f"heat:sink{k}", "h_W_m2K") in hc[0]):
            # the sink's temperature in C: 0 C or below is a temperature too (_rng takes positive values only, and a
            # chilled plate at 0 C or -10 C fell back to ambient)
            regions.append((k, li, mask, intent_value({"s": {"h": hs}}, "s", "h", "T_C")))
    if regions:
        notes.append("thermal: heat sinks under " + ", ".join(f"{int(mk.sum())} cells of {names[li] or li}" for _, li, mk, _ in regions))
    part_sinks = {hs["part"] for hs in heatsinks(intent) if hs.get("part")}
    # thermal reliefs between pads and their pours (haslam.em.kicad.BoardMesh.reliefs, from KiCad's refill): the gap
    # carries no copper, each spoke is k_cu t w / gap
    cut, links, relieved = [], [], {}
    for rl in (bm.reliefs() if hasattr(bm, "reliefs") else []):
        li = rl["layer"]
        cut.append((li, m.cells_in(rl["ring"])))
        t_m = m.layers[li].t * 1e-3
        G = 0.0
        for w, a, z in rl["spokes"]:
            links.extend(TH.spoke_links(m, li, w, a, z, rl["gap_mm"]))
            G += TH.K_CU * t_m * w / rl["gap_mm"]
        ref = rl["token"].rsplit(".", 1)[0]
        relieved.setdefault(ref, []).append((rl["token"], rl["layer_name"], len(rl["spokes"]), G))
    if relieved:
        notes.append(f"thermal: {sum(len(v) for v in relieved.values())} pad(s) of {len(relieved)} part(s) join their pour "
                     f"through thermal reliefs (spokes priced as k_cu t w / gap)")
    # each part's own area (mm2): its datasheet's body (the intent's parts.<ref>.body_mm2), else the largest of
    # its courtyard, body outline and pad span
    from shapely.ops import unary_union
    areas = {}
    for fp in b.footprints:
        iv = intent_value(intent, "parts", fp.ref, "body_mm2")
        if iv:
            areas[fp.ref] = iv[0]
            continue
        a = max((unary_union(g).area if g else 0.0) for g in (fp.courtyard, fp.body))
        cells = pads_of.get(fp.ref) or []
        if cells:
            js, is_ = [q[1] for q in cells], [q[2] for q in cells]
            a = max(a, (max(js) - min(js) + 1) * (max(is_) - min(is_) + 1) * m.pitch ** 2)
        areas[fp.ref] = a
    U, Tj, Rj, Lp, La = {}, {}, {}, {}, {}
    # every corner's heat first: the network carries one junction node per part that dissipates at any corner
    per = []
    records = []
    for c in range(ncp):
        val = hc[c]
        V, info = res[c]
        Qc0 = copper_heat(info["net"], info["x"], m.lab.shape) * substrate       # I^2 R at T_REF_C
        lc, ts = {}, {}
        start = len(records)
        heat = part_heat(bd, dcp, cvs[c], val, injs[c], {k: v[c] for k, v in (ac_parts or {}).items()}, losses=lc,
                         tsens=ts, recorded=known, evidence=records if evidence_out is not None else None)
        for row in records[start:]:
            row["corner"] = c
        # the lumped parts' own DC loss at their pads (part_heat leaves inductors, ferrites and resistors
        # to the copper model, whose bars and vias alone never counted them): each is that part's own loss (loss.part),
        # which the copper's loss leaves out (haslam.excite.dc.observe). A winding's resistance rises with its temperature
        # (copper TCR from T_REF_C)
        # (a part that no current flows through carries the solve's rounding: no loss of its own to report)
        ratios = lumped_ratios(dcp, val)
        carry = lumped_heat(info["net"], info["x"], kinds, DC.EPS * max((abs(a) for a in injs[c].values()), default=0.0))
        for ref, w in lumped_heat(info["net"], info["x"], kinds).items():
            w *= ratios.get(ref, 1.0)
            heat[ref] = heat.get(ref, 0.0) + w
            if ref in carry:
                lc[ref] = lc.get(ref, 0.0) + w
            if kinds.get(ref) == "L":
                ts.setdefault(ref, []).append((w, MAT.ALPHA_CU, MAT.T_REF_C))
        per.append((Qc0, heat, lc, ts))
    jrefs = sorted({r for _, heat, _, _ in per for r, w in heat.items() if w > 0 and pads_of.get(r)})
    jk = {r: k for k, r in enumerate(jrefs)}
    npins_of = {}
    for t in m.terminals:
        npins_of[t.rsplit(".", 1)[0]] = npins_of.get(t.rsplit(".", 1)[0], 0) + 1

    def jlinks(val, h):
        """[(G junction to its pads, G junction to the ambient)] per junction at a corner: 1 / R_jp, and a second way
        out where the part has one (a heat sink on it: theta_JC + theta_CS + theta_SA; a module's own board, cooled
        from both faces: h x 2 x its area), in parallel."""
        out = []
        for ref in jrefs:
            R = val.get((f"heat:{ref}", "R_jp"), _theta_jb(npins_of.get(ref, 2))[0])
            ga = 0.0
            if ref in part_sinks and (f"heat:{ref}", "R_sink") in val:
                ga += 1.0 / val[(f"heat:{ref}", "R_sink")]
            if bd.part_kind.get(ref, ("",))[0] == "module" or areas.get(ref, 0.0) >= MODULE_AREA_MM2:
                ga += h * 2 * areas.get(ref, 0.0) * 1e-6
            out.append((1.0 / max(R, 1e-6), ga))
        return out
    th_cache = {}
    complete = True
    typical_power = {}
    weakest = min(range(ncp), key=lambda c: hc[c][("heat", "h_W_m2K")])
    extra = [0.0] * ncp           # the parts' loss at their junction temperature over the same at ambient (W)
    for c in range(ncp):
        val = hc[c]
        h = round(val[("heat", "h_W_m2K")], 3)
        Tamb = val[("heat", "T_amb_C")]
        sinks, t_sinks = [], []
        for k, li, mask, tc in regions:
            if (f"heat:sink{k}", "G_W_K") in val:
                G = val[(f"heat:sink{k}", "G_W_K")]
                sinks.append((li, mask * (G / mask.sum())))
            else:
                G = val[(f"heat:sink{k}", "h_W_m2K")]
                sinks.append((li, mask * (G * (m.pitch * 1e-3) ** 2)))
            t_sinks.append((tc[0] - Tamb) if tc else 0.0)
        jl = jlinks(val, h)
        # one factorization, at the first corner (the typical point); every other corner's cooling and junction links
        # differ by a small symmetric change and are solved on it by preconditioned CG
        if "base" not in th_cache:
            th_cache["base"] = TH.Thermal(m, gaps, h=h, sinks=sinks, cut=cut, links=links, substrate=substrate,
                                          junctions=[(pads_of[r], G, Ga) for r, (G, Ga) in zip(jrefs, jl)])
        th = th_cache["base"] if c == 0 else th_cache["base"].variant(h=h, sinks=sinks, junctions=jl)
        if keep is not None and c in (0, weakest):
            keep.setdefault("th", {})[c] = th
        Qc0, heat, lc, ts = per[c]
        for ref, w in lc.items():
            Lp.setdefault(ref, [0.0] * ncp)[c] = w
        # each junction's heat at the ambient, and how fast it grows with the junction's rise (W/K): a switch's
        # R_on(T) = R_on(T_ref) (1 + alpha (T - T_ref)), an inductor winding's copper likewise
        Pj = np.array([heat.get(r, 0.0) for r in jrefs])
        S = np.zeros(len(jrefs))
        for r, lst in ts.items():
            for w, a, tr in lst:
                if r in jk:
                    S[jk[r]] += w * a
                    Pj[jk[r]] += w * a * (Tamb - tr)
        a0 = 1.0 + MAT.ALPHA_CU * (Tamb - MAT.T_REF_C)
        T, TJ, Qc, Pjt, tcr = etc_solve(th, np.zeros(m.lab.shape), Qc0, a0, t_sinks, pj=Pj, s=S)
        complete &= tcr["converged"]
        if c == 0 and _CAPTURE.get("on"):
            _CAPTURE.update(th=th, T=T, TJ=TJ, S=S, jrefs=list(jrefs), Qc0=Qc0, m=m, converged=tcr["converged"])
        for r, lst in ts.items():
            t_j = Tamb + (float(TJ[jk[r]]) if r in jk else 0.0)
            hot = sum(w * a * (t_j - tr) for w, a, tr in lst)
            amb = sum(w * a * (Tamb - tr) for w, a, tr in lst)
            Lp.setdefault(r, [0.0] * ncp)[c] = lc.get(r, 0.0) + hot
            La.setdefault(r, [0.0] * ncp)[c] = lc.get(r, 0.0) + amb
            extra[c] += hot - amb
        if c == 0:
            typical_power = {**heat, **{r: float(Pjt[k]) for r, k in jk.items()}}
        if tcr_out is not None:
            q0 = float(Qc0.sum())
            tcr_out.setdefault("factor", [1.0] * ncp)[c] = float(Qc.sum()) / q0 if q0 > 0 else a0
            tcr_out.setdefault("a0", [1.0] * ncp)[c] = a0
            tcr_out.setdefault("net_factor", [{} for _ in range(ncp)])[c] = _net_factors(m, Qc, Qc0)
            tcr_out.setdefault("gain", [0.0] * ncp)[c] = tcr["gain"]
            tcr_out.setdefault("iters", [0] * ncp)[c] = tcr["iters"]
            tcr_out.setdefault("dT", [0.0] * ncp)[c] = tcr["dT"]
            if not tcr["converged"]:
                hot = _net_factors(m, Qc, Qc0)
                tcr_out.setdefault("runaway", []).append(dict(
                    corner=c, runaway=tcr["runaway"], gain=round(tcr["gain"], 3),
                    T_max_C=round(max(float(T.max()), float(TJ.max()) if len(TJ) else 0.0) + Tamb, 1), T_amb_C=Tamb,
                    copper_W_at_20C=round(float(Qc0.sum()), 4),
                    nets=[n for n, _ in sorted(hot.items(), key=lambda kv: -kv[1])[:6]],
                    parts=[jrefs[k] for k in np.argsort(-TJ)[:4]] if len(TJ) else []))
        for ref, k in jk.items():
            kind = bd.part_kind.get(ref, ("",))[0]
            Tmax = T_MAX.get(kind, 85.0)
            dT = float(TJ[k])
            U.setdefault(ref, [0.0] * ncp)[c] = dT / max(Tmax - Tamb, 1.0)
            Tj.setdefault(ref, [0.0] * ncp)[c] = Tamb + dT
            Rj.setdefault(ref, [0.0] * ncp)[c] = max(dT, 0.0)
    if not complete:
        notes.append("thermal: at least one corner has no certified steady-state temperature; thermal observations withheld")
        if tcr_out is not None:
            tcr_out["incomplete"] = True
            for r in tcr_out.get("runaway", []):
                why = "runaway" if r["runaway"] else "stability or accuracy unresolved"
                notes.append(f"thermal: {why} at corner {r['corner']} (loop gain estimate {r['gain']})")
        return []
    if evidence_out is not None:
        for row in records:
            i = row["corner"]
            refs = list(row["allocated_W"])
            if row.get("rectifier"):
                refs.append(row["rectifier"])
            # These totals may include other cells sharing a package.
            row["device_total_loss_W"] = {r: float(Lp[r][i]) for r in refs if r in Lp}
            row["junction_C"] = {r: float(Tj[r][i]) for r in refs if r in Tj}
        evidence_out.extend(records)
    if keep is not None:
        keep.update(hc=hc, cvs=cvs, injs=injs, lc=[p[2] for p in per], ts=[p[3] for p in per], jrefs=jrefs, Tj=Tj, loss=Lp)
    if power_out is not None:
        power_out.update(typical_power)
    if tcr_out is not None:
        tcr_out["part_extra_W"] = extra
    rows = []
    for ref, us in U.items():
        for c in range(ncp):
            tot[c] += HA.phi(us[c])
        rows.append(dict(observer=f"heat:{ref}", source="dc", kind="heat", u=us[0], u_lo=min(us), u_hi=max(us),
                         T_C=round(Tj[ref][0], 1), T_hi_C=round(max(Tj[ref]), 1),
                         basis=f"junction (its node in the board's network, joined to its pads through R_jp) against {T_MAX.get(bd.part_kind.get(ref, ('',))[0], 85.0):g} C"))
    if obs_out is not None:
        for ref, ts in Tj.items():
            kind = bd.part_kind.get(ref, ("",))[0]
            obs_out.append(dict(id="temp.junction", unit="C", values=[float(t) for t in ts], u=list(U[ref]),
                                scope=dict(kind="heat", observer=f"heat:{ref}", source="dc", part=ref, parts=[ref],
                                           part_kind=kind,
                                           reliefs=[dict(pad=t, layer=ly, spokes=n, G_W_K=round(G, 5))
                                                    for t, ly, n, G in relieved.get(ref, [])]),
                                reference=dict(value=T_MAX.get(kind, 85.0), basis=f"{kind or 'part'} class rating"),
                                label=f"junction temperature of {ref}"))
            QT.check(obs_out[-1])
            # the same junction's rise above the corner's ambient (Tj - T_amb): a bound that must hold at every
            # ambient (a sensor's self-heating error, "no more than 10 mK from board heat") is a rise, which an
            # absolute temp.junction bound can only fake at one ambient
            obs_out.append(dict(id="temp.rise", unit="K", values=[float(t) for t in Rj[ref]], u=[0.0] * ncp,
                                scope=dict(kind="heat", observer=f"heat:{ref}", source="dc", part=ref, parts=[ref],
                                           part_kind=kind),
                                reference=dict(value=None, basis="none: a rise is bounded by the intent"),
                                label=f"junction rise of {ref} above ambient"))
            QT.check(obs_out[-1])
        for ref, ws in Lp.items():
            obs_out.append(dict(id="loss.part", unit="W", values=[float(w) for w in ws], u=[0.0] * ncp,
                                scope=dict(kind="part_loss", observer=f"loss:{ref}", source="dc", part=ref, parts=[ref],
                                           **({"loss_at_ambient": [float(w) for w in La[ref]]} if ref in La else {})),
                                reference=dict(value=None, basis="none: a loss is priced, not bounded"),
                                label=f"dissipation of {ref} (switching, conduction, rectification, linear drop, series resistance)"
                                      + (" at its junction temperature" if ref in La else "")))
            QT.check(obs_out[-1])
    if tcr_out is not None and tcr_out.get("factor"):
        fs, gs = tcr_out["factor"], tcr_out["gain"]
        notes.append(f"thermal: copper resistance at each cell's temperature (TCR 0.393 %/K from 20 C, fixed point): "
                     f"copper loss x{fs[0]:.3f} at the typical corner, x{max(fs):.3f} at the worst; hot copper raised "
                     f"temperatures by up to {max(tcr_out.get('dT', [0.0])):.2f} K over copper at ambient; loop gain up to "
                     f"{max(gs):.3f} where measured (1 = thermal runaway)")
        ex = tcr_out.get("part_extra_W") or [0.0]
        if any(ex):
            notes.append(f"thermal: part losses at their junction temperature (switch R_on(T), inductor winding copper TCR, "
                         f"fixed point): +{ex[0] * 1e3:.2f} mW over the same parts at ambient at the typical corner, "
                         f"+{max(ex) * 1e3:.2f} mW at the worst")
    log(f"thermal: {len(U)} dissipating parts, {ncp} corners in {time.time() - t0:.1f}s")
    return rows


# copper_value: heat.evaluate keeps the typical corner's steady state here while copper_value runs it
_CAPTURE = {}


def value_maps(th, T, TJ, S, jrefs, parts, Qc0=None, m=None):
    """{objective: {layer: (raster (ny, nx), x0, y0, pitch)}} (haslam.stage.adjoint.sensitivity's shape) of a steady state:
    d objective / d(copper present) per cell, per mm^2 of copper.

        cost_W   W/mm^2: J = sum over `parts`' junctions of S_k T_J,k, the loss those parts add over themselves at ambient
                 (S_k = d loss / d T_J: a switch's R_on(T), a winding's copper TCR; heat.evaluate); negative where copper
                 lowers it, i.e. -value is what cutting that copper costs in the stage objective's unit
        T_J      K/mm^2: J = sum of `parts`' junction rises (the same map without the loss coupling; where S is 0 for
                 every part, cost_W is 0 and this is the temperature sensitivity)

    The derivative is the adjoint of the linearised steady state (A - diag(dQ/dT)) T = q, the copper's TCR and the parts'
    loss slopes on the diagonal, so the fixed point's feedback is in it; copper present on a cell adds k_cu t to its sheet
    conductance, priced to first order (dJ/dg k_cu t: it ranks cells; a whole cell toggled is a large step, so its exact
    change differs). Copper's effect on the DC current pattern (its I^2 R) is not in this map (haslam.stage.adjoint's loss)."""
    m = m or th.m
    ALPHA = MAT.ALPHA_CU
    sel = np.array([1.0 if r in parts else 0.0 for r in jrefs])
    S = np.asarray(S, float)
    dc = None if Qc0 is None else ALPHA * Qc0
    out = {}
    area = m.pitch ** 2
    for name, w in (("cost_W", S * sel), ("T_J", sel)):
        if not np.any(w):
            out[name] = {l.name: (np.zeros(th.shape[1:]), m.x0, m.y0, m.pitch) for l in m.layers}
            continue
        lam_c, _ = th.solve_shifted(np.zeros(th.shape), w, d_cells=dc, d_j=S)
        grad = th.sheet_gradient(T, lam_c) * th.g_cu[:, None, None] / area
        out[name] = {l.name: (grad[k], m.x0, m.y0, m.pitch) for k, l in enumerate(m.layers)}
    return out


def copper_value(board, cell, intent=None, b=None, fills=None, log=None):
    """The heat path's value of copper around a stage (value_maps) on the board at path `board`: the evaluator (scope
    "losses", its typical corner) run once, its steady state kept, one adjoint solve per objective. cell: the stage's id;
    its parts haslam.stage.terms.stage_parts. Returns value_maps' dict plus "parts" (the stage's refs among the junctions)
    and "S_W_K" ({ref: d loss / d T_J})."""
    from haslam.board.kicad_file import load
    from haslam.circuit.brief import build
    from haslam.stage.terms import stage_parts
    from .evaluate import evaluate
    bb = b if b is not None else load(str(board))
    st = next((x for x in build(bb, facts=False).get("structures") or [] if x.get("id") == cell), None)
    if st is None:
        raise KeyError(f"{cell}: no such cell")
    parts = stage_parts(bb, st)
    _CAPTURE.clear()
    _CAPTURE["on"] = True
    try:
        evaluate(str(board), b=b, fills=fills, intent=intent, scope="losses", drc=False, log=log or (lambda *a: None))
        cap = dict(_CAPTURE)
    finally:
        _CAPTURE.clear()
    if "th" not in cap:
        raise RuntimeError("copper_value: the evaluator computed no temperatures (no DC flow or heat band)")
    out = value_maps(cap["th"], cap["T"], cap["TJ"], cap["S"], cap["jrefs"], parts, cap["Qc0"], cap["m"])
    out["parts"] = sorted(r for r in cap["jrefs"] if r in parts)
    out["S_W_K"] = {r: float(cap["S"][k]) for k, r in enumerate(cap["jrefs"]) if r in parts}
    return out

