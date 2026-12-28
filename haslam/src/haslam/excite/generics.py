# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""What the parts library says of a part whose board text gives only a value and a body: from text to haslam.parts.generic and back
to SI values, each with its range and the words that go in the board's assumptions.

A part number the library holds is answered by its own record; what that leaves out, and every part without one, is an estimate over the
records of the class, a prior in the ledger that never replaces a recorded value. What the library refuses is absent here, and the caller
keeps its own class value for it."""
import re
from functools import lru_cache

from haslam.circuit import capacitors, values as V
from haslam.parts import generic as G
from haslam.parts import generic_joint, library

MARK = "GENERIC: "              # opens the source text of an estimate among looked-up facts: the ledger calls it a prior
STATED = "the board's text"
# A ceramic whose dielectric neither text nor part number tells. Of 14,597 boards' capacitors that do tell it, class 1 (C0G) are 97 % and more
# below 100 pF, 12-100 % by value from there to 680 pF (most of them in all), 30 % at 1 nF, 11-32 % up to 22 nF, 2 % and less beyond. So the
# commoner class changes at 1 nF, and the range covers both where either has more than the tail of a range (5 %).
CLASS2_FROM_UF = 1e-3
OPEN_UF = (1e-4, 2.2e-2)
HEIGHT_RX = re.compile(r"_H(\d+(?:\.\d+)?)mm|IND\w*?\d{4}X(\d{2,4})", re.I)      # L_12x12mm_H6mm; IPC-7351 INDPM7366X300 (0.01 mm)


GAP = MARK + "record "        # ... and of one that fills what the part's own record does not state


def source(src):
    """The ledger's source of a looked-up fact."""
    return "prior" if src.startswith(MARK) else "board" if src == STATED else "part_table"


# The estimates whose typical value stays the class value, because with whole series and with whole makers held out their own is not as good
# in both (tools/parts/generic_report.py qualify): {(kind, quantity): the facts of which one, once known, makes it as good}. They give their
# range alone. The 40 K current of an inductor is estimated only where its height is known: from value and side alone the typical value of
# haslam.excite.loads is as good.
RANGE_ONLY = {("inductor", "dcr_mohm"): {"side_mm"}, ("class 2 capacitor", "esl_nH"): set()}


def _si(e, unit, own=None):
    """(typical, low, high) of an estimate in SI units; own: the class value, the typical one where RANGE_ONLY says so."""
    typ, low, high = (v * unit for v in (e.typ, e.low, e.high))
    lifts = RANGE_ONLY.get((e.kind, e.quantity))
    coil = dict(e.kinds).get(G.COIL, 0) > .5            # (the class value is a power inductor's)
    if own and lifts is not None and not coil and not any(f in lifts for f, _ in e.facts):
        return own, min(low, own), max(high, own)
    return typ, low, high


def _span(v, unit, name):
    return f"{v[0] / unit:.3g} {name}" + (f" ({v[1] / unit:.3g} .. {v[2] / unit:.3g})" if v[1] < v[2] else "")


def _from(estimates):
    """The records behind some estimates, said once: the fewest any of them has."""
    e = min(estimates, key=lambda e: e.of)
    return f"assumed from {e.records} records of {e.of} series, {e.nearby}"


def record(kind, text, quantity, value, unit, root=library.ROOT):
    """(row, record, note) of the part number a board's text holds. Where the board states another `value` than that record has as its
    `quantity`, no record, and the note says so: the stated value stands."""
    hit = G.named(kind, text, root)
    if hit and value and hit[0].get(quantity) and abs(hit[0][quantity] / value - 1) > .01:
        return None, None, (f"AMBIGUOUS: the board states {value:.3g} {unit}, but its part number {hit[0]['mpn']} is {hit[0][quantity]:.3g} {unit} "
                            f"by its record; {value:.3g} {unit} taken")
    return (*hit, "") if hit else (None, None, "")


def value_of(kind, text, root=library.ROOT):
    """(C in F or L in H, how it was read) by the record of the part number a text holds, for a value field that states none; or (None, "")."""
    hit = G.named(kind, text, root)
    v = hit and hit[0].get({"capacitor": "capacitance_uF", "inductor": "inductance_uH"}[kind])
    return (v * 1e-6, f"record {hit[0]['mpn']}") if v else (None, "")


