# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Checks of the circuit itself: is each card the part it names, and can the netlist work?

Three groups, run by checks.Checker:

1. The card against what is known of its part (haslamsynth.partlib: haslam's parts library, else KiCad's symbol of the
   same name): pin numbers and functions, package, channel polarity, value and claimed ratings (`part.*_vs_library`).
2. The netlist against circuit facts that hold for any part: a diode or body diode across a supply, an LED that can
   never light, an enable tied to its off level, a feedback divider that sets another voltage than the rail
   declares, a supply pin on ground, a rail nothing feeds, a gate nothing holds, an open drain without a pull-up.
3. The netlist against what the library record states for the part: input range, fixed output voltage, reference,
   required output and bootstrap capacitors, gate threshold, charge current.

Severity: an error is a contradiction between two stated facts, or a circuit that cannot work or destroys a part at
its declared voltages. A warning is a likely fault that a stated reason may excuse. Both are waivable (Design.waive);
unwaived warnings of these checks are counted at the gate (checks.CONSEQUENCE). A check that lacks a fact says
nothing, or lists the part in `part.unverified`.
"""
import re

from . import lib as _lib
from . import partlib
from .ir import DesignError
from .partlib import pin_function, plain
from .units import parse_value

RAIL_TOLERANCE = 0.05       # assumed: the usual +/-5 % supply window of a rail whose range the design does not state
RAIL_KINDS = ("power", "hv", "mains", "high_current")
SERIES = ("resistor", "inductor", "fuse", "ptc", "switch", "other", "thermistor")

# LED forward voltage by colour at its rated current, V: chemistry (AlGaInP red to yellow, InGaN green to white)
LED_VF = {"red": 1.9, "orange": 2.0, "amber": 2.0, "yellow": 2.0, "green": 2.1, "blue": 3.0, "white": 3.0}
# Least current at which an indicator is seen in a lit room, A (assumed part, for the warning only): a 0603 chip LED
# gives about 50 mcd at 20 mA, in proportion to its current; it equals a white panel at 500 lx (500 lx x 0.8 / pi =
# 127 cd/m2) over its 1.6 x 0.8 mm face at 0.16 mcd.
LED_SEEN_A = 20e-3 * (127 * 1.6e-3 * 0.8e-3) / 50e-3


class CircuitChecks:
    def __init__(self, checker):
        self.c = checker
        self.d = checker.d
        self.add = checker.add
        self._refs = {}
        self._usb = {}
        self._claimed = set()          # parts whose claimed rating is already reported

    def run(self):
        self.check_cards()
        self.check_pin_nets()
        self.check_shorted()
        self.check_diodes()
        self.check_leds()
        self.check_transistors()
        self.check_supplies()
        self.check_enables()
        self.check_feedback()
        self.check_dividers()
        self.check_amplifiers()
        self.check_boost_inductor()
        self.check_converters()
        self.check_capacitors()
        self.check_switch_nodes()
        self.check_pullups()
        self.check_buses()
        self.check_usb_pairs()
        self.check_charge_current()

    # -- facts ----------------------------------------------------------------------------------
    def ref(self, p):
        k = id(p.defn)
        if k not in self._refs:
            generic = p.defn.generic or not p.defn.mpn
            self._refs[k] = None if generic else partlib.reference(p.defn, self.c.sym)
        return self._refs[k]

    def lib(self, p):
        """The parts library's record of a part (values with a source), or None."""
        r = self.ref(p)
        return r if r is not None and r.kind == "library" else None

    def functions(self, p, pin):
        """What a pin does: by the record of its number when the card's name says nothing, else by the card's name."""
        f = pin_function(pin.name)[0]
        r = self.ref(p)
        return f or (pin_function(r.text(pin.number))[0] if r else set())

    def pins(self, p, fn):
        """[(PinDef, Net or None)] of the pins with a function."""
        return [(x, p.conn.get(x.number)) for x in p.pins if fn in self.functions(p, x)]

    def pads(self, p):
        fp = p.defn.footprint
        if not self.c.fp or not fp or not self.c.fp.has(fp):
            return None
        from .layout import footprint_geometry
        try:
            return footprint_geometry(str(self.c.fp.path(fp)))[0]
        except (ValueError, OSError, IndexError):
            return None

    @staticmethod
    def is_ground(n):
        return n.kind in ("ground", "pe")

    def is_ref(self, n):
        """A net some circuit takes as its 0 V: a ground, or the reference of a domain (a floating supply's return, the
        source a gate drive rides on)."""
        return self.is_ground(n) or any(x.ref in (n.name, n.full_name) for x in self.d.domains.values())

    def is_rail(self, n):
        return n.kind in RAIL_KINDS or self.is_ground(n)

    def top(self, n):
        v = self.c.vabs(n)
        return v[1] if v else None

    def nominal(self, n):
        """(lo, typ, hi) V a rail runs at as the design states it: a converter's v_out, the net's v_typ, haslam's
        rail fact, a one-value range, else the voltage in its name ('+3V3', '5V0'); None when nothing states it."""
        for cv in self.d.converters:
            if cv.vout in (n.name, n.full_name):
                return cv.v_out
        v = n.v_typ
        if v is not None:
            v = v if isinstance(v, (tuple, list)) else (v, v, v)
            return tuple(map(float, v)) if len(v) == 3 else (float(v[0]), (v[0] + v[1]) / 2, float(v[1]))
        fact = (self.d.haslam.nets if self.d._haslam is not None else {}).get(n.name, {}).get("V_V")
        if isinstance(fact, (int, float)):
            return (float(fact),) * 3
        if n.v and n.v[0] == n.v[1]:
            return (n.v[0],) * 3
        x = rail_name_volts(n.name)
        return (x,) * 3 if x is not None else None

    @staticmethod
    def two(p):
        nets = list(p.conn.values())
        return nets if len(nets) == 2 else None

    @staticmethod
    def on_net(n):
        return [(r.part, r.pin) for r in n.pins if not r.part.dnp]

    def polarity(self, p):
        """'N', 'P' or None of a transistor: its symbol, else its record."""
        s = (p.defn.symbol or "").upper()
        m = re.search(r"Q_(N|P)(MOS|PN|NP|JFET)", s)
        if m:
            return m.group(1)
        r = self.ref(p)
        if r is not None and r.polarity:
            return r.polarity
        if p.defn.symbol and self.c.sym is not None and self.c.sym.has(p.defn.symbol):
            desc = partlib._prop(self.c.sym.get(p.defn.symbol), "Description")
            if re.search(r"\bP-?(ch|MOS)|\bPNP\b", desc, re.I):
                return "P"
            if re.search(r"\bN-?(ch|MOS)|\bNPN\b", desc, re.I):
                return "N"
        return None

    def terminals(self, p, *names):
        """The nets of a transistor's or diode's terminals by function; None unless each is on exactly one net."""
        out = []
        for fn in names:
            nets = {id(n): n for _, n in self.pins(p, fn) if n is not None}
            if len(nets) != 1:
                return None
            out.append(next(iter(nets.values())))
        return out

    def ak(self, p):
        """(anode net, cathode net) of a two-terminal diode or LED; None for a bidirectional or double one."""
        if (p.defn.symbol or "") in ("Device:D_TVS",):
            return None
        if len(p.conn) != 2 and not (len(p.conn) == 3 and sorted(  # a series pair conducts from its one A to its one K
                "".join(sorted(self.functions(p, x))) or plain(x.name) for x in p.pins) == ["COM", "anode", "cathode"]):
            return None
        return self.terminals(p, "anode", "cathode")

    def reach(self, net, through, stop=None):
        """Nets joined to `net` by parts of the categories `through` (a FET joins drain and source, a BJT collector
        and emitter); a rail is reached and not passed. {net: categories used on the way}."""
        out, todo = {net: frozenset()}, [net]
        while todo:
            n = todo.pop()
            if n is not net and (self.is_rail(n) or (stop and stop(n))):
                continue
            for p, pin in self.on_net(n):
                cat = p.defn.category
                if cat not in through:
                    continue
                if cat in ("mosfet", "bjt"):
                    ends = self.terminals(p, *(("drain", "source") if cat == "mosfet" else ("collector", "emitter")))
                    if not ends or n not in ends:
                        continue
                    others = [x for x in ends if x is not n]
                elif len(p.conn) == 2:
                    others = [x for x in p.conn.values() if x is not n]
                else:
                    continue
                for m in others:
                    if m not in out:
                        out[m] = out[n] | {cat}
                        todo.append(m)
        return out

    # -- 1. cards -------------------------------------------------------------------------------
    def check_cards(self):
        """Each part card against its record: pins, package, polarity, value, ratings."""
        seen, unverified = set(), {}
        for p in self.d.all_parts():
            defn = p.defn
            if id(defn) in seen:
                continue
            seen.add(id(defn))
            who = f"{p.ref} ({defn.mpn or p.value})"
            self._check_generic_power(p)
            if defn.generic or not defn.mpn or defn.category in ("connector", "mechanical", "testpoint", "heatsink"):
                continue
            r = self.ref(p)
            if r is None:
                if defn.category in ("ic", "module", "mosfet", "bjt", "diode", "opto", "tvs") and p.on_board \
                        and not self._kicad_card(defn):
                    unverified.setdefault(defn.mpn, []).append(p.ref)
                continue
            self._check_pins(p, r, who)
            if defn.category in ("mosfet", "bjt") and r.polarity:
                self._check_channel(p, r, who)
            if r.kind == "library":
                self._check_value(p, r, who)
                self._check_claims(p, r, who)
        if unverified:
            self.add("part.unverified", "info",
                     f"{len(unverified)} part(s) with no record in the parts library and no KiCad symbol of their name: "
                     f"pins and package rest on the card alone, check them against the datasheet: "
                     + ", ".join(f"{'/'.join(refs)} {m}" for m, refs in sorted(unverified.items())),
                     sorted(x for v in unverified.values() for x in v))
        if not partlib.library_available():
            self.add("part.library_unavailable", "warning", "haslam is not importable (put haslam/src on PYTHONPATH): "
                     "no part card was compared with the parts library")

    def _kicad_card(self, defn):
        """The card takes its pins straight from KiCad's symbol of this very part."""
        if not defn.symbol or defn.pinmap or defn.pin_names:
            return False
        sym, _ = partlib.kicad_symbol(defn.mpn, self.c.sym)
        return sym is not None and sym.lib_id == defn.symbol

    def _check_pins(self, p, r, who):
        defn, geo = p.defn, self.pads(p)
        fits, text = (None, "")
        if defn.footprint and r.package:
            fits, text = partlib.compare_package(defn.footprint, r, geo)
        # a generic name ("2N7002", "S8050") is made by several makers in several packages; an ordering code is not
        same = partlib.same_maker(defn.manufacturer, r.manufacturer)
        if fits is False:
            sure = r.exact and same and r.kind == "library" and defn.manufacturer
            other = "the part does not fit, or this is another ordering code" if same and defn.manufacturer else \
                f"the record is {r.manufacturer or 'another maker'}'s part; " + (
                    "this maker's is not in the library, so its package is not checked" if not same else
                    "state the card's manufacturer if yours is another's")
            self.add("part.package_vs_library", "error" if sure else "info" if not same else "warning",
                     f"{who}: footprint {text} ({r.label}): {other}", [p.ref])
            return                              # the pin table is that of another package
        if fits is None and not r.exact:
            return
        diffs = partlib.compare_pins([(x.number, x.name, x.type) for x in p.pins], r,
                                     {q.number for q in geo} if geo else None)
        bad = [t for k, t in diffs if k in ("differs", "missing", "extra")]
        if bad:
            tht = (partlib.package(r.package) or ("",))[0].startswith("TO-92")
            self.add("part.pins_vs_library", "warning" if tht and not same else "error",
                     f"{who}: the card's pins are not the part's ({r.label}): " + "; ".join(bad[:6])
                     + (f"; and {len(bad) - 6} more" if len(bad) > 6 else ""), [p.ref])

    def _check_channel(self, p, r, who):
        s = (p.defn.symbol or "").upper()
        m = re.search(r"Q_(N|P)(MOS|PN|NP|JFET)", s)
        if m and m.group(1) != r.polarity:
            name = {"mosfet": {"N": "N-channel", "P": "P-channel"}, "bjt": {"N": "NPN", "P": "PNP"}}[p.defn.category]
            self.add("part.polarity_vs_library", "error",
                     f"{who}: the card is {name[m.group(1)]} ({p.defn.symbol}), the part is {name[r.polarity]} "
                     f"({r.label})", [p.ref])

    def _check_value(self, p, r, who):
        key, unit, scale = {"capacitor": ("capacitance_uF", "uF", 1e-6),
                            "inductor": ("inductance_uH", "uH", 1e-6)}.get(r.cls, (None, None, None))
        if key is None or not r.exact:
            return
        have, want = parse_value(re.sub(r"[HF]$", "", str(p.value or ""))), r.value(key)
        if have and want and abs(have / (want * scale) - 1) > 0.25:      # wider than any +/-20 % part's own tolerance
            self.add("part.value_vs_library", "error",
                     f"{who}: value {p.value} on the card, {want:g} {unit} in {r.label}", [p.ref])

    # record parameter, the pins it limits (function, function), what it is
    LIMITS = {"mosfet": [("vds_max_V", "drain", "source", "V(DS)"), ("vgs_max_V", "gate", "source", "V(GS)")],
              "bjt": [("vceo_max_V", "collector", "emitter", "V(CE)")],
              "diode": [("vrrm_V", "cathode", "anode", "reverse voltage")],
              "regulator": [("vin_abs_max_V", "vin", "gnd", "input voltage")],
              "controller": [("vin_abs_max_V", "vin", "gnd", "input voltage"), ("en_abs_max_V", "en", "gnd", "enable voltage")],
              "charger": [("vin_abs_max_V", "vin", "gnd", "input voltage")]}

    def _check_claims(self, p, r, who):
        """The card's voltage limits may be tighter than the record's, not looser; a limit the card leaves out is
        checked against the nets here (one the card states is checked by rating.voltage)."""
        rat = p.defn.ratings
        for key, fa, fb, what in self.LIMITS.get(r.cls, ()):
            most = r.value(key, ("max", "typ"))
            if not most and key == "vin_abs_max_V" and "absolute max" in (r.params.get("vin_V") or {}).get("cond", ""):
                most = r.value("vin_V", ("max",))
            if not most:
                continue
            most = abs(most)
            if fa == "vin":
                pa = [x for x, _ in self.supply_pins(p)]
            else:
                pa = [x for x, _ in self.pins(p, fa)]
            pb = [x for x, _ in self.pins(p, fb)]
            claim = None
            for lim in rat.limits:
                a, b = ({str(k) for k in g} for g in (lim.a, lim.b))
                named = lambda pins, g: any(x.number in g or x.name in g for x in pins)
                if (named(pa, a) and named(pb, b)) or (named(pa, b) and named(pb, a)):
                    claim = min(claim or lim.v_max, lim.v_max)
            if claim is None and rat.v_max and len(p.pins) == 2:
                claim = rat.v_max
            if claim is not None:
                if claim > most * 1.001:
                    self.add("part.rating_vs_library", "error" if r.exact else "warning",
                             f"{who}: the card allows {what} {claim:g} V, the part {most:g} V ({r.label})", [p.ref])
                else:
                    continue
            for q in [x for x in self.d.all_parts() if x.defn is p.defn]:
                worst = None
                for x in pa:
                    for y in pb:
                        a, b = q.conn.get(x.number), q.conn.get(y.number)
                        rng = self.c.vdiff(a, b) if a is not None and b is not None else None
                        if rng is None:
                            continue
                        v = max(rng) if fa in ("cathode", "vin", "en") else max(abs(rng[0]), abs(rng[1]))
                        if worst is None or v > worst[0]:
                            worst = (v, a, b)
                if worst and worst[0] > most * 1.001:
                    self.add("rating.library", "error" if r.exact else "warning",
                             f"{q.ref} ({q.value}): {what} up to {worst[0]:.3g} V between {worst[1].full_name} and "
                             f"{worst[2].full_name}, above the part's {most:g} V ({r.label})", [q.ref])

    def _check_generic_power(self, p):
        """A generic resistor (value and package, any maker) is bought as the common part of its package: a higher
        power on its card names a part nobody chose."""
        defn = p.defn
        if defn.category != "resistor" or not defn.generic or defn.mpn or not defn.ratings.p_max \
                or defn.fields.get("LCSC") or p.fields.get("LCSC"):
            return
        m = re.search(r"R_(\d{4})_\d{4}Metric", defn.footprint or "")
        std = _lib.R_PKG.get(m.group(1)) if m else None
        if std and defn.ratings.p_max > std[1] * 1.001:
            self.add("part.generic_rating", "error",
                     f"{p.ref} ({p.value} {m.group(1)}): the card claims {defn.ratings.p_max:g} W for a generic resistor, "
                     f"but its package's common part is rated {std[1]:g} W: name the part (mpn=) or its LCSC code", [p.ref])

    # -- 2. netlist -----------------------------------------------------------------------------
    GROUND_NAMES = {"GND", "GROUND", "VSS", "PGND", "AGND", "SGND", "DGND", "0V", "PGND1", "PGND2", "GND1", "GND2"}
    SUPPLY_NAMES = {"VIN", "VCC", "VDD", "VBUS", "PVIN", "AVDD", "DVDD", "AVIN", "VDDIO", "VDDA", "V+", "+"}

    def check_pin_nets(self):
        """A pin named as a ground on a supply, or as a supply on a ground."""
        for p in self.d.all_parts():
            r = self.ref(p)
            for x in p.pins:
                n = p.conn.get(x.number)
                if n is None or x.type == "no_connect":
                    continue
                names = {plain(x.name)} | ({plain(r.text(x.number))} if r and not x.name else set())
                if names & (self.GROUND_NAMES | {"-"}) and not self.is_ref(n) and n.kind in RAIL_KINDS \
                        and (p.defn.category == "connector" or "-" not in names) and (self.top(n) or 0) > 0:
                    self.add("circuit.pin_on_wrong_net", "error",
                             f"{p.ref} ({p.value}) pin {x.number} is a ground ({x.name}) and is on {n.full_name}, a "
                             f"{n.kind} net", [p.ref, n.full_name])
                elif (names & self.SUPPLY_NAMES or (x.type == "power_in" and "vin" in self.functions(p, x)
                                                    and "gnd" not in self.functions(p, x))) \
                        and n.kind == "ground" and not (p.defn.category != "connector" and "+" in names):
                    self.add("circuit.pin_on_wrong_net", "error",
                             f"{p.ref} ({p.value}) pin {x.number} is a supply ({x.name}) and is on the ground net "
                             f"{n.full_name}", [p.ref, n.full_name])
        self._connector_polarity()

    def _connector_polarity(self):
        bare = []
        for p in self.d.all_parts():
            if p.defn.category != "connector" or not p.on_board:
                continue
            nets = list(p.conn.values())
            if not (any(n.kind in RAIL_KINDS for n in nets) and any(n.kind == "ground" for n in nets)):
                continue
            if all(re.fullmatch(r"(PIN_?)?\d*", plain(x.name)) for x in p.pins):
                bare.append(p.ref)
        if bare:
            self.add("circuit.connector_polarity", "info",
                     f"{', '.join(bare)}: a supply and ground on unnamed contacts, so a reversed connection cannot be "
                     f"found here; name them (pin_names={{'1': '+', '2': '-'}}, from the mating plug's drawing)", bare)

    def check_shorted(self):
        """A two-terminal part with both ends on one net does nothing."""
        for p in self.d.all_parts():
            if len(p.pins) == 2 and len(p.conn) == 2 and p.defn.category not in ("connector", "mechanical", "testpoint",
                                                                                 "heatsink", "other", "switch"):
                a, b = p.conn.values()
                if a is b:
                    self.add("circuit.shorted_part", "error",
                             f"{p.ref} ({p.value}) has both terminals on {a.full_name}", [p.ref, a.full_name])

    def _switch_pins(self, n):
        """Converter switch-node pins on a net."""
        return [(p, x) for p, x in self.on_net(n) if p.defn.category in ("ic", "module")
                and "sw" in self.functions(p, x) and (plain(x.name) not in ("OUT", "OUTPUT") or self._is_switcher(p))]

    def _is_switcher(self, p):
        r = self.ref(p)
        return bool(r and r.cls == "controller") or any(cv.ref == p.ref and cv.topology != "linear"
                                                        for cv in self.d.converters)

    def check_diodes(self):
        """A diode (or TVS, or zener) whose forward direction shorts a supply, a switch node or a protected line."""
        for p in self.d.all_parts():
            cat = p.defn.category
            if cat not in ("diode", "tvs") or p.dnp:
                continue
            ends = self.ak(p)
            if not ends:
                continue
            a, k = ends
            va = self.c.vabs(a)
            if a is k or va is None or va[0] < -1.0 or va[1] <= 1.0 or self.is_ground(a):
                continue
            clamp = cat == "tvs" or p.defn.ratings.vz
            hard = self.reach(k, ("mosfet", "bjt", "switch", "fuse", "ptc"))
            low = [q for q, x in self.on_net(k) if self.functions(q, x) & {"drain", "collector"} and self.polarity(q) == "N"
                   and any(m.kind == "ground" for t in [self.terminals(q, "source" if q.defn.category == "mosfet" else "emitter")]
                           if t for m in self.reach(t[0], ("mosfet", "bjt", "switch", "fuse", "ptc", "resistor", "other")))]
            if self.is_ground(k) and self.c.vdiff(a, k) and self.c.vdiff(a, k)[1] > 1.0 and \
                    (clamp or a.kind in (*RAIL_KINDS, "switching") or self._switch_pins(a)):
                self.add("circuit.diode_forward", "error",
                         f"{p.ref} ({p.value}) has its anode on {a.full_name} and its cathode on {k.full_name}: it "
                         f"conducts forward and holds {a.full_name} at one diode drop; its cathode belongs on "
                         f"{a.full_name}", [p.ref, a.full_name])
            elif a.kind in RAIL_KINDS and not clamp and (low or any(n.kind == "ground" for n in hard)):
                self.add("circuit.diode_forward", "error",
                         f"{p.ref} ({p.value}) conducts from {a.full_name} through its cathode net {k.full_name} and a "
                         f"switch to ground with no load to limit the current: it is reversed", [p.ref, k.full_name])
            elif a.kind in RAIL_KINDS and self._switch_pins(k) and not any(
                    "boot" in self.functions(q, x) for q, x in self.on_net(k)):
                self.add("circuit.diode_forward", "error",
                         f"{p.ref} ({p.value}) conducts from {a.full_name} into the switch node {k.full_name} whenever "
                         f"that is low: it is reversed", [p.ref, k.full_name])
            elif k.kind in RAIL_KINDS and not self.is_ground(k) and any(
                    "boot" in self.functions(q, x) for q, x in self.on_net(a) if q.defn.category in ("ic", "module")):
                self.add("circuit.diode_forward", "error",
                         f"{p.ref} ({p.value}) conducts from the bootstrap net {a.full_name} into {k.full_name}: it never "
                         f"charges the bootstrap capacitor and discharges it when the switch node rises; it is reversed",
                         [p.ref, a.full_name])
            elif clamp and k.kind in RAIL_KINDS and a.kind in RAIL_KINDS:
                na, nk = self.nominal(a), self.nominal(k)
                if na and nk and na[1] - nk[1] > 1.0:
                    self.add("circuit.diode_forward", "error",
                             f"{p.ref} ({p.value}) conducts forward from {a.full_name} ({na[1]:g} V) to {k.full_name} "
                             f"({nk[1]:g} V)", [p.ref])

    def _led_ends(self, p):
        if p.defn.category == "led" or p.defn.category == "opto":
            return self.terminals(p, "anode", "cathode")
        return None

    def _outside(self, nets, p):
        """Other parts on these nets that may drive them in a way the netlist does not show (ICs, connectors, ...)."""
        known = SERIES + ("led", "mosfet", "bjt", "testpoint", "mechanical", "diode", "tvs")
        return [q for n in nets if not self.is_rail(n) for q, _ in self.on_net(n)
                if q is not p and q.defn.category not in known and not q.defn.category.startswith("capacitor")]

    def check_leds(self):
        """An LED (or optocoupler input) that can never conduct, has no current limit, or gets a current outside
        what its card allows and the eye sees."""
        for p in self.d.all_parts():
            ends = self._led_ends(p)
            if not ends or p.dnp or ends[0] is ends[1]:
                continue
            a, k = ends
            through = SERIES + ("mosfet", "bjt")
            ra, rk = self.reach(a, through), self.reach(k, through)
            loose = self._outside(list(ra), p) + self._outside(list(rk), p) + \
                [q for n in (*ra, *rk) if not self.is_rail(n) for q, _ in self.on_net(n)
                 if q is not p and q.defn.category in ("led", "diode", "tvs")]
            up = [self.top(n) for n in ra if self.is_rail(n)]
            down = [self.c.vabs(n)[1] for n in rk if self.is_rail(n) and self.c.vabs(n)]
            if loose or not up or not down or None in up or self.c.root(a) is not self.c.root(k):
                self._led_direct(p, a, k)
                continue
            if max(up) <= min(down):
                self.add("circuit.led_reversed", "error",
                         f"{p.ref} ({p.value}) can never light: its anode ({a.full_name}) reaches at most {max(up):.3g} V "
                         f"and its cathode ({k.full_name}) no less than {min(down):.3g} V", [p.ref])
                continue
            limits = {"resistor", "inductor", "thermistor", "ptc"}
            used = [ra[n] for n in ra if self.is_rail(n) and self.top(n) == max(up)] + \
                [rk[n] for n in rk if self.is_rail(n) and self.c.vabs(n)[1] == min(down)]
            if not any(u & limits for u in used):
                self.add("circuit.led_no_resistor", "error",
                         f"{p.ref} ({p.value}) sits between {max(up):.3g} V and {min(down):.3g} V with nothing in series "
                         f"to limit its current", [p.ref])
                continue
            if p.defn.category == "led":
                self._led_current(p, a, k)

    def _led_direct(self, p, a, k):
        if p.defn.category != "led":
            return
        others = [(q, x) for n in (a, k) for q, x in self.on_net(n) if q is not p]
        cats = {q.defn.category for q, _ in others}
        pins = [x for q, x in others if q.defn.category in ("ic", "module")]
        if cats <= {"ic", "module"} and pins and any(self.is_rail(n) for n in (a, k)) \
                and all(x.type in ("bidirectional", "output", "tri_state", "power_out", "power_in") for x in pins) \
                and any(x.type in ("bidirectional", "output", "tri_state") for x in pins):
            self.add("circuit.led_no_resistor", "warning",
                     f"{p.ref} ({p.value}) runs straight from an IC pin to a rail with no series resistor; if the pin is "
                     f"a constant-current LED output, say so in a waiver", [p.ref])

    def _led_current(self, p, a, k):
        """The current of an LED in one unbranched string from a rail through resistors and switches to another."""
        ohms, ends = 0.0, []
        for start in (a, k):
            n, prev = start, p
            for _ in range(8):
                if self.is_rail(n):
                    break
                nxt = [(q, x) for q, x in self.on_net(n) if q is not prev
                       and not q.defn.category.startswith("capacitor") and q.defn.category != "testpoint"]
                if len(nxt) != 1:
                    return
                q = nxt[0][0]
                if q.defn.category == "resistor" and self.two(q):
                    r = parse_value(q.value)
                    if r is None:
                        return
                    ohms += r
                    m = next(x for x in q.conn.values() if x is not n)
                elif q.defn.category in ("mosfet", "bjt"):
                    t = self.terminals(q, *(("drain", "source") if q.defn.category == "mosfet" else ("collector", "emitter")))
                    if not t or n not in t:
                        return
                    m = next(x for x in t if x is not n)
                elif q.defn.category in ("fuse", "switch", "ptc") and self.two(q):
                    m = next(x for x in q.conn.values() if x is not n)
                else:
                    return
                n, prev = m, q
            ends.append(n)
        if not ohms or not all(self.is_rail(n) for n in ends):
            return
        nom = [self.nominal(n) or ((self.top(n),) * 3 if self.top(n) is not None else None) for n in ends]
        if None in nom:
            return
        color = next((c for c in LED_VF if c in f"{p.value} {p.defn.value} {p.defn.description}".lower()), None)
        vf = parse_value(re.sub(r"V$", "", str(p.defn.fields.get("Vf", "")))) or LED_VF.get(color, 2.0)
        i = (nom[0][2] - nom[1][0] - vf) / ohms
        how = f"({nom[0][2]:.3g} V - Vf {vf:.2g} V) / {ohms:g} ohm = {i * 1e3:.3g} mA"
        most = p.defn.ratings.i_max
        if most and i > most * 1.001:
            self.add("circuit.led_current", "error", f"{p.ref} ({p.value}): {how}, above its {most * 1e3:g} mA", [p.ref])
        elif i < LED_SEEN_A:
            self.add("circuit.led_current", "warning",
                     f"{p.ref} ({p.value}): {how}, too little to be seen in a lit room (assumed: a chip LED of 50 mcd at "
                     f"20 mA needs {LED_SEEN_A * 1e6:.0f} uA)", [p.ref])

    def _holders(self, n, p):
        """What keeps a net at a level by itself: a resistor (chain) to a rail."""
        return any(self.is_rail(m) for m in self.reach(n, ("resistor", "inductor")) if m is not n)

    def check_transistors(self):
        for p in self.d.all_parts():
            if p.dnp:
                continue
            if p.defn.category == "mosfet":
                self._check_fet(p)
            elif p.defn.category == "bjt":
                self._check_bjt(p)
            elif p.defn.category == "relay":
                self._check_coil(p)

    def _check_fet(self, p):
        t = self.terminals(p, "drain", "gate", "source")
        pol = self.polarity(p)
        if not t:
            return
        d, g, s = t
        name = f"{p.ref} ({p.value})"
        if pol == "N" and d.kind == "ground" and not self.is_ground(s) and (self.top(s) or 0) > 1.0:
            self.add("circuit.fet_reversed", "error",
                     f"{name}: an N-channel FET with its drain on ground and its source on {s.full_name}: the body diode "
                     f"conducts whatever the gate does; drain and source are swapped", [p.ref])
        if pol == "P" and s.kind == "ground" and not self.is_ground(d) and (self.top(d) or 0) > 1.0:
            self.add("circuit.fet_reversed", "error",
                     f"{name}: a P-channel FET with its source on ground and its drain on {d.full_name}: the body diode "
                     f"conducts whatever the gate does; drain and source are swapped", [p.ref])
        # the gate net and what is behind its series resistors
        gate = [m for m in self.reach(g, ("resistor", "inductor")) if m is g or not self.is_rail(m)]
        others = [(q, x) for m in gate for q, x in self.on_net(m) if q is not p]
        active = [q for q, x in others if q.defn.category in ("mosfet", "bjt", "opto")
                  or (q.defn.category in ("ic", "module") and x.type not in ("input", "power_in"))]
        if pol == "P" and d.kind in RAIL_KINDS and not self.is_rail(g) and active \
                and not any(q is not p and q.defn.category == "mosfet" and "source" in self.functions(q, x)
                            for q, x in self.on_net(s)) and not self._fed(s, {p.ref}):
            self.add("circuit.fet_reversed", "warning",
                     f"{name}: a switched P-channel FET with its drain on the supply {d.full_name} and its source on "
                     f"{s.full_name}: its body diode feeds {s.full_name} when it is off; the source belongs on the "
                     f"supply (unless this blocks reverse current on purpose)", [p.ref])
        if not self.is_rail(g) and not self._holders(g, p):
            push = [q for q, x in others if q.defn.category in ("ic", "module", "opto")
                    and x.type in ("output", "power_out", "passive", "unspecified", "open_emitter")]
            clamp = [q for q, x in others if q.defn.category in ("diode", "transformer")]
            if not push and not (clamp and active):
                src = sorted({q.ref for q, _ in others if not q.defn.category.startswith("capacitor")
                              and q.defn.category not in ("resistor", "testpoint")})
                self.add("circuit.floating_gate", "warning",
                         f"{name}: nothing holds its gate ({g.full_name}) while {', '.join(src) or 'nothing'} does not "
                         f"drive it (a pin in reset, an open connector): add a resistor to its source", [p.ref, g.full_name])
        self._gate_drive(p, g, s, pol, name)
        self._high_side(p, d, g, s, pol, name, bool(active) or any(q.defn.category == "connector" for q, _ in others))

    def _high_side(self, p, d, g, s, pol, name, driven):
        """A FET between a supply and its load whose gate cannot go far enough: an N-channel gate never above the
        supply, a P-channel gate never near it."""
        if self.is_rail(g) or not driven:
            return
        supply = d if pol == "N" else s
        if supply.kind not in RAIL_KINDS or self.is_ref(d) or self.is_ref(s) or self.c.vabs(g) is None:
            return
        volts = (self.nominal(supply) or (None,) * 3)[1] or self.top(supply)
        high = self.top(g)
        if volts is None or volts <= 0 or high >= volts:
            return
        if pol == "N" and self._fed(d, {p.ref}):
            self.add("circuit.high_side", "warning",
                     f"{name}: an N-channel FET with its drain on {d.full_name} ({volts:g} V) and a gate ({g.full_name}) "
                     f"that reaches at most {high:.3g} V: it is a source follower, {s.full_name} stays below the gate and "
                     f"the FET takes the rest", [p.ref, g.full_name])
        r = self.lib(p)
        th = r.value("vgs_th_V", ("max", "typ")) if r else None
        if pol == "P" and th and volts - high > abs(th):
            self.add("circuit.high_side", "error",
                     f"{name}: its source is on {s.full_name} ({volts:g} V) and its gate ({g.full_name}) reaches at most "
                     f"{high:.3g} V: {volts - high:.3g} V stay on the gate, above its threshold {abs(th):g} V "
                     f"({r.label}), so it never turns off", [p.ref, g.full_name])

    def _gate_drive(self, p, g, s, pol, name):
        r, rng = self.lib(p), self.c.vdiff(g, s)
        if r is None or rng is None or pol is None or self.is_ground(g) and self.is_ground(s):
            return
        most = rng[1] if pol == "N" else -rng[0]
        lo, hi = r.value("vgs_th_V", ("min", "typ")), r.value("vgs_th_V", ("max", "typ"))
        if lo is None or most <= 0.05:
            return
        th = f"{lo:g} to {hi:g} V" if hi != lo else f"{lo:g} V"
        drive = f"{name}: at most {most:.3g} V gate to source ({g.full_name} to {s.full_name})"
        if most < lo:
            self.add("circuit.gate_drive", "error", f"{drive}, below its threshold {th} ({r.label}): it never turns on", [p.ref])
        elif most < hi:
            self.add("circuit.gate_drive", "warning", f"{drive}, inside its threshold range {th} ({r.label}): some parts of "
                     f"the lot never turn on", [p.ref])
        else:
            # below the lowest gate voltage with a stated on-resistance: triode law, R ~ 1 / (VGS - Vth), worst threshold
            rows = [(float(m.group(1)), v.get("max", v.get("typ"))) for k, v in r.params.items()
                    if k.startswith("rds_on") and "model" not in k and "5C" not in k and "0C" not in k
                    for m in [re.search(r"VGS\s*=?\s*[-–]?\s*(\d+(?:\.\d+)?)\s*V", v.get("cond", ""))] if m]
            low = min(rows, default=None)
            if low and low[1] and most < low[0] * (1 - RAIL_TOLERANCE) and low[0] > hi:
                est = low[1] * (low[0] - hi) / (most - hi) if most > hi else float("inf")
                self.add("circuit.gate_drive", "info", f"{drive}; its on-resistance is stated from {low[0]:g} V "
                         f"({low[1]:g} mohm, {r.label}): estimated up to {est:.3g} mohm here", [p.ref])

    def _check_bjt(self, p):
        t = self.terminals(p, "base", "emitter")
        if not t or self.polarity(p) is None:
            return
        b, e = t
        pol = self.polarity(p)
        fixed = self.is_ground(e) if pol == "N" else (e.kind in RAIL_KINDS)
        drive = [q for q, x in self.on_net(b) if q is not p and q.defn.category in ("ic", "module")
                 and x.type in ("output", "bidirectional", "tri_state", "power_out")]
        if not drive and pol == "N" and (self.top(b) or 0) > 1.0:
            drive = [q for q, _ in self.on_net(b) if q.defn.category == "connector"]      # over 1 V declared on a junction
        rail = self.is_rail(b) and b is not e and (not self.is_ground(b) if pol == "N" else b is not e)
        if fixed and (drive or rail):
            self.add("circuit.base_no_resistor", "error",
                     f"{p.ref} ({p.value}): its base is driven straight from "
                     f"{b.full_name if rail else ', '.join(q.ref for q in drive)} with its emitter on {e.full_name}: "
                     f"nothing limits the base current; add a base resistor", [p.ref])

    def _check_coil(self, p):
        """A relay coil switched by a transistor needs a path for its current when that turns off."""
        for x in p.pins:
            n = p.conn.get(x.number)
            if n is None or self.is_rail(n):
                continue
            sw = [q for q, y in self.on_net(n) if q.defn.category in ("mosfet", "bjt")
                  and self.functions(q, y) & {"drain", "collector"}]
            for q in {id(q): q for q, _ in self.on_net(n) if q.defn.category == "diode"}.values() if sw else ():
                ends = self.ak(q)
                if ends and ends[1] is n and self.is_rail(ends[0]) and not self.is_ground(ends[0]) \
                        and all(self.polarity(s) == "N" for s in sw) \
                        and not any(f.check == "circuit.diode_forward" and q.ref in f.objects for f in self.c.findings):
                    self.add("circuit.diode_forward", "error",
                             f"{q.ref} ({q.value}) lies across the coil of {p.ref} with its anode on {ends[0].full_name}: it "
                             f"conducts whenever {sw[0].ref} turns on; the cathode belongs on {ends[0].full_name}", [q.ref])
            if sw and not any(q.defn.category in ("diode", "tvs", "mov") for q, _ in self.on_net(n)):
                self.add("circuit.coil_no_diode", "error",
                         f"{p.ref} ({p.value}): {sw[0].ref} switches its coil and no diode, zener or varistor is on "
                         f"{n.full_name}: the coil's current drives that net past the transistor's rating at turn-off",
                         [p.ref, sw[0].ref])

    # -- supplies -------------------------------------------------------------------------------
    def supply_pins(self, p):
        """[(PinDef, Net)] of a regulator's or IC's main input: VIN, IN, PVIN before VCC, VDD."""
        r = self.ref(p)
        rows = [(x, n) for x, n in self.pins(p, "vin") if "gnd" not in self.functions(p, x)
                and not (r and r.cls == "charger" and re.match(r"V?BAT", plain(x.name)))]       # a charger's output
        first = [(x, n) for x, n in rows if re.match(r"P?A?V?IN(PUT|A|P)?\d?$|VI$|VBUS$|VSUP", plain(x.name))]
        return first or rows

    def _fed(self, n, without=()):
        """Whether anything can supply a net, through passives, diodes and transistors."""
        through = SERIES + ("diode", "led", "tvs")
        seen, todo = {n}, [n]
        while todo:
            m = todo.pop()
            if m.external and not (without and m is n):
                return True
            for q, x in self.on_net(m):
                if q.ref in without:
                    continue
                cat = q.defn.category
                if cat.startswith("capacitor") or cat in ("testpoint", "mechanical", "mov"):
                    continue
                if cat in ("ic", "module", "opto"):
                    if x.type in ("power_in", "input", "no_connect", "open_collector") or "gnd" in self.functions(q, x):
                        continue
                    return True
                if cat in through or cat in ("mosfet", "bjt"):
                    if self.is_ground(m):
                        continue
                    if cat in ("mosfet", "bjt"):
                        if self.functions(q, x) & {"gate", "base"}:
                            continue
                        nxt = [y for z, y in ((z, q.conn.get(z.number)) for z in q.pins)
                               if y is not None and not self.functions(q, z) & {"gate", "base"}]
                    elif cat in ("diode", "led") and self.ak(q):
                        a, k = self.ak(q)
                        nxt = [a] if m is k else []           # a diode feeds its cathode only
                    else:
                        nxt = list(q.conn.values())
                    for y in nxt:
                        if y not in seen and not self.is_ground(y):
                            seen.add(y)
                            todo.append(y)
                    continue
                return True                                   # connector, transformer, relay, battery, crystal, ...
        return False

    def check_supplies(self):
        done = set()
        for p in self.d.all_parts():
            if p.dnp:
                continue
            for x in p.pins:
                n = p.conn.get(x.number)
                if n is None or x.type != "power_in" or n in done or self.is_ground(n):
                    continue
                done.add(n)
                if not self._fed(n):
                    self.add("circuit.unpowered", "error",
                             f"nothing feeds {n.full_name} (supply pin {p.ref}.{x.number} {x.name}): no output, connector "
                             f"or diode towards it", [n.full_name, p.ref])
            r = self.lib(p)
            if r is None or r.cls not in ("regulator", "controller", "charger") or r.polarity == "N":
                continue
            self._check_input(p, r)
            if r.cls == "regulator":
                self._check_fixed_output(p, r)
            if r.cls == "charger" and r.exact:
                self._check_charger(p, r)

    def _check_input(self, p, r):
        rng = r.params.get("vin_V") or {}
        lo, hi = rng.get("min"), rng.get("max")
        if hi is None:                  # some sheets print no operating range, only the absolute maximum (AMS1117)
            hi = (r.params.get("vin_abs_max_V") or {}).get("max")
        for x, n in self.supply_pins(p)[:1]:
            nom = self.nominal(n) if n is not None else None
            # Some records only publish an absolute maximum. It can rule out
            # an input, but cannot establish a valid operating range.
            if hi is None and n is not None:
                absolute = r.value("vin_abs_max_V", ("max",))
                peak = self._over_ground(p, n)
                if absolute is not None and peak is not None and peak > absolute:
                    self.add("circuit.input_range", "error" if r.exact else "warning",
                             f"{p.ref} ({p.value}): {n.full_name} reaches {peak:g} V, above the input "
                             f"absolute maximum of {absolute:g} V ({r.label})", [p.ref])
            if n is not None and nom is None and self.top(n):
                self._input_top(p, r, n, lo, hi)
            if nom is None:
                continue
            who = f"{p.ref} ({p.value}): its input {n.full_name}"
            if hi is not None and nom[1] > hi * 1.001 or lo is not None and nom[1] < lo * 0.999:
                self.add("circuit.input_range", "error",
                         f"{who} runs at {nom[1]:g} V, outside the part's {_rng(lo, hi)} V ({r.label})", [p.ref])
            elif hi is not None and nom[2] > hi * 1.001 or lo is not None and nom[0] < lo * 0.999:
                self.add("circuit.input_range", "warning",
                         f"{who} runs from {nom[0]:g} to {nom[2]:g} V, partly outside the part's {_rng(lo, hi)} V "
                         f"({r.label})", [p.ref])
            out = next((m for _, m in self.pins(p, "out") if m is not None), None)
            vo = self.nominal(out) if out is not None and out is not n else None
            drop = r.value("dropout_mV", ("typ", "max"))
            at = r.value("dropout_at_A")
            if r.cls == "regulator" and vo and drop is not None and nom[1] < vo[1]:
                self.add("circuit.dropout", "error",
                         f"{who} runs at {nom[1]:g} V, below its output {out.full_name} {vo[1]:g} V", [p.ref])
            elif r.cls == "regulator" and vo and drop is not None and nom[1] - vo[1] < drop / 1e3:
                self.add("circuit.dropout", "warning",
                         f"{who} is {nom[1] - vo[1]:.3g} V above {out.full_name}; the part drops {drop / 1e3:g} V"
                         + (f" at {at:g} A" if at else "") + f" ({r.label}): the output is not regulated there", [p.ref])

    def _input_top(self, p, r, n, lo, hi):
        """The input's highest declared voltage, when no nominal one is stated."""
        top, who = self._over_ground(p, n), f"{p.ref} ({p.value}): its input {n.full_name}"
        if not top:
            return
        out = next((m for _, m in self.pins(p, "out") if m is not None), None)
        vo = (self.nominal(out) or (None,) * 3)[1] if out is not None and out is not n else None
        vo = vo or (r.value("vout_V", ("typ",)) if r.cls == "regulator" and "reference_V" not in r.params else None)
        if lo is not None and top < lo * 0.999 or r.cls == "regulator" and vo and "dropout_mV" in r.params and top < vo:
            self.add("circuit.input_range", "error",
                     f"{who} is declared at most {top:g} V, below the {lo if lo is not None and top < lo else vo:g} V the part "
                     f"needs ({r.label})", [p.ref])
        elif hi is not None and top > hi * 1.001:
            self.add("circuit.input_range", "warning",
                     f"{who} reaches {top:g} V, above the part's {hi:g} V ({r.label})", [p.ref])

    def _check_charger(self, p, r):
        v = r.params.get("vreg_V") or {}
        least = v.get("min", v.get("typ"))
        for x in p.pins:
            n = p.conn.get(x.number)
            top = self._over_ground(p, n) if n is not None else None
            if top and re.match(r"V?BAT", plain(x.name)) and least and least > top:
                self.add("circuit.output_voltage", "error",
                         f"{p.ref} ({p.value}) charges to {v.get('typ', least):g} V ({r.label}); {n.full_name} is declared at "
                         f"most {top:g} V", [p.ref, n.full_name])
                return

    def _over_ground(self, p, n):
        """The highest declared voltage of a net over the part's own ground pin."""
        gnd = next((m for _, m in self.pins(p, "gnd") if m is not None), None)
        rng = self.c.vdiff(n, gnd) if gnd is not None else None
        return rng[1] if rng else None

    def _check_fixed_output(self, p, r):
        if "reference_V" in r.params or "set_current_uA" in r.params or not r.exact:
            return
        v = r.params.get("vout_V") or {}
        typ = v.get("typ")
        out = next((m for _, m in self.pins(p, "out") if m is not None), None)
        nom = self.nominal(out) if out is not None else None
        if not typ or out is None:
            return
        if nom and not nom[0] * (1 - RAIL_TOLERANCE) <= typ <= nom[2] * (1 + RAIL_TOLERANCE):
            self.add("circuit.output_voltage", "error",
                     f"{p.ref} ({p.value}) puts out {typ:g} V ({r.label}); {out.full_name} is declared {nom[1]:g} V",
                     [p.ref, out.full_name])
        elif not nom and self.top(out) is not None and typ > self.top(out) * (1 + RAIL_TOLERANCE):
            self.add("circuit.output_voltage", "error",
                     f"{p.ref} ({p.value}) puts out {typ:g} V ({r.label}); {out.full_name} is declared at most "
                     f"{self.top(out):g} V", [p.ref, out.full_name])

    # -- enables and resets ---------------------------------------------------------------------
    def on_level(self, p, x):
        """'high' or 'low': the level at which an enable pin turns its part on; None when nothing says."""
        r = self.ref(p)
        name, text = str(x.name or ""), r.text(x.number) if r else ""
        s = plain(name) or plain(text)
        head = re.split(r"[/_ ]", re.sub(r"\d$", "", s))[0]
        bar = "~" in name or "~" in text or name.startswith(("/", "n")) or bool(re.search(r"(_N|#|/)$", name))
        # an ON/OFF pin's levels have keys of their own: most such pins turn the part off when high
        said = next((r.params[k].get("cond", "") for k in ("en_high_V", "en_rising_V", "on_off_high_V", "en_off_threshold_V")
                     if r.params.get(k)), "") if r else ""
        if re.search(r"active[- ]low", text, re.I) or re.search(r"\b(off|disabled|shut ?down)\b", said, re.I) \
                and not re.search(r"\bon\b(?!/)|enabled", re.sub(r"ON/OFF", "", said)):
            return "low"
        if re.search(r"active[- ]high|high = on", text, re.I) or re.search(r"\b(on|enabled?|start)\b", re.sub(r"ON/OFF", "", said), re.I):
            return "high"
        if head in ("EN", "ENABLE", "ENA", "RUN"):
            return "low" if bar else "high"
        if head in ("SHDN", "SHUTDOWN", "SD", "STBY"):
            return "high" if bar or (r and r.kind == "library") else None
        return None

    def check_enables(self):
        for p in self.d.all_parts():
            if p.dnp or p.defn.category not in ("ic", "module"):
                continue
            for x in p.pins:
                n = p.conn.get(x.number)
                if n is None:
                    r = self.lib(p)
                    if r and "en" in self.functions(p, x) and re.search(r"do not float|never open", r.text(x.number), re.I):
                        self.add("circuit.enable_off", "error", f"{p.ref} ({p.value}) pin {x.number} ({x.name}) is left "
                                 f"open; {r.label} says {r.text(x.number)!r}", [p.ref])
                    continue
                if x.type in ("output", "power_out", "power_in", "open_collector", "no_connect"):
                    continue
                if re.fullmatch(r"~\{?(RESET|RST|MR|MCLR|CLR|CLEAR)\}?|NRST|MCLR|N?RESET_?N|RST_?N|RESET#|RST#|RESETB", str(x.name or ""), re.I) \
                        and self.is_ground(n):
                    self.add("circuit.held_in_reset", "error",
                             f"{p.ref} ({p.value}) pin {x.number} ({x.name}) is tied to {n.full_name}: held in reset",
                             [p.ref])
                    continue
                if "en" in self.functions(p, x) and not self.functions(p, x) & {"out", "sw", "pg"}:
                    self._check_enable(p, x, n)

    def _check_enable(self, p, x, n):
        level = self.on_level(p, x)
        if level is None:
            return
        who = f"{p.ref} ({p.value}) pin {x.number} ({x.name})"
        volts, how = self._static(n)
        if volts is None:
            return
        r = self.lib(p)
        if level == "low":
            if volts > 1.0:
                self.add("circuit.enable_off", "error", f"{who} turns the part on when low and is held at {volts:.3g} V "
                         f"{how}: it never starts", [p.ref])
            return
        need = None
        if r:
            need = next((r.value(k, w) for k, w in (("en_high_V", ("min", "typ", "max")), ("en_rising_V", ("typ", "max")),
                                                    ("on_off_high_V", ("min", "typ", "max")), ("en_threshold_V", ("typ", "max")))
                         if r.value(k, w)), None)
        if volts <= 0.0 or (need and volts < need):
            self.add("circuit.enable_off", "error",
                     f"{who} is held at {volts:.3g} V {how}" + (f", below the {need:g} V it needs ({r.label})" if need and volts > 0
                                                                else "") + ": the part never starts", [p.ref])

    def _static(self, n):
        """(V, how) of a net only resistors and rails set, at the rails' nominal (else highest) voltage; (None, '')
        when anything else drives it."""
        level = lambda m: 0.0 if m.kind == "ground" else ((self.nominal(m) or (None,) * 3)[1] or self.top(m))
        if self.is_rail(n):
            return level(n), f"by {n.full_name}"
        cl = self._cluster(n)
        if cl is None:
            return None, ""
        nodes, res, rails = cl
        v = _solve(nodes, res, {m: level(m) for m in rails})
        return (v.get(n), "by its resistors") if v and None not in v.values() else (None, "")

    def _cluster(self, n, chain=False):
        """(inner nets, [(net, net, ohm)], rails) of the resistor network around a net whose inner nets carry only
        resistors, capacitors and IC inputs; None when something else is on it. `chain`: a net of a rail's kind that
        only joins resistors (the middle of a high-voltage divider string) is an inner net too."""
        end = lambda m: self.is_rail(m) and not (chain and not self.is_ref(m) and not m.external and all(
            q.defn.category == "resistor" or q.defn.category.startswith("capacitor") for q, _ in self.on_net(m)))
        nodes, res, rails, todo, seen = [n], [], set(), [n], set()
        while todo:
            m = todo.pop()
            for q, x in self.on_net(m):
                cat = q.defn.category
                if cat == "resistor" and self.two(q):
                    if q.ref in seen:
                        continue
                    seen.add(q.ref)
                    ohm = parse_value(q.value)
                    if not ohm:
                        return None
                    o = next((y for y in q.conn.values() if y is not m), m)
                    res.append((m, o, ohm))
                    if end(o):
                        rails.add(o)
                    elif o not in nodes:
                        nodes.append(o)
                        todo.append(o)
                elif cat.startswith("capacitor") or cat == "testpoint":
                    continue
                elif cat in ("ic", "module") and (x.type == "input" or self.functions(q, x) & {"en", "fb"}):
                    continue
                elif cat == "mosfet" and "gate" in self.functions(q, x):
                    continue
                else:
                    return None
        return (nodes, res, rails) if res else None

    # -- feedback -------------------------------------------------------------------------------
    FB_NAMES = {"FB", "VFB", "ADJ", "FEEDBACK", "ADJUST", "FBX", "VADJ"}

    def check_feedback(self):
        """The voltage a feedback divider sets against the rail's declared one."""
        byref = {p.ref: p for p in self.d.all_parts()}
        done = set()
        for cv in self.d.converters:
            r = self.lib(byref[cv.ref]) if cv.ref in byref else None
            v = cv.v_ref
            given = self._fb_level(r) if r else {}
            if v and given.get("typ"):
                lo, hi = given.get("min", given["typ"] * 0.98), given.get("max", given["typ"] * 1.02)
                if not lo * 0.995 <= v <= hi * 1.005:
                    self.add("circuit.reference", "error",
                             f"{cv.ref}: converter declares v_ref {v:g} V, the part's is {given['typ']:g} V ({r.label})", [cv.ref])
            v = v or given.get("typ")
            if not cv.fb or not v:
                continue
            try:
                fb, out = self.d.net_by_name(cv.fb), self.d.net_by_name(cv.vout)
            except DesignError:
                continue
            done.add(cv.ref)
            self._divider(cv.ref, fb, out, v, given, cv.v_out, floating=False)
        for p in self.d.all_parts():
            r = self.lib(p)
            if p.ref in done or p.dnp or r is None or r.cls not in ("regulator", "controller") or r.polarity == "N":
                continue
            given = self._fb_level(r)
            v = given.get("typ") or (None if not given else (given.get("min", 0) + given.get("max", 0)) / 2)
            pins = [(x, n) for x, n in self.pins(p, "fb") if plain(x.name) in self.FB_NAMES and n is not None
                    and not (re.search("fixed", r.text(x.number), re.I) and self.is_rail(n))]
            if not v or len(pins) != 1:
                continue
            fb = pins[0][1]
            floating = r.cls == "regulator" and not any("gnd" in pin_function(f)[0] for f in r.pins.values())
            direct = [n for _, n in self.pins(p, "out") if n is fb]
            cl = self._cluster(fb)
            rails = [fb] if self.is_rail(fb) and not self.is_ground(fb) else \
                [m for m in (cl[2] if cl else ()) if not self.is_ground(m)]
            outs = [n for _, n in self.pins(p, "out") if n is not None and n in rails] or rails
            if direct and self.is_rail(fb):
                outs = [fb]
            if cl is not None and not rails and not self._loop_elsewhere(fb, p):
                self.add("circuit.feedback_open", "error",
                         f"{p.ref} ({p.value}): its feedback pin's net {fb.full_name} has no path to an output rail: the "
                         f"output is not regulated", [p.ref, fb.full_name])
            elif self.is_ground(fb):
                self.add("circuit.feedback_open", "error",
                         f"{p.ref} ({p.value}): its feedback pin is on {fb.full_name}: the output runs to its limit", [p.ref])
            elif len(outs) == 1:
                self._divider(p.ref, fb, outs[0], v, given, self.nominal(outs[0]), floating)

    @staticmethod
    def _fb_level(r):
        """The voltage a part holds its feedback pin at: its reference; a fixed-output version (divider inside) has none
        in its record, and holds the pin at its output."""
        return r.params.get("reference_V") or r.params.get("output_V") or {}

    def _loop_elsewhere(self, fb, p):
        """A feedback net with a pin that is not a plain divider's (a DAC, a second controller, a current sense)."""
        return any(q is not p and q.defn.category in ("ic", "module", "opto", "connector") for q, _ in self.on_net(fb))

    def _divider(self, ref, fb, out, vref, given, want, floating):
        """Compare the output the resistors around `fb` set with `want` (lo, typ, hi) or the rail's top."""
        if fb is out:
            k, ends = 1.0, []
            fixed = version_volts(next((p.defn.mpn for p in self.d.all_parts() if p.ref == ref), ""))
            if fixed:                    # a fixed-voltage version senses its output directly
                if want and not want[0] * (1 - RAIL_TOLERANCE) <= fixed <= want[2] * (1 + RAIL_TOLERANCE):
                    self.add("circuit.output_voltage", "error", f"{ref}: its part number names a {fixed:g} V version; "
                             f"{out.full_name} is declared {want[1]:g} V", [ref, out.full_name])
                return
        else:
            cl = self._cluster(fb)
            if cl is None or out not in cl[2] or any(m is not out and not self.is_ground(m) for m in cl[2]):
                self.add("circuit.feedback_unverified", "info",
                         f"{ref}: more than resistors between {out.full_name} and ground set {fb.full_name}, so the output "
                         f"voltage they set is not checked", [ref, fb.full_name])
                return
            nodes, ends, rails = cl
            v = _solve(nodes, ends, {m: 1.0 if m is out else 0.0 for m in rails})
            k = v.get(fb) if v else None
        if not k or k <= 1e-9 or (floating and k >= 1):
            self.add("circuit.feedback_open", "error",
                     f"{ref}: no resistor joins {fb.full_name} to {out.full_name}: the output is not regulated", [ref])
            return
        vset = vref / (1 - k) if floating else vref / k
        tol = 2 * (1 - k if not floating else k) * self._r_tol(ends) + (
            max(abs(given[w] / given["typ"] - 1) for w in ("min", "max") if w in given)
            if given.get("typ") and ("min" in given or "max" in given) else 0.02)
        rs = " / ".join(f"{o:g}" for _, _, o in ends) or "no divider"
        text = f"{ref}: its feedback resistors ({rs} ohm) and its {vref:g} V reference set {out.full_name} to {vset:.4g} V"
        if want:
            if want[0] == want[2]:
                tol = max(tol, RAIL_TOLERANCE)
            if not want[0] * (1 - tol) <= vset <= want[2] * (1 + tol):
                self.add("circuit.feedback_divider", "error",
                         f"{text}; declared {want[1]:g} V" + (f" ({want[0]:g} to {want[2]:g})" if want[0] != want[2] else ""),
                         [ref, out.full_name])
        elif self.top(out) is not None and vset > self.top(out) * 1.001:
            self.add("circuit.feedback_divider", "error",
                     f"{text}, above the {self.top(out):g} V the net is declared to reach", [ref, out.full_name])

    def check_dividers(self):
        """A net that only resistors between rails set, against the range it is declared to stay in."""
        told = {o for f in self.c.findings if f.check.startswith("circuit.feedback") for o in f.objects}
        for n in self.d.all_nets():
            if self.is_rail(n) or n.v is None or n.full_name in told or n.tracks:
                continue
            if any(self.functions(p, x) & {"fb"} for p, x in self.on_net(n) if p.defn.category in ("ic", "module")):
                continue
            cl = self._cluster(n, chain=True)
            if cl is None or len(cl[2]) < 2:
                continue
            nodes, res, rails = cl
            top = {m: 0.0 if m.kind == "ground" else self.top(m) for m in sorted(rails, key=lambda m: m.full_name)}
            v = None if None in top.values() else _solve(nodes, res, top)
            if not v or v.get(n) is None:
                continue
            dom = self.d.domains.get(n.domain)
            ref = self.d.nets.get(dom.ref) if dom else None
            if ref is None:
                continue
            base = 0.0 if ref.kind == "ground" else top.get(ref)
            if base is None:
                continue
            shift = n.frac * base if n.frac is not None else base        # ir.Net.frac: V = frac x V(ref) + v
            at, (lo, hi) = v[n] - shift, n.v
            slack = max(2 * self._r_tol(res), 0.02) * max(abs(at), abs(lo), abs(hi))
            if at > hi + slack or at < lo - slack:
                over = self._over_rating(n, v[n], top)
                self.add("circuit.divider_range", "error" if over else "warning",
                         f"{n.full_name}: its resistors ({' / '.join(f'{o:g}' for _, _, o in res)} ohm) set {at:.3g} V "
                         f"against {ref.full_name} with {', '.join(f'{m.full_name} at {t:g} V' for m, t in top.items())}; it is "
                         f"declared {lo:.3g} to {hi:.3g} V" + (f"; that is {over}" if over else ""), [n.full_name])

    def _over_rating(self, n, volts, at):
        """'14 V on Q1 G-S, rated 12 V' when a net at `volts` and others at `at` break a card's limit."""
        for p, x in self.on_net(n):
            for lim in p.defn.ratings.limits:
                sides = [{str(k) for k in g} for g in (lim.a, lim.b)]
                for one, two in (sides, sides[::-1]):
                    if not {x.number, x.name} & one:
                        continue
                    for y in p.pins:
                        m = p.conn.get(y.number)
                        if {y.number, y.name} & two and m in at and abs(volts - at[m]) > lim.v_max * 1.001:
                            return f"{abs(volts - at[m]):.3g} V on {p.ref} {x.name}-{y.name}, rated {lim.v_max:g} V"
        return ""

    def check_amplifiers(self):
        """An operational amplifier whose only feedback goes to its non-inverting input."""
        for p in self.d.all_parts():
            r = self.ref(p)
            lib = (p.defn.symbol or (r.name if r and r.kind == "kicad" else "")).split(":")[0]
            if p.dnp or lib != "Amplifier_Operational":
                continue
            amps = {}
            for x in p.pins:
                m = re.fullmatch(r"(OUT|IN|V)?(?:PUT)?_?([A-D1-4])?(IN)?_?([+-])?", plain(x.name))
                if not m or p.conn.get(x.number) is None:
                    continue
                out, unit, sign = m.group(1) == "OUT", m.group(2) or "", m.group(4)
                if out and not sign:
                    amps.setdefault(unit, {})["out"] = p.conn[x.number]
                elif sign and (m.group(1) == "IN" or m.group(3)):
                    amps.setdefault(unit, {})[sign] = p.conn[x.number]
            for t in amps.values():
                if len(t) != 3 or t["+"] is t["-"]:
                    continue
                pos = t["+"] in self.reach(t["out"], ("resistor",)) and not self.is_rail(t["+"])
                neg = t["-"] in self.reach(t["out"], ("resistor", "capacitor", "capacitor_pol", "mosfet", "bjt", "diode", "other"))
                if pos and not neg:
                    self.add("circuit.positive_feedback", "warning",
                             f"{p.ref} ({p.value}): its output {t['out'].full_name} is fed back to its + input only "
                             f"({t['+'].full_name}): the output latches at a rail; swap the inputs unless this is a "
                             f"comparator with hysteresis", [p.ref])

    def check_boost_inductor(self):
        """A boost inductor carries at least Iout x Vout / Vin, lossless; the usual slip is to rate it for Iout."""
        for p in self.d.all_parts():
            ends = self.two(p) if p.defn.category == "inductor" and not p.dnp else None
            most = min((x for x in (p.defn.ratings.i_max, getattr(p.defn.ratings, "i_sat", None)) if x), default=None)
            if not ends or not most:
                continue
            for a, sw in (ends, ends[::-1]):
                if not self.is_rail(a) or self.is_ground(a) or self.is_rail(sw) and sw.kind != "high_current":
                    continue
                outs = [t[1] for q, _ in self.on_net(sw) if q.defn.category == "diode" for t in [self.ak(q)]
                        if t and t[0] is sw and self.is_rail(t[1])]
                if len(outs) != 1 or not self._switch_pins(sw) and not any(
                        self.functions(q, x) & {"drain", "collector"} for q, x in self.on_net(sw)):
                    continue
                out, vi = outs[0], self.nominal(a) or ((self.top(a),) * 3 if self.top(a) else None)
                vo = self.nominal(out) or ((self.top(out),) * 3 if self.top(out) else None)
                cv = next((c for c in self.d.converters if c.vout in (out.name, out.full_name)), None)
                io = cv.i_out[2] if cv else out.i_max
                if vi and vo and vo[2] * (1 + RAIL_TOLERANCE) < vi[0] - 1.0 and not cv:       # 1 V: a silicon diode, warm or cold
                    self.add("circuit.step_down_boost", "error",
                             f"{p.ref} and a diode join {a.full_name} ({vi[1]:g} V) straight to {out.full_name} ({vo[1]:g} V): "
                             f"a boost stage cannot give less than its input", [p.ref, out.full_name])
                if not vi or not vo or not io or vo[1] <= vi[1] * 1.05:
                    continue
                i = io * vo[1] / (cv.v_in[0] if cv else vi[1])
                if i > most * 1.001 and not cv:                # a declared converter: check_converters
                    self.add("circuit.inductor_current", "warning",
                             f"{p.ref} ({p.value}): a boost from {vi[1]:g} to {vo[1]:g} V at {io:g} A out draws at least "
                             f"{i:.3g} A through it on average; it is rated {most:g} A", [p.ref])

    def _converter_inductors(self, cv, p, vin, vout):
        """The inductors in a converter's power path: switch node to output (buck), input to switch node (boost), switch
        node to switch node (four switches)."""
        def node(n):
            pins = self._switch_pins(n)
            return any(q is p for q, _ in pins) if pins else n.kind == "switching" or not self.is_rail(n) and any(
                self.functions(q, x) & {"drain", "source"} for q, x in self.on_net(n) if q.defn.category == "mosfet")
        low = ("resistor", "fuse", "ptc", "switch")
        out = []
        for q in self.d.all_parts():
            ends = self.two(q) if q.defn.category == "inductor" and not q.dnp else None
            for a, b in (ends, ends[::-1]) if ends else ():
                if node(a) and (node(b) and b is not a if cv.topology == "buck_boost" else
                                (vout if cv.topology == "buck" else vin) in self.reach(b, low)):
                    out.append(q)
                    break
        return out

    def check_converters(self):
        """A declared converter's own numbers against its parts: output current, switching frequency, and the inductor
        current they give by the converter equations. What no card or record states is listed, not assumed."""
        byref = {p.ref: p for p in self.d.all_parts()}
        for cv in self.d.converters:
            p = byref.get(cv.ref)
            if p is None:
                continue
            r, who, unknown = self.lib(p), f"{cv.ref} ({p.value})", []
            io = cv.i_out[2]
            if cv.topology in ("buck", "linear"):                # another topology's limit is on its switch, not its output
                most = next((v for k in ("iout_max_A", "output_current_A") if r and (v := r.value(k, ("max", "typ", "min")))), None)
                if most is None:
                    unknown.append(f"the output current {who} may give")
                elif io > most * 1.001:
                    self.add("circuit.converter_current", "error",
                             f"{who}: declared to give up to {io:g} A at {cv.vout}; the part gives {most:g} A ({r.label})", [cv.ref])
            if cv.topology == "linear":
                if unknown:
                    self._converter_unknown(cv, unknown)
                continue
            self._converter_clock(cv, r, who, unknown)
            try:
                vin, vout = self.d.net_by_name(cv.vin), self.d.net_by_name(cv.vout)
            except DesignError:
                continue
            coils = self._converter_inductors(cv, p, vin, vout) if cv.topology in ("buck", "boost", "buck_boost") else []
            if len(coils) == 1:
                self._converter_inductor(cv, coils[0], r, who, unknown)
            else:
                unknown.append(f"its inductor's current ({len(coils) or 'no'} inductors found in the path of a {cv.topology})")
            if unknown:
                self._converter_unknown(cv, unknown)

    def _converter_unknown(self, cv, unknown):
        self.add("circuit.converter_unverified", "info", f"{cv.ref}: not checked, because no card or record states it: "
                 + "; ".join(unknown), [cv.ref])

    def _converter_clock(self, cv, r, who, unknown):
        if not cv.f_sw_Hz:
            unknown.append("the switching frequency (f_sw_Hz=)")
            return
        spans, ranged = [], False
        for k, v in (r.params.items() if r else ()):
            m = re.fullmatch(r"(clock|sync)(_\w+?)?_([kM])Hz", k)
            if not m or re.search(r"foldback|short|model|tool", k) or v.get("min") is None or v.get("max") is None:
                continue
            ranged |= bool(re.search("range", k))
            spans.append([v[w] * {"k": 1e3, "M": 1e6}[m.group(3)] for w in ("min", "max")])
        set_by_pin = bool(r) and any("rt" in pin_function(t)[0] for t in r.pins.values())
        if not spans or set_by_pin and not ranged:
            unknown.append(f"the frequencies {who} can run at")
            return
        lo, hi = min(s[0] for s in spans), max(s[1] for s in spans)
        if not lo * 0.999 <= cv.f_sw_Hz <= hi * 1.001:
            self.add("circuit.converter_frequency", "error",
                     f"{who}: declared to switch at {_hz(cv.f_sw_Hz)}; the part runs from {_hz(lo)} to {_hz(hi)} ({r.label})", [cv.ref])

    def _converter_inductor(self, cv, coil, r, who, unknown):
        name, rec = f"{coil.ref} ({coil.value})", self.lib(coil)
        henry = parse_value(re.sub(r"H$", "", str(coil.value or "")))
        rms_max = coil.defn.ratings.i_max or (rec.value("irms_A") if rec else None)
        sat = parse_value(re.sub(r"\s*A$", "", str(coil.defn.fields.get("Isat", "")))) or (rec.value("isat_A") if rec else None)
        if not rms_max:
            unknown.append(f"the current {name} carries (i_max=)")
        if not sat:
            unknown.append(f"the saturation current of {name} (i_sat=)")
        if not henry:
            unknown.append(f"the inductance of {name}")
        i, ripple, rms, peak, at = max((inductor_current(cv, vi, vo, load, henry) for vi, vo, load in _corners(cv)),
                                       key=lambda t: t[3], default=(0, 0, 0, 0, ""))
        if not i:
            return
        text = f"{name} in {who}: {at}"
        if ripple is not None:
            swing = f"{ripple:.3g} A ripple" if ripple <= 2 * i else "discontinuous"
            text += f", {_hz(cv.f_sw_Hz)}: {i:.3g} A average, {swing}, so {rms:.3g} A rms, {peak:.3g} A peak"
        else:
            text += f": {i:.3g} A average"
        bad = [f"{rms_max:g} A rated"] if rms_max and rms > rms_max * 1.001 else []
        bad += [f"{sat:g} A saturation"] if sat and peak > sat * 1.001 else []
        if bad:
            # a peak just into saturation loses some inductance; a mean above it, or heat above the rating, does not pass
            hard = rms_max and rms > rms_max * 1.001 or sat and i > sat
            self.add("circuit.inductor_current", "error" if hard else "warning", f"{text}; above its {' and '.join(bad)}",
                     [coil.ref, cv.ref])
        limit = (r.params.get("current_limit_A") or {}) if r else {}
        kind, trip = str(limit.get("type", "")), limit.get("max", limit.get("typ"))
        need = None if not trip or re.search(r"valley|input", kind) or re.search(
            r"RILIM|set by|externally", f"{kind} {limit.get('cond', '')} {limit.get('note', '')}") else \
            (peak, "peak") if "peak" in kind else (i, "average") if "average" in kind else None
        if need is None and cv.topology != "buck":                # a buck's output current is checked by itself
            unknown.append(f"the inductor current at which {who} limits")
        elif need and need[0] > trip * 1.001:
            self.add("circuit.converter_current", "error",
                     f"{who}: {at} needs {need[0]:.3g} A {need[1]} in {coil.ref}; the part limits it at {trip:g} A "
                     f"({r.label})", [cv.ref, coil.ref])

    def _r_tol(self, rows):
        out = 0.0
        ohms = {(id(a), id(b)) for a, b, _ in rows}
        for p in self.d.all_parts():
            nets = self.two(p) if p.defn.category == "resistor" else None
            if nets and ((id(nets[0]), id(nets[1])) in ohms or (id(nets[1]), id(nets[0])) in ohms):
                m = re.match(r"([\d.]+)\s*%", str(p.defn.fields.get("Tolerance", "")))
                out = max(out, float(m.group(1)) / 100 if m else 0.05)
        return out

    # -- capacitors, switch nodes ---------------------------------------------------------------
    def capacitance(self, n, p=None):
        """(how many, total F) of the capacitors from a net to a ground, or to a net on part p's own ground pins (the
        floating side of an isolated amplifier)."""
        own = [m for _, m in self.pins(p, "gnd") if m is not None] if p is not None else []
        found = [q for q, _ in self.on_net(n) if q.defn.category.startswith("capacitor") and self.two(q)
                 and any(self.is_ref(m) or m in own for m in q.conn.values() if m is not n)]
        return len(found), sum(parse_value(re.sub(r"F$", "", str(q.value))) or 0.0 for q in found)

    def check_capacitors(self):
        for p in self.d.all_parts():
            if p.dnp or p.defn.category != "ic":
                continue
            r = self.ref(p)
            cls = r.cls if r else ("controller" if self._is_switcher(p) else "")
            who = f"{p.ref} ({p.value})"
            fed = set()
            if cls in ("regulator", "controller", "charger"):
                for x, n in self.supply_pins(p)[:1]:
                    fed.add(n)
                    if n is not None and not self.is_ground(n) and not self.capacitance(n, p)[0]:
                        self.add("circuit.missing_capacitor", "error" if cls == "controller" else "warning",
                                 f"{who}: no capacitor from its input {n.full_name} to ground"
                                 + ("; a switching converter draws its input current in pulses from it" if cls == "controller"
                                    else ""), [p.ref, n.full_name])
            if cls == "regulator":
                self._output_capacitor(p, r, who)
            bare = sorted({n.full_name for x in p.pins for n in [p.conn.get(x.number)]
                           if n is not None and x.type == "power_in" and n not in fed and not self.is_ref(n)
                           and "gnd" not in self.functions(p, x)
                           and not self.capacitance(n, p)[0]})
            if bare:
                self.add("circuit.no_bypass", "warning", f"{who}: no capacitor to ground on its supply {', '.join(bare)}",
                         [p.ref, *bare])
            if self.lib(p) is None:
                for x in p.pins:
                    n = p.conn.get(x.number)
                    if n is not None and x.type == "power_out" and pin_function(x.name)[0] & {"vcc"} and not self.capacitance(n, p)[0]:
                        self.add("circuit.no_bypass", "warning", f"{who}: no capacitor on its internal supply {x.name} "
                                 f"({n.full_name})", [p.ref])

    def _output_capacitor(self, p, r, who):
        for x, n in self.pins(p, "out")[:1]:
            if n is None or self.is_ground(n):
                continue
            count, total = self.capacitance(n, p)
            need = r.value("cout_min_uF", ("min", "typ")) if r.kind == "library" else None
            if not count:
                self.add("circuit.missing_capacitor", "error" if need else "warning",
                         f"{who}: no capacitor from its output {n.full_name} to ground"
                         + (f"; it needs {need:g} uF ({r.label}: {r.params['cout_min_uF'].get('cond', '')})" if need else ""),
                         [p.ref, n.full_name])
            elif need and total < need * 1e-6 * 0.999:
                self.add("circuit.missing_capacitor", "warning",
                         f"{who}: {total * 1e6:.3g} uF on its output {n.full_name}; it needs {need:g} uF ({r.label}: "
                         f"{r.params['cout_min_uF'].get('cond', '')})", [p.ref, n.full_name])

    def check_switch_nodes(self):
        """A switching converter's switch node has an inductor, its bootstrap pin a capacitor to it, and a
        non-synchronous one a diode."""
        for p in self.d.all_parts():
            if p.dnp or p.defn.category != "ic":
                continue
            r = self.ref(p)
            if r and re.search(r"module|charge pump|integrated inductor", r.summary, re.I):
                continue
            who = f"{p.ref} ({p.value})"
            sw = {n for x, n in self.pins(p, "sw") if n is not None}
            if not self._is_switcher(p):
                self._bootstrap(p, who, {n for n in sw if self._switch_pins(n)})
                continue
            for n in sorted(sw, key=lambda n: n.full_name):
                near = [q for m in self.reach(n, ("resistor", "fuse")) for q, _ in self.on_net(m)]
                if self.is_rail(n) and n.kind != "high_current" or not any(q.defn.category in ("inductor", "transformer") for q in near):
                    self.add("circuit.switch_node", "error", f"{who}: no inductor or transformer on its switch node "
                             f"{n.full_name}", [p.ref, n.full_name])
                elif r and re.search(r"non-?synchronous|asynchronous|(external|catch|freewheeling) (schottky|diode)", r.summary, re.I) \
                        and not any(q.defn.category in ("diode", "mosfet") for q in near):
                    self.add("circuit.switch_node", "error", f"{who}: a non-synchronous converter with no diode on its "
                             f"switch node {n.full_name} ({r.label})", [p.ref, n.full_name])
            self._bootstrap(p, who, sw)

    def _bootstrap(self, p, who, sw):
        for x, n in self.pins(p, "boot"):
            if n is None or not sw:
                continue
            caps = [q for m in self.reach(n, ("resistor",)) for q, _ in self.on_net(m)
                    if q.defn.category.startswith("capacitor") and self.two(q)]
            ends = {m for q in caps for m in q.conn.values()}
            if not ends & {m for s in sw for m in self.reach(s, ("resistor",))}:
                self.add("circuit.bootstrap", "error", f"{who}: no capacitor between its bootstrap pin {x.number} "
                             f"({x.name}, {n.full_name}) and its switch node: the high-side switch gets no gate drive", [p.ref])

    # -- open drains, buses ---------------------------------------------------------------------
    def check_pullups(self):
        loads = ("led", "relay", "opto", "inductor", "transformer", "diode")
        for n in self.d.all_nets():
            if self.is_rail(n):
                continue
            pins = self.on_net(n)
            if len(pins) < 2:
                continue
            drains, pushed, bus = [], False, None
            for p, x in pins:
                r = self.lib(p)
                if p.defn.category not in ("ic", "module", "opto"):
                    continue
                if x.type == "open_collector" or (r and re.search(r"open[- ](drain|collector)", r.text(x.number), re.I)):
                    drains.append(f"{p.ref}.{x.name or x.number}")
                elif p.defn.category == "ic" and x.type in ("output", "power_out"):
                    pushed = True
                toks = set(re.split(r"[/_ ]+", plain(x.name)))
                if p.defn.category in ("ic", "module") and toks & {"SDA", "SCL"}:
                    bus = bus or f"{p.ref}.{x.name}"
            if pushed or not (drains or bus):
                continue
            if any(p.defn.category in loads for p, _ in pins):
                continue
            up = [m for m in self.reach(n, ("resistor", "inductor", "switch", "other")) if m is not n and self.is_rail(m)
                  and not m.kind == "ground"]
            if up:
                continue
            others = sorted({p.ref for p, x in pins if p.defn.category in ("module", "connector")
                             or x.type in ("bidirectional", "tri_state") and f"{p.ref}.{x.name}" != bus})
            maybe = f" (unless {', '.join(others[:4])} pulls it up)" if others else ""
            self.add("circuit.no_pullup", "warning",
                     f"{n.full_name}: " + (f"I2C line ({bus})" if bus else f"open drain {', '.join(drains)}")
                     + f" with no pull-up resistor: nothing drives it high{maybe}", [n.full_name])

    PAIRS = [({"CANH"}, {"CANL"}), ({"SDA"}, {"SCL"}), ({"MOSI", "COPI"}, {"MISO", "CIPO"})]

    def check_buses(self):
        for n in self.d.all_nets():
            if self.is_rail(n):
                continue
            named = [(p, x, set(re.split(r"[/ ]+", plain(x.name)))) for p, x in self.on_net(n)
                     if p.defn.category in ("ic", "module", "connector")]
            for a, b in self.PAIRS:
                one = [(p, x) for p, x, t in named if t & a and not t & b]
                two = [(p, x) for p, x, t in named if t & b and not t & a]
                if one and two:
                    self.add("circuit.crossed_pair", "error",
                             f"{n.full_name} joins {one[0][0].ref}.{one[0][1].name} and {two[0][0].ref}.{two[0][1].name}: "
                             f"the two lines are crossed", [n.full_name])
                    continue
                if "MOSI" in a:
                    continue                    # a peripheral's data output may be called either way
                label = {n.name.upper(), re.sub("_", "", n.name.upper())}
                for mine, theirs, rows in ((a, b, one), (b, a, two)):
                    if rows and label & theirs and not label & mine:
                        self.add("circuit.crossed_pair", "error",
                                 f"{rows[0][0].ref} ({rows[0][0].value}) pin {rows[0][1].name} is on {n.full_name}: the two "
                                 f"lines are crossed, or the net is misnamed", [rows[0][0].ref, n.full_name])
            self._pull_up_strength(n)
        by = {}
        for p in self.d.all_parts():
            if p.dnp or p.defn.category != "ic" or not p.defn.mpn:
                continue
            sda = [p.conn.get(x.number) for x in p.pins if "SDA" in re.split(r"[/ ]+", plain(x.name))
                   or plain(x.name) in ("SDI", "SDIO") and p.conn.get(x.number) is not None
                   and "SDA" in p.conn[x.number].name.upper()]
            if len(sda) == 1 and sda[0] is not None:
                key = (p.defn.mpn, tuple(sorted((x.number, id(p.conn.get(x.number))) for x in p.pins
                                                if x.type not in ("output", "power_out", "open_collector", "no_connect"))))
                by.setdefault(key, []).append((p, sda[0]))
        for (mpn, _), rows in by.items():
            if len(rows) > 1:
                self.add("circuit.i2c_address", "error",
                         f"{', '.join(p.ref for p, _ in rows)} ({mpn}) share the bus {rows[0][1].full_name} with every input "
                         f"pin on the same nets, so they answer to one address", [p.ref for p, _ in rows])
        for p in self.d.all_parts():
            cc = [(x, p.conn.get(x.number)) for x in p.pins if re.fullmatch(r"CC[12]?", plain(x.name))]
            if p.defn.category != "connector" or not cc or "VBUS" not in {plain(x.name) for x in p.pins}:
                continue
            for x, n in cc:
                if n is None or not (any(q is not p and q.defn.category in ("ic", "module") for q, _ in self.on_net(n))
                                     or self._holders(n, p)):
                    self.add("circuit.usb_cc", "error" if n is None else "warning",
                             f"{p.ref} ({p.value}) pin {x.number} ({x.name}) has no resistor or controller: a USB-C "
                             f"partner sees nothing attached and gives or takes no power", [p.ref])
                else:
                    self._cc_resistor(p, x, n)
            if len(cc) == 2 and cc[0][1] is not None and cc[0][1] is cc[1][1]:
                self.add("circuit.usb_cc", "error", f"{p.ref} ({p.value}): CC1 and CC2 share one net: an e-marked cable "
                         f"is not recognised; give each its own resistor", [p.ref])

    USB_SERIES_OHM = 900.0         # least pull-up on a USB data line (USB 2.0 ECN); below it, a series resistor

    def usb_sides(self, p):
        """{pin number: '+' or '-'} of a part's USB 2.0 data pins, by the card's pin name, else the alternate functions
        of its KiCad symbol, else its record. Only for a part that names both lines ('DP' alone is also a display's
        decimal point); a pin that may be either says nothing."""
        k = id(p.defn)
        if k not in self._usb:
            out, more, r = {}, {}, self.ref(p)
            if p.defn.symbol and not p.defn.pinmap and self.c.sym is not None and self.c.sym.has(p.defn.symbol):
                more = self.c.sym.get(p.defn.symbol).alternates()
            for x in p.pins:
                for names in ([x.name], more.get(x.number, ()), [r.text(x.number)] if r else ()):
                    sides = {s for name in names for s in usb_side(name)}
                    if sides:
                        if len(sides) == 1:
                            out[x.number] = min(sides)
                        break
            self._usb[k] = out if set(out.values()) == {"+", "-"} else {}
        return self._usb[k]

    def _line(self, n):
        """The nets of one data line: through low series resistors, beads, and an ESD part's two pins of one name."""
        out, todo = [n], [n]
        while todo:
            m = todo.pop(0)
            for p, x in self.on_net(m):
                cat, two = p.defn.category, self.two(p)
                if cat in ("resistor", "inductor", "other", "switch") and two:
                    ohm = parse_value(p.value) if cat == "resistor" else 0.0
                    ends = two if ohm is not None and ohm < self.USB_SERIES_OHM else ()
                elif cat in ("tvs", "ic") and re.search(r"\d[+-]?$", x.name or "") and not self.usb_sides(p):
                    ends = [p.conn.get(y.number) for y in p.pins if y.name == x.name]       # I/O1 in, I/O1 out
                    ends = ends if len(ends) == 2 else ()
                else:
                    continue
                for o in ends:
                    if o is not None and o not in out and not self.is_rail(o):
                        out.append(o)
                        todo.append(o)
        return out

    def check_usb_pairs(self):
        """A USB D+ pin joined to another part's D- pin, or on a net named as the other line."""
        done = set()
        for n in self.d.all_nets():
            if n in done or self.is_rail(n):
                continue
            if not any(x.number in self.usb_sides(p) for p, x in self.on_net(n)):
                continue
            line = self._line(n)
            done.update(line)
            said = {}                                              # part or net: {side: how it says so}
            for m in line:
                for p, x in self.on_net(m):
                    side = self.usb_sides(p).get(x.number)
                    if side:
                        said.setdefault(p.ref, {})[side] = f"{p.ref} pin {x.number} ({x.name}) is D{side}"
                for side in usb_side(m.name):
                    said.setdefault(m.full_name, {})[side] = f"the net {m.full_name} is named D{side}"
            one = {s: [v[s] for v in said.values() if set(v) == {s}] for s in "+-"}      # both on one part: a charger's short
            if one["+"] and one["-"]:
                self.add("circuit.crossed_pair", "error",
                         f"{' = '.join(m.full_name for m in line)} joins both USB data lines: {'; '.join(one['+'] + one['-'])}: "
                         f"D+ and D- are exchanged somewhere", [*said, *[m.full_name for m in line if m.full_name not in said]])

    I2C_SINK_A = (3e-3, 20e-3)     # I2C-bus specification (UM10204): what a device must sink at 0.4 V, up to 400 kHz and
    #                                in Fast-mode Plus

    def _pull_up_strength(self, n):
        """An I2C line's pull-ups against the current a device has to sink."""
        if not any(set(re.split(r"[/_ ]+", plain(x.name))) & {"SDA", "SCL"} for p, x in self.on_net(n)
                   if p.defn.category in ("ic", "module")):
            return
        amps, refs = 0.0, []
        for q, _ in self.on_net(n):
            o = next((m for m in q.conn.values() if m is not n), None) if q.defn.category == "resistor" and self.two(q) else None
            ohm = parse_value(q.value) if o is not None and self.is_rail(o) and not self.is_ground(o) else None
            v = (self.nominal(o) or (None,) * 3)[1] or self.top(o) if ohm else None
            if v:
                amps += (v - 0.4) / ohm
                refs.append(q.ref)
        slow, fast = self.I2C_SINK_A
        if amps > slow:
            self.add("circuit.pullup_strength", "error" if amps > fast else "warning",
                     f"{n.full_name}: its pull-ups ({', '.join(refs)}) give {amps * 1e3:.3g} mA at a low level of 0.4 V; an I2C "
                     f"device sinks {slow * 1e3:g} mA ({fast * 1e3:g} mA in Fast-mode Plus)", [n.full_name, *refs])

    RD, RP = 5.1e3, (56e3, 22e3, 10e3)          # USB Type-C: a sink's Rd to ground, a source's Rp to 5 V

    def _cc_resistor(self, p, x, n):
        for q, _ in self.on_net(n):
            o = next((m for m in q.conn.values() if m is not n), None) if q.defn.category == "resistor" and self.two(q) else None
            ohm = parse_value(q.value) if o is not None and self.is_rail(o) else None
            if not ohm:
                continue
            want = (self.RD,) if self.is_ground(o) else self.RP
            if not any(abs(ohm / w - 1) <= 0.2 for w in want):           # the specification's widest tolerance
                self.add("circuit.usb_cc", "error" if abs(ohm / self.RD - 1) <= 0.2 else "warning",
                         f"{p.ref} ({p.value}) pin {x.name}: {q.ref} ({ohm:g} ohm) to {o.full_name}; USB-C has a sink's 5.1 k "
                         f"to ground, or a source's 56 k, 22 k or 10 k to 5 V", [p.ref, q.ref])

    def check_charge_current(self):
        for p in self.d.all_parts():
            r = self.lib(p)
            if r is None or r.cls != "charger" or p.dnp:
                continue
            gain, most = r.value("prog_gain_V"), r.value("icharge_max_A", ("max", "typ"))
            for x, n in self.pins(p, "prog")[:1]:
                cl = self._cluster(n) if n is not None else None
                if not gain or not most or cl is None or len(cl[1]) != 1 or not all(self.is_ground(m) for m in cl[2]):
                    continue
                i = gain / cl[1][0][2]
                if i > most * 1.05:
                    self.add("circuit.charge_current", "error",
                             f"{p.ref} ({p.value}): {cl[1][0][2]:g} ohm at {x.name} sets {i:.3g} A, above the part's "
                             f"{most:g} A ({r.label})", [p.ref])


