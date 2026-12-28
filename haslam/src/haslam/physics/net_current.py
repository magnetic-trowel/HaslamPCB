# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""A current, its source and its confidence for every power net of a board (width_check.py's i_max when the design
does not state one), and the flow shape to spread it with.

    from haslam.physics.net_current import estimate
    est = estimate(board_path, declared={net: amps}, operating=facts)   # {net: {...}}, see below
    python -m haslam.physics.net_current BOARD.kicad_pcb [--operating FACTS.json] [--json OUT]

Nets: the circuit brief's rails, grounds and switch nodes (haslam.circuit.brief), plus every net `declared` names.
Each gets the first tier that gives it a current (JSON `tier`, `i_max_src` the evidence, `confidence`):

| tier | i_max | confidence |
|---|---|---|
| declared | the design's number: a haslamsynth netlist's i_max, else the facts' nets.<net>.I_A (top of its interval) | high |
| dc_plan | 3 x the evaluator's DC plan current into the net (planned_injections, per_net: a series part's current on its own pads) | high: stated or part-table loads; medium: class priors; low: class priors x 3 above what the net's own copper carries |
| part_rating | fuse hold current (value, else part-number code; a net's fuses summed), USB VBUS at the USB 2.0 default 0.5 A | medium |
| part_rating | smallest feed rating: regulator output pin (`REG_A` headline, else package), the source ferrite / inductor (value, else size), switch-node inductor, source connector (family) | low |
| rail_return | a ground: the largest current of the rails sharing a part with it | low |
| copper | the widest track width making up >= 25 % of the net's track length: 0.95 x its IPC-2221 ampacity at gate_margin x rise (the designer's own wide parts pass; narrower parts are judged against them) | low |