@lru_cache(maxsize=4096)
def ceramic(C, v_bias=None, area=None, text="", rated=None, esl=None, root=library.ROOT):
    """A ceramic chip capacitor of nominal C (F) at v_bias (V) on a body of `area` mm2, `esl` (H) its class value: dict with what the
    library knows of ESR (ohm), ESL (H) and k (C at the bias over C), each (typical, low, high), `source`, `basis` and `note` (a contradiction
    of the board's text); {} when it knows nothing. `k_to`: the bias at which a record's curve ends, k being that point's beyond it. What a
    record does not state is estimated from comparable ones and named in `filled`."""
    out, said = {}, []
    row, rec, note = record("capacitor", text, "capacitance_uF", C * 1e6, "uF", root)
    if row:
        for key, name, unit in CHIP:
            if row.get(name):
                out[key] = (row[name] * unit,) * 3
        points = [p for p in rec.get("curves", {}).get("capacitance_vs_dc_bias", {}).get("points", []) if p[1] > 0]
        if v_bias and len(points) > 1 and points[0][0] <= .5:
            at = min(max(v_bias, points[0][0]), points[-1][0])
            # (a curve's own ripple is no gain of capacitance with the bias)
            left = min(library.interpolate(rec, "capacitance_vs_dc_bias", at), *(c for v, c in points if v <= at)) / points[0][1]
            out.update(k=(min(left, 1.0),) * 3, k_to=points[-1][0])
        head, src = f"record {row['mpn']}", "part_table"
        known = dict(capacitance_uF=C * 1e6, area_mm2=row.get("area_mm2") or area, rated_V=row.get("rated_V") or rated)
        got = {q: G.estimate("capacitor", q, known, row["same"], root) for key, q, _ in CHIP if key not in out}
        if v_bias and "k" not in out and row["same"] == "class 2":
            got["k"] = G.bias_loss(dict(known, bias_V=v_bias), row["same"], root)
        filled = {}
        for key, q, unit in CHIP:
            if got.get(q):
                filled[key] = _si(got[q], unit, esl if key == "ESL" else None)
        if got.get("k"):
            filled["k"] = _kept(got["k"])
        out.update(filled)
        lacks = {"ESR": "ESR", "ESL": "ESL", "k": "DC-bias curve"}
        tail = _filled({lacks[k]: got[q] for k, q in (*((k, q) for k, q, _ in CHIP), ("k", "k")) if q in got}, f"a {row['same']} ceramic")
    else:
        kind = G.DIELECTRIC.search(text.upper())
        got, refused = {}, "no record is of this dielectric"
        uF = C * 1e6
        two = kind[1][0] == "X" if kind else uF > CLASS2_FROM_UF * (1 - 1e-6)
        either = not kind and OPEN_UF[0] * (1 - 1e-6) < uF < OPEN_UF[1] * (1 + 1e-6)
        same = "class 2" if two else "class 1"
        is_a = capacitors.of(text)
        if is_a.ambiguous:
            return dict(note=f"AMBIGUOUS: {is_a.ambiguous}; class values taken")
        # Y5V and Z5U have no record; without a body it may be any capacitor
        if area and is_a.tech in (None, "ceramic") and not (kind and kind[1] in ("Y5V", "Z5U")):
            known = dict(capacitance_uF=C * 1e6, area_mm2=area, rated_V=rated)
            got = {q: G.estimate("capacitor", q, known, same, root) for q in ("esr_mohm", "esl_nH")}
            if v_bias and two:
                got["k"] = G.bias_loss(dict(known, bias_V=v_bias), same, root)
            refused = got["esr_mohm"].reason if not got["esr_mohm"] else ""
            got = {q: e for q, e in got.items() if e}
            other = {q: G.estimate("capacitor", q, known, "class 1" if two else "class 2", root) for q in got if q != "k"} if either else {}
            if either and v_bias and not two:
                other["k"] = G.bias_loss(dict(known, bias_V=v_bias), "class 2", root)
        else:
            other = {}
        if area and "esr_mohm" not in got and is_a.tech in (None, "ceramic"):
            note = "; ".join(filter(None, (note, f"ESR a class value, its range unknown: {refused}")))
        filled = {}
        for key, name, unit in CHIP:
            if name in got:
                out[key] = _si(got[name], unit, esl if key == "ESL" else None)
                if other.get(name):
                    _, low, high = _si(other[name], unit)
                    out[key] = (out[key][0], min(out[key][1], low), max(out[key][2], high))
        if "k" in got:
            out["k"] = (*_kept(got["k"])[:2], 1.0 if either else _kept(got["k"])[2])
        elif other.get("k"):
            out["k"] = (1.0, 1 / (1 + other["k"].high), 1.0)
        head, src = f"generic {same} ceramic", "prior"
        tail = "; " + _from(got.values()) if got else ""
        if got and either:
            tail += "; dielectric unstated: " + ("the range covers class 1 and class 2" if any(other.values()) else
                                                 f"{same} assumed, no comparable record of the other class")
    for key, unit, name in (("ESR", 1e-3, "mOhm"), ("ESL", 1e-9, "nH")):
        if key in out:
            said.append(f"{key} {_span(out[key], unit, name)}")
    if "k" in out:
        said.append(f"DC bias {v_bias:g} V: C x {_span(out['k'], 1, '')}".replace("  ", " "))
    if said or tail:
        out.update(source=src, basis=f"{V.si(C, 'F')}: {', '.join([head, *said])}{tail}", **dict(filled=tuple(filled)) if filled else {})
    return dict(out, note=note) if note else out