def usb_side(name):
    """{'+'}, {'-'} or an empty set: the USB 2.0 data line a name states. 'D+', 'USB_DM (PA11)', 'PU.0/DP', 'UD-',
    'USB_OTG_FS_DP'; not the SuperSpeed or ULPI signals."""
    out = set()
    for tok in re.split(r"[/ ,]+", re.sub(r"\([^)]*\)", "", str(name or "")).upper()):
        m = (re.fullmatch(r"(USB[\w.-]*?|U|HS|FS)?\d?D\d?_?([+PMN-])\d?(?:_(?:DN|UP|CONN|MCU|R|ESD|F)\d*)?", tok)
             or re.fullmatch(r"(USB(?:_?(?:HOST|OTG|HS|FS))?\d?)_([+PMN-])", tok))
        if m and not re.search(r"SS|TX|RX|ULPI", m.group(1) or ""):
            out.add("+" if m.group(2) in "+P" else "-")
    return out


def rail_name_volts(name):
    """The voltage a rail's name states: '+3V3' 3.3, '5V0' 5, '+12V' 12, 'VCC_1V8' 1.8, '-5V' -5; None without one."""
    m = re.search(r"(?:^|[_/+-])(\d{1,2})V(\d{1,2})?(?![\dA-Za-z])", name)
    if not m:
        m2 = re.search(r"(?:^|[_+-])(\d{1,2}\.\d{1,2})V", name)
        if not m2:
            return None
        v, at = float(m2.group(1)), m2.start(1)
    else:
        v, at = float(f"{m.group(1)}.{m.group(2) or 0}"), m.start(1)
    return -v if at and name[at - 1] == "-" and at == 1 else v