Confidence: high and medium may fail the width gate; low only warns (width_check.py `warn`): a rating is what a part
can carry, not what the board draws, and failing a working human layout on it would be alarmist. Low part_rating and
rail_return currents are capped at the copper tier's current (`i_rating` keeps the rating); a medium estimate with no
flow shape is low (width_check would put the whole current on every stub). `copper_from` reads the copper of another
file of the board (the human layout, judging a router's output). Validation on 116 corpus layouts:
docs/research/routing/power-net-track-width.md (W11.2).

Shape (`shape`, {"REF.PAD": weight}, positive into the copper, sums to 0): the DC plan's per-net injections where it
has them; else from part roles (`infer_shape`): sources are the brief's source part, else the series part of its source
path on the net, else regulator output pins, else a connector or battery with a ground pad, else a series part (fuse,
ferrite, inductor, diode, transistor) whose other side is not ground; loads are supply pins of ICs and modules, LEDs,
connectors, transistors, relays, series parts and regulator inputs (capacitors and pull-up resistors are stubs:
width_check's floor). A ground's shape: its connector or battery ground pads (else regulator ground pads) in, every IC,
module and LED ground pad out.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections import defaultdict
from pathlib import Path

KIND = {"rail": "power", "ground": "ground", "switch_node": "switching"}
TIERS = ("declared", "dc_plan", "part_rating", "rail_return", "copper")
FAILS = ("high", "medium")          # confidences the width gate may fail on; "low" warns
MARGIN = 3.0                        # typical -> worst case (haslam.route.power_copper DEFAULTS current_margin)
COPPER_SHARE = 0.25                 # the designer's width: the widest that makes up this share of the net's tracks
USB_DEFAULT_A = 0.5                 # USB 2.0: a device may draw 500 mA after enumeration (USB 2.0 spec 7.2.1)
REGULATORS = ("regulator_linear", "regulator_switching", "pmic", "regulator_module", "charger", "load_switch")
SERIES_KINDS = ("fuse", "ferrite", "inductor", "diode", "transistor")
LOAD_KINDS = ("ic", "module", "led", "connector", "transistor", "relay", "fuse", "ferrite", "inductor", "diode",
              "buzzer", "speaker", "motor", "battery")
OUT_PIN = re.compile(r"^(V?OUT\w*|VO\d?|OUTPUT|SW\d?|LX\d?|VREG\w*|\w*_?OUT)$", re.I)
AMPS = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)\s*(m?A)(?![a-z])", re.I)
# resettable / SMD fuse part numbers carry the hold current in hundredths of an ampere: MF-MSMF050 0.5 A,
# nanoSMDC110F 1.1 A, 1206L050 0.5 A, MF-R250 2.5 A (Bourns, Littelfuse series codes)
FUSE_CODE = re.compile(r"(?:MF-?[A-Z]*?|nanoSMDC|microSMD|miniSMDC|[0-9]{4}L|SMD[A-Z]*?|PTC[A-Z]*?)"
                       r"(\d{3})(?!\d)", re.I)
CHIP = re.compile(r"(?:^|[_\s-])(0201|0402|0603|0805|1008|1206|1210|1812|2010|2512|2920)(?:[_\s-]|Metric|$)")
FUSE_CHIP_A = {"0402": 0.25, "0603": 0.5, "0805": 0.75, "1206": 1.1, "1210": 1.5, "1812": 2.0, "2920": 2.5}
FERRITE_CHIP_A = {"0201": 0.2, "0402": 0.5, "0603": 1.0, "0805": 1.5, "1206": 2.0, "1210": 3.0, "1812": 3.0}
# headline output current of common regulators (A, the datasheet title's "N A regulator"), by part-number pattern; first
# match wins (78Lxx before 78xx). A ceiling for the low-confidence tier, not a measurement: the board draws less.
REG_A = (
    (r"AMS1117|NCP1117|AZ1117", 1.0), (r"LM1117|LD1117|TLV1117|SPX1117", 0.8), (r"LM338", 5.0), (r"LM317", 1.5),
    (r"\b(?:L|LM|MC|UA|KA)?7[89]L\d", 0.1), (r"\b(?:L|LM|MC|UA|KA)?7[89]M\d", 0.5),
    (r"\b(?:L|LM|MC|UA|KA)?7[89]\d\d", 1.0), (r"AP2112", 0.6),
    (r"ME6211|RT9013|SPX3819|MIC5219", 0.5), (r"TLV733|AP7333|AP2210|TPS7A20", 0.3),
    (r"HT7[3-5]\d\d|MCP170[02]|LP5907|LP2992", 0.25), (r"XC6206", 0.2), (r"LP2985|MIC5205", 0.15),
    (r"XL4016", 8.0), (r"XL4015|LM2678", 5.0),
    (r"LM2596|LM2576|MP2307|MP1584|TPS5430|TPS54331|TPS563200|LMR33630|LMR14030|MP2315", 3.0),
    (r"XL1509|SY8089|AP63203|TLV62569|MP1470", 2.0), (r"MP2359|AOZ1282", 1.2),
    (r"RT8059|TPS6216[0-2]|TLV62568|MT3608", 1.0), (r"TPS560430", 0.6), (r"TPS6220\d", 0.3),
)


def amps_in(text):
    """The largest current a part's value or name states ('500mA', '2A', '1.5 A'), else None."""
    vals = [float(m.group(1)) * (1e-3 if m.group(2).lower() == "ma" else 1.0) for m in AMPS.finditer(text or "")]
    return max(vals) if vals else None


def fuse_rating(text):
    """(hold current A, how) of a fuse from its value / part number, else from its chip size; None unknown."""
    a = amps_in(text)
    if a:
        return a, "value"
    m = FUSE_CODE.search(text or "")
    if m:
        return int(m.group(1)) / 100.0, "part-number code"
    m = CHIP.search(text or "")
    if m and m.group(1) in FUSE_CHIP_A:
        return FUSE_CHIP_A[m.group(1)], f"{m.group(1)} chip size"
    return None


def body_side_mm(fp):
    """The longer side of a footprint's courtyard (else body) bounding box, mm; None without one."""
    polys = list(fp.courtyard or []) or list(fp.body or [])
    if not polys:
        return None
    x0 = min(p.bounds[0] for p in polys)
    y0 = min(p.bounds[1] for p in polys)
    x1 = max(p.bounds[2] for p in polys)
    y1 = max(p.bounds[3] for p in polys)
    return max(x1 - x0, y1 - y0)


def inductor_rating(fp, text):
    """(A, how): the current a value states, else a size prior for a shielded power inductor (rated current of
    common 10 uH parts grows about linearly with the body: 3 mm ~1 A, 5 mm ~2 A, 8 mm ~3.3 A, 12 mm ~5 A)."""
    a = amps_in(text)
    if a:
        return a, "value"
    m = CHIP.search(text or "")
    if m:
        return {"0201": 0.15, "0402": 0.2, "0603": 0.3, "0805": 0.5, "1008": 0.8, "1206": 0.8, "1210": 1.0, "1812": 1.2}.get(
            m.group(1), 0.5), f"{m.group(1)} chip size"
    s = body_side_mm(fp)
    if s:
        return round(max(0.3, 0.42 * s), 2), f"{s:.1f} mm body"
    return None


def ferrite_rating(fp, text):
    a = amps_in(text)
    if a:
        return a, "value"
    m = CHIP.search(text or "")
    if m and m.group(1) in FERRITE_CHIP_A:
        return FERRITE_CHIP_A[m.group(1)], f"{m.group(1)} chip size"
    return None


def regulator_rating(fp, text, sub):
    for pat, a in REG_A:
        if re.search(pat, text or "", re.I):
            return a, f"{re.search(pat, text, re.I).group(0)} headline current"
    a = amps_in(text)
    if a:
        return a, "value"
    if sub in ("regulator_linear", "load_switch"):
        if re.search(r"TO-?252|DPAK|TO-?263|D2PAK|TO-?220", text, re.I):
            return 1.5, "power package"
        if re.search(r"SOT-?223", text, re.I):
            return 1.0, "SOT-223"
        if re.search(r"SOT-?89", text, re.I):
            return 0.5, "SOT-89"
        return 0.3, "small package"
    return 1.0, "switching regulator prior"


def connector_rating(fp, text):
    from haslam.route.critical_rails import CONNECTOR_A
    for pat, a in CONNECTOR_A:
        if re.search(pat, text, re.I):
            return a, f"{pat.split('|')[0]} family"
    drills = [p.drill for p in fp.pads if p.drill]
    if drills and max(drills) >= 1.0:
        return 5.0, "drill >= 1 mm"
    return 1.0, "connector prior"


def _text(fp, part=None, facts=None):
    """The words of a footprint that its ratings are read from: of a part that the facts state, the brief's (haslam.intent.facts), whatever the
    board object at hand was told before."""
    from haslam.intent.facts import part_number, part_text
    if part and part_number(part, facts):
        return part_text(part, facts)
    return f"{fp.value} {fp.lib_id} {' '.join(str(v) for k, v in (fp.fields or {}).items() if re.search('mpn|part|manuf', k, re.I))}"


def part_ratings(board, brief, net, facts=None):
    """[(A, confidence, source text)] of the parts on `net` that bound or set its current (module table)."""
    parts = {p["ref"]: p for p in (brief.get("parts") or {}).values()}
    src_ref = ((brief.get("nets") or {}).get(net) or {}).get("source", {}).get("ref")
    medium, low = [], []
    for fp in board.footprints:
        mine = [p for p in fp.pads if p.net == net]
        if not mine or "dnp" in (fp.attrs or []) or (parts.get(fp.ref) or {}).get("dnp"):
            continue
        bp = parts.get(fp.ref) or {}
        kind, sub, text = bp.get("kind"), bp.get("subtype"), _text(fp, bp, facts)
        if kind == "fuse":
            r = fuse_rating(text)
            if r:   # a stated hold current is the designer's number; a chip-size prior is not
                (low if r[1].endswith("chip size") else medium).append((r[0], f"fuse {fp.ref} {r[1]} {r[0]:g} A"))
            continue
        if kind == "connector" and any(re.fullmatch(r"V?BUS|VUSB|USB_?VBUS", (p.pinfunction or ""), re.I) for p in mine) \
                or kind == "connector" and re.search(r"USB", text, re.I) and re.search(r"VBUS|USB", net, re.I):
            medium.append((USB_DEFAULT_A, f"USB {fp.ref} VBUS, USB 2.0 default {USB_DEFAULT_A:g} A"))
            continue
        is_src = fp.ref == src_ref
        # a regulator's output pin (a source regulator's VCC / BIAS pin is its own bias supply, not its output)
        if kind == "ic" and sub in REGULATORS and (any(OUT_PIN.match(p.pinfunction or "") for p in mine)
                                                   or is_src and not any(p.pinfunction for p in mine)):
            a, how = regulator_rating(fp, text, sub)
            low.append((a, f"regulator {fp.ref} output, {how} {a:g} A"))
        elif kind == "ferrite" and is_src:
            r = ferrite_rating(fp, text)
            if r:
                low.append((r[0], f"ferrite {fp.ref} {r[1]} {r[0]:g} A"))
        elif kind == "inductor" and (is_src or KIND.get(((brief.get("nets") or {}).get(net) or {}).get("role"))
                                     == "switching"):
            r = inductor_rating(fp, text)
            if r:
                low.append((r[0], f"inductor {fp.ref} {r[1]} {r[0]:g} A"))
        elif kind == "connector" and is_src:
            a, how = connector_rating(fp, text)
            low.append((a, f"connector {fp.ref} {how} {a:g} A"))
        elif kind == "battery" and is_src:
            low.append((1.0, f"battery {fp.ref} prior 1 A"))
        elif kind == "module" and is_src:
            low.append((0.3, f"module {fp.ref} regulator prior 0.3 A"))
    return medium, low


def copper_current(board, net, rise=10.0, margin=0.9, cu_um=35.0):
    """(A, width mm) the designer's own wide copper on `net` carries at margin x rise, or None (no tracks)."""
    from haslam.physics import width_check as WC
    by_w = defaultdict(float)
    for t in board.tracks:
        if t.net == net:
            by_w[round(t.width, 4)] += math.dist(t.start, t.end)
    tot = sum(by_w.values())
    if tot <= 0:
        return None
    acc, w_d = 0.0, None
    for w in sorted(by_w, reverse=True):
        acc += by_w[w]
        if acc >= COPPER_SHARE * tot:
            w_d = w
            break
    return 0.95 * WC.ampacity(w_d, cu_um / 1000.0, margin * rise), w_d


def infer_shape(board, brief, net, ground=False):
    """{"REF.PAD": weight} (sources +1 in total, loads -1) from part roles (module docstring), {} when there is no
    source or no load."""
    parts = {p["ref"]: p for p in (brief.get("parts") or {}).values()}
    nets = brief.get("nets") or {}
    roles = {n: (d or {}).get("role") for n, d in nets.items()}
    src_d = (nets.get(net) or {}).get("source") or {}
    src_ref = src_d.get("ref")
    from haslam.circuit.names import SUPPLY_PIN
    on = defaultdict(list)
    others = defaultdict(set)
    fps = {}
    for fp in board.footprints:
        if "dnp" in (fp.attrs or []) or (parts.get(fp.ref) or {}).get("dnp"):
            continue
        for p in fp.pads:
            if p.net == net:
                on[fp.ref].append(p)
            elif p.net:
                others[fp.ref].add(p.net)
        fps[fp.ref] = fp
    kind = {r: (parts.get(r) or {}).get("kind") for r in on}
    sub = {r: (parts.get(r) or {}).get("subtype") for r in on}
    grounds = {n for n, r in roles.items() if r == "ground"}
    power = {n for n, r in roles.items() if r in ("rail", "switch_node")}
    if ground:
        src = [r for r in on if kind[r] in ("connector", "battery")]
        src = sorted(src, key=lambda r: (-len(on[r]), r))[:1] or \
            [r for r in on if kind[r] == "ic" and sub[r] in REGULATORS]
        loads =[r for r in on if r not in src and kind[r] in ("ic", "module", "led")]
    else:
        src = [src_ref] if src_ref in on else []
        if not src:     # fed through series parts (the brief's source path: a fuse, a reverse-polarity diode)
            src = [r for r in (src_d.get("path_ref") or []) if r in on][:1]
        if not src:
            src = [r for r in on if kind[r] == "ic" and any(OUT_PIN.match(p.pinfunction or "") for p in on[r])
                   and sub[r] in REGULATORS + ("motor_driver", "gate_driver", None)]
        if not src:
            src = sorted([r for r in on if kind[r] in ("connector", "battery") and others[r] & grounds],
                         key=lambda r: (-len(on[r]), r))[:1]
        if not src:
            src = sorted([r for r in on if kind[r] in SERIES_KINDS and others[r] - grounds],
                         key=lambda r: (not others[r] & power, r))[:1]
        loads = []
        for r in on:
            if r in src:
                continue
            k = kind[r]
            if k in ("ic", "module"):
                if any(p.pintype == "power_in" or SUPPLY_PIN.match((p.pinfunction or "").split("/")[0].strip())
                       or not p.pinfunction for p in on[r]):
                    loads.append(r)
            elif k in LOAD_KINDS:
                loads.append(r)
        if not loads:
            loads = [r for r in on if r not in src and kind[r] not in ("capacitor", "test_point", "mounting_hole")]
    if not src or not loads:
        return {}
    out = defaultdict(float)
    for r in src:
        for p in on[r]:
            out[f"{r}.{p.number}"] += 1.0 / len(src) / len(on[r])
    for r in loads:
        pads = on[r]
        if not ground and kind[r] in ("ic", "module"):
            sp = [p for p in pads if p.pintype == "power_in" or SUPPLY_PIN.match((p.pinfunction or "").split("/")[0])]
            pads = sp or pads
        for p in pads:
            out[f"{r}.{p.number}"] -= 1.0 / len(loads) / len(pads)
    return {k: round(v, 9) for k, v in out.items() if abs(v) > 1e-12}


def _declared_facts(operating):
    facts = (operating or {}).get("facts") if (operating or {}).get("schema") == "haslam.intent/1" else operating
    out = {}
    for n, d in ((facts or {}).get("nets") or {}).items():
        v = (d or {}).get("I_A") if isinstance(d, dict) else None
        if isinstance(v, (int, float)) and v > 0:
            out[n] = float(v)
        elif isinstance(v, list) and v and all(isinstance(x, (int, float)) for x in v):
            out[n] = float(max(v))
    return out


def checked_plan(board, operating, *, brief=None, sources=None, boundaries=None):
    """Use the same terminal currents for ratings and per-net copper solves.

    Kirchhoff balance on the copper alone cannot detect a passive winding
    misidentified as an external supply. Check two-terminal series parts too.
    """
    from haslam.circuit import brief as B
    from haslam.excite import dc as DC
    external = set()
    inj = DC.planned_injections(board, operating, sources=sources, per_net=True, boundaries=external) or {}
    if boundaries is not None:
        boundaries.update(external)
    if not inj:
        return {}
    if brief is None:
        brief = B.build(board, facts=operating)
    passive = {p["ref"] for p in (brief.get("parts") or {}).values()
               if p.get("kind") in ("inductor", "fuse", "ferrite") and not p.get("dnp")}
    for fp in board.footprints:
        if fp.ref not in passive:
            continue
        tokens = {f"{fp.ref}.{p.number}" for p in fp.pads if p.net and p.number}
        if len(tokens) == 2:
            # An unresolved upstream feed places an ideal source directly
            # on the input pad, cancelling its current through the part.
            if any(t in external and abs(inj.get(t, 0.)) <= 1e-12 for t in tokens):
                continue
            a, b = (inj.get(t, 0.) for t in sorted(tokens))
            if not math.isclose(a, -b, rel_tol=1e-7, abs_tol=1e-12):
                raise ValueError(f"unbalanced series part {fp.ref} ({a:.6g}, {b:.6g} A)")
    return inj


def estimate(board_path, declared=None, operating=None, margin=None, rise=10.0, gate_margin=0.9, nets=None,
             tiers=None, board=None, brief=None, copper_from=None):
    """{net: {kind, v, i_max, tier, i_max_src, confidence, shape, shape_src}} for the brief's power nets plus
    `declared` ({net: A}, a design's own i_max). `nets`: only these. `tiers`: only these tiers (default all), e.g.
    ("dc_plan",) for the plan-only netlists of corpus-combo. `copper_from`: another file of the same board (a path
    or a loaded board) whose tracks the copper tier reads (the human layout of a router's output). Returns (estimates,
    meta); nets no tier covers are left out."""
    from haslam.board.kicad_file import load
    from haslam.circuit import brief as B
    margin = MARGIN if margin is None else float(margin)
    tiers = set(tiers or TIERS)
    board = board or load(Path(board_path))
    if brief is None:
        brief = B.build(board, facts=None if operating is None else operating)
    from haslam.intent.facts import facts_of
    facts, bnets = facts_of(operating) if operating else None, brief.get("nets") or {}
    decl = dict(_declared_facts(operating)) if "declared" in tiers else {}
    if "declared" in tiers:
        decl.update({n: float(a) for n, a in (declared or {}).items() if a})
    names = {n for n, r in bnets.items() if (r or {}).get("role") in KIND} | set(decl)
    if nets is not None:
        names &= set(nets)
    pad_nets = {p.net for f in board.footprints for p in f.pads if p.net}
    names &= pad_nets
    # the DC plan, per net (a series part's current on its own pads, so each net balances on its own)
    inj, plan_err, srcs, boundaries = {}, None, {}, set()
    if "dc_plan" in tiers:
        try:
            inj = checked_plan(board, operating, brief=brief, sources=srcs, boundaries=boundaries)
        except Exception as e:      # noqa: BLE001 - no plan: the other tiers
            plan_err = f"{type(e).__name__}: {e}"
    net_of = {f"{f.ref}.{q.number}": q.net for f in board.footprints for q in f.pads if q.net}
    amps, plan_inj, stated = defaultdict(float), defaultdict(dict), defaultdict(bool)
    for tok, a in inj.items():
        n = net_of.get(tok)
        if not n:
            continue
        plan_inj[n][tok] = a
        if a > 0:
            amps[n] += a
    for tok, s in srcs.items():
        if s & {"intent", "part_table"} and net_of.get(tok):
            stated[net_of[tok]] = True
    out = {}

    def kind_of(n):
        r = (bnets.get(n) or {}).get("role")
        return KIND.get(r, "power")
    for n in sorted(names):
        r = bnets.get(n) or {}
        d = dict(name=n, kind=kind_of(n))
        if r.get("volts"):
            d["v"] = [float(r["volts"])]
        if n in decl:
            d.update(i_max=round(decl[n], 6), tier="declared", confidence="high",
                     i_max_src="design i_max" if n in (declared or {}) else "operating facts nets.I_A")
        elif amps.get(n, 0) > 0:
            d.update(i_max=round(margin * amps[n], 6), i_typ=round(amps[n], 6), tier="dc_plan",
                     confidence="high" if stated[n] else "medium",
                     i_max_src=f"dc plan x {margin:g}" + (" (stated load currents)" if stated[n] else " (class priors)"))
        elif "part_rating" in tiers and d["kind"] != "ground":
            med, low = part_ratings(board, brief, n, facts)
            if med:
                fz = [x for x in med if x[1].startswith("fuse")]
                # fuses on one net are parallel branches (or the one feed): together they pass their sum
                a, why = (sum(x[0] for x in fz), " + ".join(x[1] for x in fz)) if fz else min(med)
                d.update(i_max=round(a, 6), tier="part_rating", confidence="medium", i_max_src=why)
            elif low:
                a, why = min(low)
                d.update(i_max=round(a, 6), tier="part_rating", confidence="low", i_max_src=why)
        out[n] = d
    # grounds the plan does not cover: the largest rail returning on them
    if "rail_return" in tiers:
        on_net = defaultdict(set)
        for f in board.footprints:
            for p in f.pads:
                if p.net:
                    on_net[p.net].add(f.ref)
        for n, d in out.items():
            if d["kind"] != "ground" or "i_max" in d:
                continue
            best = None
            for m, e in out.items():
                if e["kind"] == "power" and e.get("i_max") and on_net[m] & on_net[n] and e["tier"] != "copper":
                    if best is None or e["i_max"] > best[0]:
                        best = (e["i_max"], m)
            if best:
                d.update(i_max=best[0], tier="rail_return", confidence="low",
                         i_max_src=f"largest rail returning on it: {best[1]} {best[0]:g} A")
    if "copper" in tiers:
        cu_board, cu_note = board, ""
        if copper_from is not None:
            cu_board = load(Path(copper_from)) if isinstance(copper_from, (str, Path)) else copper_from
            cu_note = " (human layout)"
        for n, d in out.items():
            prior = d.get("tier") == "dc_plan" and d["confidence"] == "medium"
            if "i_max" in d and d["confidence"] != "low" and not prior:
                continue
            c = copper_current(cu_board, n, rise, gate_margin)
            if not c:
                continue
            if prior:
                if c[0] < d["i_max"]:
                    # class-prior loads x margin that the designer's own widest copper could not carry: the
                    # board's author knew its current and the prior did not, so the prior only warns
                    d["confidence"] = "low"
                    d["i_max_src"] += (f"; over what own copper{cu_note} carries ({c[1]:g} mm: {c[0]:.2f} A), "
                                       "so low")
                continue
            if "i_max" not in d:
                d.update(i_max=round(c[0], 6), tier="copper", confidence="low",
                         i_max_src=f"own copper{cu_note}: {c[1]:g} mm carries {c[0]:.2f} A at {gate_margin:g} x "
                                   f"{rise:g} C")
            elif c[0] < d["i_max"]:
                # a rating is what a part can carry, not what the net draws: no more than the designer's own copper
                d["i_rating"] = d["i_max"]
                d["i_max"] = round(c[0], 6)
                d["i_max_src"] += f"; capped at own copper{cu_note} ({c[1]:g} mm carries {c[0]:.2f} A)"
    for n, d in list(out.items()):
        if "i_max" not in d:
            del out[n]
            continue
        p = plan_inj.get(n) or {}
        if any(v > 0 for v in p.values()) and any(v < 0 for v in p.values()):
            d["shape"], d["shape_src"] = {k: round(v, 9) for k, v in p.items()}, "dc plan"
        else:
            s = infer_shape(board, brief, n, ground=d["kind"] == "ground")
            if s:
                d["shape"], d["shape_src"] = s, "part roles"
            elif d["confidence"] == "medium" and d["kind"] != "ground":
                # no flow shape: width_check would put the whole current on every stub, so it only warns
                d["confidence"] = "low"
                d["i_max_src"] += "; no source/load shape, so low"
    meta = dict(power_nets=sum(1 for r in bnets.values() if (r or {}).get("role") in KIND), plan_error=plan_err,
                margin=margin, tiers=sorted(tiers), unresolved_inputs=sorted(boundaries))
    return out, meta


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("board")
    ap.add_argument("--operating")
    ap.add_argument("--json")
    a = ap.parse_args(argv)
    op = json.loads(Path(a.operating).read_text()) if a.operating else None
    est, meta = estimate(a.board, operating=op)
    for n, d in sorted(est.items()):
        print(f"{d['i_max']:8.3f} A  {d['confidence']:6} {d['tier']:11} {n}: {d['i_max_src']}"
              f" [shape: {d.get('shape_src', 'none')}]")
    print(f"net_current: {len(est)} of {meta['power_nets']} power nets estimated")
    if a.json:
        Path(a.json).write_text(json.dumps(dict(nets=est, source=meta), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