CHIP = (("ESR", "esr_mohm", 1e-3), ("ESL", "esl_nH", 1e-9))


def _kept(e):
    """k, the share of a ceramic's capacitance that the bias leaves, (typical, low, high) of a loss-ratio estimate."""
    return 1 / (1 + e.typ), 1 / (1 + e.high), 1 / (1 + e.low)


def _filled(got, what):
    """The words for what a record does not state: `got` {what it is called: the Estimate or Refusal over the comparable records of `what`}."""
    have, none = [n for n, e in got.items() if e], {n: e.reason for n, e in got.items() if not e}
    return (f"; its record states no {', '.join(have)}: that of {what}, {_from([got[n] for n in have])}" if have else "") + "".join(
        f"; its record states no {n}: a class value, its range unknown ({why})" for n, why in none.items())


# what a footprint's name says of a polarized capacitor: its can (diameter x height in mm) and its EIA case (3216-18: 3.2 x 1.6 x 1.8 mm)
EIA_RX = re.compile(r"eia[-_]?(\d\d)(\d\d)(?:-(\d\d))?(?!\d)", re.I)
CAN_RX = re.compile(r"(?:elec|cpol|(?<![a-z])cp|rm[\d.]+mm)[-_](?P<D>\d+(?:\.\d+)?)x(?P<H>\d+(?:\.\d+)?)|"
                    r"(?:(?<![a-z])|(?<=_b))d(?P<d>\d+(?:\.\d+)?)(?:mm)?(?:[-_][hl](?P<h>\d+(?:\.\d+)?))?|"
                    r"radial[-_](?P<r>\d+(?:\.\d+)?)mm", re.I)
EAGLE_RX = re.compile(r"^E\d+(?:,\d)?-(\d+(?:,\d)?)", re.I)          # Eagle's E2,5-6,3: a can by pitch and diameter
BASE_RX = re.compile(r"capae(\d{3,4})x(\d{3,4})(?!\d)|elko_(\d{2,3})(?!\d)", re.I)     # the square base in 10 um, the base in 0.1 mm
CAN_LETTER_RX = re.compile(r"(?<![a-z])(?:panasonic|size|case)_?([b-g])(?![a-z0-9])", re.I)
CAN_LETTER = {"B": 4.0, "C": 5.0, "D": 6.3, "E": 8.0, "F": 8.0, "G": 10.0}           # the letters the makers of V-chips share, mm
CANS = (3.0, 4.0, 5.0, 6.3, 8.0, 10.0, 12.5, 16.0, 18.0, 20.0)                       # the diameters made, mm