def _hz(f):
    return f"{f / 1e6:g} MHz" if f >= 1e6 else f"{f / 1e3:g} kHz"


def _corners(cv):
    """[(input V, output V, load A)] a converter is sure to see: full load at its lowest output and typical load at its
    typical output (a supply of several voltages may not give full current at the highest), over its input range."""
    for vo, io in ((cv.v_out[0], cv.i_out[2]), (cv.v_out[1], cv.i_out[1])):
        mid = min(max(vo / 2, cv.v_in[0]), cv.v_in[2])             # a boost's ripple is largest at half its output
        for vi in sorted({*cv.v_in, mid}):
            if vo > 0 and io > 0 and vi > 0:
                yield vi, vo, io


def inductor_current(cv, vi, vo, io, henry):
    """(average, ripple, rms, peak, operating point) of a converter's inductor, A; the least the equations allow.

    Buck: average Io, ripple Vo (1 - Vo/Vi) / (L f). Boost: average Io Vo / (Vi eta), ripple Vi (1 - Vi/Vo) / (L f), with
    the best stated efficiency (1 when none is). Four switches: the one that applies. Ripple beyond twice the average
    is discontinuous: a triangle of peak sqrt(2 average ripple) whose mean square is 2 average peak / 3. Ripple is
    None, and rms and peak the average, without an inductance or frequency."""
    at = f"{vi:g} V in, {vo:g} V out at {io:g} A"
    up = vi < vo
    if up and cv.topology == "buck" or not up and cv.topology == "boost":
        return io, None, io, io, at
    avg = io * vo / (vi * (cv.eta[-1] if cv.eta else 1.0)) if up else io
    if not henry or not cv.f_sw_Hz:
        return avg, None, avg, avg, at
    ripple = (vi * (1 - vi / vo) if up else vo * (1 - vo / vi)) / (henry * cv.f_sw_Hz)
    if ripple > 2 * avg:
        peak = (2 * avg * ripple) ** 0.5
        return avg, ripple, (2 * avg * peak / 3) ** 0.5, peak, at
    return avg, ripple, (avg ** 2 + ripple ** 2 / 12) ** 0.5, avg + ripple / 2, at