def can(lib_id):
    """(diameter, height) in mm of the round can a footprint is named for (C_Elec_6.3x7.7, CP_Radial_D8.0mm, C_Radial_D8_L11.5, CAP-SMD_BD6.3-L6.6,
    CAPAE660X610N and ELKO_83 by their square base, a little wider than the can, PANASONIC_D), None where it does not say."""
    name = (lib_id or "").rpartition(":")[2]
    if re.search(r"dis[ck]|dsk", name, re.I):              # a leaded ceramic
        return None
    m, b, c = CAN_RX.search(name), BASE_RX.search(name), CAN_LETTER_RX.search(name)
    if m:
        d, h = m["D"] or m["d"] or m["r"], m["H"] or m["h"]
        d, h = float(d), float(h) if h else None
    elif e := EAGLE_RX.search(name):
        d, h = float(e[1].replace(",", ".")), None
    elif b:
        base, h = (int(b[1]) / 100, int(b[2]) / 100) if b[1] else (int(b[3]) / 10, None)
        d = min(CANS, key=lambda x: abs(x - base))
        d = d if abs(d - base) < 0.5 else 0.0
    else:
        d, h = (CAN_LETTER[c[1].upper()], None) if c else (0.0, None)
    return (d, h) if 3.0 <= d <= 40.0 else None


# A can of which only the footprint tells that it is an electrolytic may hold a polymer one: of the cans with a part number on 14,597 boards
# 64 of 262 are polymer or hybrid. Neither value, size nor rated voltage tells which: on boards left out, a share by any of them predicts the
# numbered cans no better than this one share (log loss 0.501 against 0.486 by value and size, 113 boards; 0.543 against 0.525 with the voltage, 67).
POLYMER_SHARE = 64 / 262


def _or_polymer(got, known, names, root):
    """(the values of an electrolytic can made those of the mixture with polymer ones: its median, and a range that holds its 5 % and 95 % points,
    what to say of it)."""
    evidence = "of the cans with a part number on boards 64 of 262 are polymer or hybrid"
    pop = generic_joint.draws("capacitor", known, tuple(q for k, q, _ in names if k in got), ("aluminium electrolytic", "aluminium polymer"), root,
                              ((1 - POLYMER_SHARE, evidence), (POLYMER_SHARE, evidence)))
    if not pop or pop.components[-1].reason:
        return got, ""
    out = {}
    for k, q, unit in names:
        if k in got:
            low, typ, high = (float(v) * unit for v in pop.points(q, (G.TAIL, .5, 1 - G.TAIL)))
            out[k] = typ, min(got[k][1], low), max(got[k][2], high)
    return out, f"; its text does not tell an electrolytic from a polymer can, nor do value, size and voltage: electrolytic {1 - POLYMER_SHARE:.0%}, polymer or hybrid {POLYMER_SHARE:.0%} ({evidence}), the range covers both; its part number, or `polymer` or `electrolytic` in its value, settles it"


@lru_cache(maxsize=1024)
def polar(C, tech, text="", area=None, tall=None, root=library.ROOT):
    """A polarized capacitor of nominal C (F) and `technology`, `area` (mm2; of a can, its diameter squared) and height (mm): dict with
    `ESR` (ohm) and `ripple` (A rms at 100 kHz and the ambient its class is rated at), each (typical, low, high) of the makers' limits,
    `source`, `basis` and `filled` (what its record does not state and comparable ones gave); {} when the library knows nothing (too few makers of its class, neither a body nor a rated voltage)."""
    row, _, note = record("capacitor", text, "capacitance_uF", C * 1e6, "uF", root)
    open_ = ""
    names = (("ESR", "esr_100kHz_mohm", 1e-3), ("ripple", "ripple_A", 1.0))
    is_a = capacitors.of(text)
    if not row and (is_a.ambiguous or is_a.non_polar):
        return dict(note=f"AMBIGUOUS: {is_a.ambiguous}; class values taken" if is_a.ambiguous else
                    f"non-polar electrolytic: no record is of one; class values of a polar {tech} taken")
    filled = ()
    if row:
        own = {k: (row[q] * u,) * 3 for k, q, u in names if row.get(q)}
        known = dict(capacitance_uF=C * 1e6, area_mm2=row.get("area_mm2") or area, height_mm=row.get("height_mm") or tall,
                     rated_V=row.get("rated_V") or V.rated_voltage(text), general=row.get("general"))
        est = {k: (G.estimate("capacitor", q, known, row["same"], root), u) for k, q, u in names if k not in own}
        got = {**own, **{k: _si(e, u) for k, (e, u) in est.items() if e}}
        filled = tuple(k for k in got if k not in own)
        head, src = f"record {row['mpn']}", "part_table" if own else "prior"
        tail = _filled({"ESR" if k == "ESR" else "ripple current": e for k, (e, _) in est.items()}, f"a generic {row['same']} capacitor")
    else:
        known = dict(capacitance_uF=C * 1e6, area_mm2=area, height_mm=tall, rated_V=V.rated_voltage(text),
                     general=G.population(text, root) if tech == "aluminium electrolytic" else None)
        est = {k: (G.estimate("capacitor", q, known, tech, root), u) for k, q, u in names}
        got = {k: _si(e, u) for k, (e, u) in est.items() if e}
        if got and tech == "aluminium electrolytic" and is_a.level in ("footprint", "hint"):
            got, open_ = _or_polymer(got, known, names, root)
        head, src = f"generic {tech} capacitor", "prior"
        tail = "; " + _from([e for e, _ in est.values() if e]) + next(e.population for e, _ in est.values() if e) if got else ""
    if not got:
        return dict(note=note) if note else {}
    said = [f"{k} {_span(got[k], u, n)}" for k, u, n in (("ESR", 1e-3, "mOhm"), ("ripple", 1, "A")) if k in got]
    out = dict(got, source=src, basis=f"{V.si(C, 'F')}: {head}, {', '.join(said)}, the maker's limits at 100 kHz{tail}{open_}", **dict(filled=filled) if filled else {})
    return dict(out, note=note) if note else out


def height(lib_id):
    """A body height (mm) a footprint's name states, or None."""
    m = HEIGHT_RX.search((lib_id or "").split(":")[-1])
    return None if not m else float(m[1]) if m[1] else float(m[2]) / 100


@lru_cache(maxsize=1024)
def inductor(L, text="", side=None, tall=None, stated=None, own=None, root=library.ROOT):
    """An inductor of L (H), body side and height (mm) and stated current (A), `own` (ohm) the class value of its winding: dict with what the
    library knows of DCR (ohm), Irms (A, 40 K rise; from a record, or with the height known) and Isat (A, 30 % drop), each (typical, low, high), `source`,
    `basis` and `note` (a contradiction of the board's text); {} when it knows nothing. A DCR or saturation current that its record does not
    state is that of comparable records (`filled`; not the heating current, which its own winding tells closer). No Isat key means its
    saturation current is unknown, and `basis` says so. A stated current is not estimated over, and without a body there is no saturation current: it would be that of the
    library's mix of sizes."""
    row, _, note = record("inductor", text, "inductance_uH", L * 1e6, "uH", root)
    names = (("DCR", "dcr_mohm", 1e-3), ("Irms", "irms_A", 1.0), ("Isat", "isat_A", 1.0))
    if row:
        out, core = {k: (row[q] * u,) * 3 for k, q, u in names if row.get(q)}, row["same"] or G.core_of(text, root)
        known = dict({f: row.get(f) for f in ("height_mm", "rated_A")}, inductance_uH=L * 1e6, side_mm=row.get("side_mm") or side)
        got = {k: (G.estimate("inductor", q, dict(known, rated_A=known["rated_A"] if k == "DCR" else None), core, root), u)
               for k, q, u in names[::2] if k not in out and known["side_mm"] and not (k == "Isat" and core == G.COIL)}
        filled = {k: _si(e, u, own) for k, (e, u) in got.items() if e}
        out.update(filled)
        head, src = f"record {row['mpn']}", "prior" if "DCR" in filled else "part_table"
        tail = _filled({"DCR" if k == "DCR" else "saturation current": e for k, (e, _) in got.items() if e},
                       "comparable inductors" + (f" with {core}" if core in G.SAID else ""))
    else:
        known, core = dict(inductance_uH=L * 1e6, side_mm=side, height_mm=tall, rated_A=stated), G.core_of(text, root)
        if core is None:
            known["coil_odds"] = G.coil_odds(text, root)
        got = {k: (G.estimate("inductor", q, known, core, root), u) for k, q, u in (names[:1] if stated or not side else names if tall else names[::2])}
        out, filled = {k: _si(e, u, own) for k, (e, u) in got.items() if e}, {}
        head, src = "generic inductor", "prior"
        kept = [e for e, _ in got.values() if e]
        tail = "; " + _from(kept) + kept[-1].population if out else ""
    if not out:
        return dict(note=note) if note else {}
    said = [f"{k} {_span(out[k], u, n)}" for k, u, n in (("DCR", 1e-3, "mOhm"), ("Irms", 1, "A"), ("Isat", 1, "A")) if k in out]
    if stated and not row:
        said.append(f"{stated:g} A stated, whether for heating or saturation is not")
    elif "Isat" not in out:
        said.append("no magnetic core, so no saturation" if core == G.COIL else "saturation current unknown")
    out.update(source=src, basis=f"{L * 1e6:.3g} uH{f', {side:.3g} mm body' if side else ''}: {head}, {', '.join(said)}{tail}", **dict(filled=tuple(filled)) if filled else {})
    return dict(out, note=note) if note else out