def version_volts(mpn):
    """The fixed output voltage an ordering code names after a dash: LM2596S-5.0/NOPB 5.0, AMS1117-3.3 3.3; None
    without a decimal point (a dash and digits may mean anything)."""
    m = re.search(r"-(\d{1,2}\.\d{1,2})(?!\d)", mpn or "")
    return float(m.group(1)) if m else None


def _rng(lo, hi):
    return f"{lo:g} to {hi:g}" if lo is not None and hi is not None else f"{'at least' if hi is None else 'at most'} {lo if hi is None else hi:g}"


def _solve(nodes, res, fixed):
    """{net: V} of a resistor network [(net, net, ohm)] with some nets at fixed voltages (nodal analysis); None when
    a node floats."""
    idx = {n: i for i, n in enumerate(m for m in nodes if m not in fixed)}
    size = len(idx)
    a = [[0.0] * (size + 1) for _ in range(size)]
    for x, y, ohm in res:
        for p, q in ((x, y), (y, x)):
            if p in idx:
                a[idx[p]][idx[p]] += 1 / ohm
                if q in idx:
                    a[idx[p]][idx[q]] -= 1 / ohm
                else:
                    if fixed.get(q) is None:
                        return None
                    a[idx[p]][size] += fixed[q] / ohm
    top = max((abs(a[i][i]) for i in range(size)), default=0.0)
    for c in range(size):
        piv = max(range(c, size), key=lambda r: abs(a[r][c]))
        if abs(a[piv][c]) <= top * 1e-12:
            return None
        a[c], a[piv] = a[piv], a[c]
        for r in range(size):
            if r != c and a[r][c]:
                f = a[r][c] / a[c][c]
                a[r] = [u - f * v for u, v in zip(a[r], a[c])]
    return {**fixed, **{n: a[i][size] / a[i][i] for n, i in idx.items()}}