# a current: no part of a longer number or name (R-0603A, 74479887310A), 1 mA to 999 A
def amps(text):
    """The current rating (A) a part's text states (haslam.circuit.values.current_rating), below or above a power part's too, or None."""
    return V.current_rating(text) or min(V.currents(text), default=None)


VOLTS_RX = re.compile(r"(?<![A-Za-z0-9.])(\d+(?:\.\d+)?)\s*V(?![A-Za-z])")
MOHM_RX = re.compile(r"(?<![A-Za-z0-9.])(\d+(?:\.\d+)?)\s*(?:m(?:Ω|ohm|R))(?![a-z])", re.I)
# a chip with a FET or a rectifier inside, or that drives one, is not that part
CHIP_RX = re.compile(r"driver|controller|regulator|converter|integrated|synchronous|(?<![a-z])(?:pmic|charger)(?![a-z])|load[-_ ]switch|optocoupler", re.I)
LIBRARY_RX = re.compile(r"\S+:(?=\S)")       # a footprint's library names a project, not the part
SCHOTTKY_RX = re.compile(r"sc?hottky", re.I)
PN_RX = re.compile(r"(?:fast|recovery)(?![a-z])|rectifier(?!s?[-_ ]*bridge)|switching[-_ ]diode|(?<![a-z])frd(?![a-z])", re.I)
NO_PN_RX = re.compile(r"bridge|zener|(?<![a-z])(?:tvs|led|sic|scr)(?![a-z])|thyristor|suppress", re.I)
SIGNAL_RX = re.compile(r"switching[-_ ]diode|(?<![a-z])signal(?![a-z])", re.I)
FET_RX = re.compile(r"(?<![A-Za-z])Q?_?([NP])[-_ ]?(?:CH(?:ANNEL)?[-_ ]?)?(?:MOS(?:FET)?|FET)(?![A-Za-z])", re.I)


# what is estimated of a class: (looked-up fact, quantity of the records, its unit), what a source text calls it, and the facts that tell
WANT = {"mosfet": (("r_on_ohm", "rds_on_mohm", 1e-3), ("c_sw_F", "coss_pF", 1e-12)), "diode": (("cj_F", "cj_5V_pF", 1e-12),)}
NAMES = {"r_on_ohm": "on-resistance", "c_sw_F": "output capacitance", "cj_F": "junction capacitance"}
FACTS = {"mosfet": ("vds_max_V", "id_A", "area_mm2", "rds_on_mohm"), "diode": ("vrrm_V", "if_avg_A", "area_mm2", "signal")}
DROP = ("V_f_V", "vf_V", 1.0)               # a diode's forward drop at its rated current (haslam.excite.heat.generic_drop), no looked-up fact


def _asked(text, root):
    """(class, kind within it, known facts, ((fact name, quantity, unit), ...) to estimate) of a part of which a board's text says only the kind
    (Schottky diode, PN rectifier, N- or P-MOSFET), its ratings or its package; None for any other text."""
    def one(rx):
        m = rx.search(text)
        return float(m[1]) if m else None
    fet, volts, current = FET_RX.search(text), one(VOLTS_RX), amps(text)
    if CHIP_RX.search(LIBRARY_RX.sub("", text)):
        return None
    if fet:
        known = dict(vds_max_V=volts, id_A=current, area_mm2=G.package_area("mosfet", text, root), rds_on_mohm=one(MOHM_RX))
        channel, of = fet[1].upper() + "-channel", G.stated_semiconductor(text) or ""
        return "mosfet", f"{channel} {of}" if of and channel == "N-channel" else channel, known, WANT["mosfet"]
    if SCHOTTKY_RX.search(text) or PN_RX.search(text) and not NO_PN_RX.search(text):
        known = dict(vrrm_V=volts, if_avg_A=current, area_mm2=G.package_area("diode", text, root))
        if not SCHOTTKY_RX.search(text):                  # a text gets here by one of these words
            known["signal"] = G.SIGNAL if SIGNAL_RX.search(text) and not re.search("rectifier", text, re.I) else 1.0
        return "diode", ("SiC " * (G.stated_semiconductor(text) == "SiC") + "Schottky") if SCHOTTKY_RX.search(text) else "PN", known, WANT["diode"]
    return None


def _lacking(text, root, gap):
    """_asked for what the record of a part leaves out: its kind and ratings are the record's (of several that the text can mean, what they agree
    on), and only where that is a board record without them the text's."""
    _, paths, has = gap
    asked, has = _asked(text, root), dict(has)
    if paths:
        kind = paths[0].parent.name
        each = [next(iter(G.READ[kind](library.load(p)))) for p in paths]
        known = {k: v for k, v in each[0].items() if v and all(r.get(k) == v for r in each)}
        if "same" not in known:
            return None
        asked = kind, known["same"], dict(asked[2] if asked and asked[0] == kind else {}, **{k: known[k] for k in FACTS[kind] if k in known}), WANT[kind]
    if not asked:
        return None
    kind, same, known, want = asked
    if "r_on_ohm" in has:
        known = dict(known, rds_on_mohm=has["r_on_ohm"] * 1e3)
    return kind, same, known, tuple(w for w in want if w[0] not in has)


@lru_cache(maxsize=1024)
def facts(text, root=library.ROOT, gap=None):
    """{fact: (typ, lo, hi, source)} of a part of which a board's text says only the kind, its ratings or its package (_asked), under the names
    of the looked-up facts; {} for any other text. Ratings are not estimated: a stage's current is not to rest on one.
    gap: (which record, paths of the full records, ((fact, typical value), ...) it states) of a part that has a record: then only what that
    leaves out, and the source says so."""
    asked = _lacking(text, root, gap) if gap else _asked(text, root)
    if not asked:
        return {}
    kind, same, known, want = asked
    got = [(name, G.estimate(kind, q, known, same, root), unit) for name, q, unit in want]
    if gap:
        return {name: (*_si(e, unit), f"{GAP}{gap[0]} states no {NAMES[name]}: {e.basis.replace(', no record of this part', '')}") for name, e, unit in got if e}
    out = {name: (*_si(e, unit), MARK + e.basis) for name, e, unit in got if e}
    if known.get("rds_on_mohm"):
        r = known["rds_on_mohm"] * 1e-3
        out["r_on_ohm"] = (r, r, r, STATED)
    return out


def lacks_ratings(text, root=library.ROOT):
    """Why a GaN transistor whose text does not give both its voltage and its current (or on-resistance) lacks an estimate, '' for any other text: the
    class range stands, and its part number is asked for (generic.NEEDS)."""
    asked = _asked(text, root)
    if not asked or asked[1] != "N-channel GaN" or asked[2]["vds_max_V"] and (asked[2]["id_A"] or asked[2]["rds_on_mohm"]):
        return ""
    return "a GaN transistor without its rated voltage and current: a package or a current alone does not tell a 100 V part from a 650 V one; its part number, or both ratings in the value, does"


@lru_cache(maxsize=1024)
def population(text, root=library.ROOT):
    """{fact: (Population, quantity, unit)} of the estimates `facts` gives for a text, and of a diode's forward drop (DROP): the parts it can mean,
    one generic_joint.Population for all its facts, value in SI = the quantity's column times unit. A fact the board states is not in it."""
    asked = _asked(text, root)
    if not asked:
        return {}
    kind, same, known, want = asked
    want = [w for w in (*want, *[DROP] * (kind == "diode")) if G.estimate(kind, w[1], known, same, root)]
    pop = want and generic_joint.draws(kind, known, tuple(q for _, q, _ in want), same, root)
    return {name: (pop, q, unit) for name, q, unit in want if q not in pop.refused} if pop else {}
