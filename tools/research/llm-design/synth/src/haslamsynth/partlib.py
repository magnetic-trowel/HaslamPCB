# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""What is known about a part card's part, from outside the card: its record in haslam's parts library
(haslam.parts, sourced from datasheets) or, without one, KiCad's symbol of the same name.

`reference(defn, symlibs)` finds it; `pin_function` and `package` turn the many spellings of a pin's function and of a
package into terms that can be compared; `compare_pins` and `compare_package` do so. Nothing here knows the circuit:
the checks over the netlist are in haslamsynth.circuit.

Every comparison has three answers: agrees, differs, cannot tell. "Cannot tell" is reported as unverified, never as
an error, so an unknown spelling costs coverage and not a false alarm.
"""
import functools
import re
from dataclasses import dataclass, field

# ---------------------------------------------------------------------------------------------
# Finding the part


@dataclass
class Reference:
    """A source for one part: `pins` {number: function text}, `package` name, `params` (library records only)."""
    kind: str                       # "library" (haslam.parts record) | "kicad" (symbol of the same name)
    name: str
    exact: bool                     # the card names this very part; False: the same base part, another ordering code
    pins: dict
    package: str = ""
    body: tuple = None
    lands: list = field(default_factory=list)      # [(pin, x, y, w, h)]
    manufacturer: str = ""
    cls: str = ""
    polarity: str = None
    params: dict = field(default_factory=dict)
    equations: dict = field(default_factory=dict)
    summary: str = ""

    @property
    def label(self):
        return f"parts library record {self.name}" if self.kind == "library" else f"KiCad symbol {self.name}"

    def value(self, key, which=("typ", "max", "min")):
        """The first of `which` the record gives for a parameter, or None."""
        p = self.params.get(key) or {}
        return next((float(p[w]) for w in which if p.get(w) is not None), None)

    def text(self, number):
        return self.pins.get(str(number), "")


@functools.lru_cache(maxsize=1)
def _records():
    """{upper-case MPN: record}; None when haslam is not importable."""
    try:
        from haslam.parts import library
    except ImportError:
        return None
    return {re.sub(r"\s", "", r["mpn"]).upper(): r for r in library.records().values()}


def library_available():
    return _records() is not None


# What may follow a part number, set off by a separator, without making it another part: reel, finish and packing codes
# (Diodes -7-F, Vishay -E3/61, Nexperia ,215, TI /NOPB, ADI #TRPBF, MCC -TP). Anything else after a dash is another
# part until shown otherwise: ESP32-C3 is not an ESP32, LM2596-12 not an LM2596-5.0.
_ORDERING = re.compile(r"-(7|13)(-F)?|-[EM]3(/\w+)?|,\d{3}|/NOPB|#(TR|TRM)?PBF|-(TP|T|TR|R|REEL|REEL7|RL|RL7|T1|TL)|[-/]\d{2}[AT]", re.I)
# codes glued to the number that keep the maker's SOT-23 (or SOD) part of the plain name (onsemi LT1G, Diodes TA)
_GLUED = re.compile(r"L?T[13]G?|WT[13]G|TA|TRL?|CT", re.I)


def _same_part(a, b):
    """'exact', 'base' or None for two upper-case part numbers. 'base': one is the other plus an ordering code
    (2N7002 and 2N7002-7-F, SMAJ15A and SMAJ15A-E3/61). TI's small-reel T for R is the same part. A longer name of
    any other form is another part (2N7002K, BSS123Q, ESP32-C3; TPS709B33 against TPS70933 has another pin order)."""
    if a == b:
        return "exact"
    short, long_ = sorted((a, b), key=len)
    if len(short) >= 4 and re.search(r"\d", short) and long_.startswith(short) and _ORDERING.fullmatch(long_[len(short):]):
        return "base"
    if len(a) == len(b) and a[:-1] == b[:-1] and {a[-1], b[-1]} == {"R", "T"} and len(a) >= 9:
        return "exact"
    return None


@functools.lru_cache(maxsize=None)
def library_record(mpn):
    """(record, exact) of the library for this part number, or (None, False). Several base matches that disagree on
    pins or package name nothing."""
    recs = _records()
    key = re.sub(r"\s", "", mpn or "").upper()
    if not recs or not key:
        return None, False
    if key in recs:
        return recs[key], True
    hits = [(r, m) for k, r in recs.items() if (m := _same_part(key, k))]
    best = [h for h in hits if h[1] == "exact"] or hits
    if not best or len({repr(((r.get("package") or {}).get("pins"), package((r.get("package") or {}).get("name", ""))))
                        for r, _ in best}) > 1:
        return None, False
    return best[0][0], best[0][1] == "exact"


@functools.lru_cache(maxsize=4)
def _kicad_names(dirs):
    """{upper-case symbol name: [Lib:Name]} of the installed symbol libraries (names only: a text scan)."""
    out = {}
    for d in dirs:
        for f in sorted(d.glob("*.kicad_sym")):
            for name in re.findall(r'^(?:\t| {2})\(symbol "([^"]+)"', f.read_text(), re.M):
                out.setdefault(name.upper(), []).append(f"{f.stem}:{name}")
    return out


def kicad_symbol(mpn, symlibs):
    """(LibSymbol, exact) of the KiCad symbol named after this part, or (None, False)."""
    key = re.sub(r"\s", "", mpn or "").upper()
    if symlibs is None or len(key) < 4 or not re.search(r"\d", key):
        return None, False
    names = _kicad_names(tuple(symlibs.dirs))
    hits = names.get(key)
    if hits:
        return symlibs.get(hits[0]), True
    for cut in range(len(key) - 1, 4, -1):
        hits = names.get(key[:cut])
        if hits:
            rest = key[cut:]
            if _GLUED.fullmatch(rest) or (_same_part(key, key[:cut]) == "base"):
                return symlibs.get(hits[0]), False
            return None, False
    return None, False


def _prop(sym, name):
    from . import sexpr
    return next((str(p[2]) for p in sexpr.find_all(sym.node, "property") if p[1] == name), "")


def reference(defn, symlibs=None):
    """The Reference for a part card, or None: library record first, then a KiCad symbol of the part's name other than
    the one the card already takes its pins from."""
    rec, exact = library_record(defn.mpn)
    if rec is not None:
        pk = rec.get("package") or {}
        return Reference("library", rec["mpn"], exact, {str(k): str(v) for k, v in (pk.get("pins") or {}).items()},
                         pk.get("name", ""), tuple(pk["body_mm"][:2]) if pk.get("body_mm") else None,
                         [(str(x[0]), *map(float, x[1:5])) for x in pk.get("lands_mm") or []],
                         rec.get("manufacturer", ""), rec["class"], rec.get("polarity"), rec.get("params", {}),
                         rec.get("equations", {}), rec.get("summary", ""))
    sym, exact = kicad_symbol(defn.mpn, symlibs)
    if sym is None or (sym.lib_id == defn.symbol and not defn.pinmap and not defn.pin_names):
        return None
    desc = _prop(sym, "Description")
    pol = None
    if sym.lib_id.startswith(("Transistor_FET", "Transistor_BJT")) and not re.search(r"\bdual\b|complementary", desc, re.I):
        pol = "P" if re.search(r"\bP-?(ch|MOS)|\bPNP\b", desc, re.I) else \
            "N" if re.search(r"\bN-?(ch|MOS)|\bNPN\b", desc, re.I) else None
    lib = sym.lib_id.split(":")[0]
    cls = {"Transistor_FET": "mosfet", "Transistor_BJT": "bjt", "Regulator_Linear": "regulator",
           "Regulator_Switching": "controller", "Diode": "diode", "Battery_Management": "charger"}.get(lib, "")
    pins = {p.number: p.name for p in sym.pins if p.name not in ("", "~")}
    if set(pins.values()) == {"A1", "A2"}:
        pins = {}                       # KiCad draws many unidirectional TVS as bidirectional: that names no polarity
    return Reference("kicad", sym.lib_id, exact, pins,
                     _prop(sym, "Footprint").split(":")[-1], cls=cls, polarity=pol, summary=desc)


# ---------------------------------------------------------------------------------------------
# Pin functions

# function: the names that mean it. One name may mean several (OUT is a switching regulator's switch node too).
FUNCTIONS = {
    "gnd": "GND GROUND VSS PGND AGND SGND DGND GNDA GNDD COMMON RTN VEE V- 0V VSSA GNDPAD HGND",
    "vin": "IN VIN VI INPUT PVIN AVIN VINA VINP VSUP VSUPPLY VCC VDD V+ VS VCCA VDDA AVDD DVDD VBAT VBUS VPP",
    "vcc": "VCC VDD V+ VS INTVCC VREG PVCC DRVCC VCCA VDDA AVDD DVDD VDDIO VL BIAS VBIAS",
    "out": "OUT VOUT VO OUTPUT PVOUT Q",
    "sw": "SW LX PH PHASE VSW LL L SWN OUT OUTPUT SWITCH",
    "en": "EN ENABLE ENA CE RUN SHDN SD ON/OFF ONOFF STBY SHUTDOWN CTRL DIS UVLO OFF",
    "fb": "FB VFB FEEDBACK ADJ ADJUST VSENSE SENSE SNS VOS FBX SET VSET VADJ",
    "boot": "BST BOOT BS CB VBST CBOOT BOOST HB VBOOT",
    "pg": "PG PGOOD PWRGD POK PWRGOOD RESET",
    "ss": "SS TR SST TRACK SOFTSTART CSS",
    "comp": "COMP VC ITH",
    "rt": "RT FREQ CLK FSW SYNC RON OSC FSEL",
    "nr": "NR BYP BYPASS BP NOISE",
    "gate": "G GATE", "drain": "D DRAIN", "source": "S SOURCE",
    "base": "B BASE", "collector": "C COLLECTOR", "emitter": "E EMITTER",
    "anode": "A ANODE AN", "cathode": "K CATHODE KA CA",
    "prog": "PROG ISET", "stat": "STAT CHRG CHG STDBY DONE",
    "nc": "NC N/C DNC", "pad": "EP PAD EXPOSED TAB THERMAL POWERPAD EPAD TP",
}
_BY_NAME = {}
for _f, _names in FUNCTIONS.items():
    for _n in _names.split():
        _BY_NAME.setdefault(_n, set()).add(_f)
# functions one pin may carry under different names, so that a difference between them proves nothing
_ALIKE = [{"vin", "vcc"}, {"out", "sw"}, {"out", "fb"}, {"fb", "nr"}, {"pad", "gnd"}, {"pad", "drain"},
          {"pad", "collector"}, {"pad", "cathode"}, {"pad", "anode"}, {"pad", "source"}, {"pad", "nc"},
          {"pad", "out"}, {"pad", "vin"}, {"gnd", "nc"}, {"gnd", "anode"}, {"pg", "stat"}, {"ss", "nr"}, {"ss", "en"}, {"rt", "fb"}]


def plain(name):
    """A pin name without its overbar, explanation and case: '~{EN}' -> 'EN', 'K (cathode band)' -> 'K'."""
    s = re.sub(r"~?\{([^}]*)\}", r"\1", str(name or ""))
    s = re.sub(r"\s*\([^)]*\)", "", s).strip()
    return s.lstrip("~").upper()


def pin_function(name):
    """(functions, index) of a pin name: ({'sw', 'out'}, '1') for 'SW1'; (set(), '') for a name not known."""
    raw = str(name or "")
    s = plain(raw)
    if re.match(r"NOT CONNECTED|NO CONNECT|^NC\d*$|^N/C$|^DNC$", s):
        return {"nc"}, ""
    if re.match(r"(EXPOSED|THERMAL|POWERPAD|EP\b|PAD\b|TAB\b)", s):
        return {"pad"}, ""
    out, index = set(), ""
    if "(SWITCH" in raw.upper():
        out.add("sw")
    for tok in [s, *re.split(r"[/ ,]+", s), *(["GND"] if s.endswith("_HGND") else [])]:
        if tok in _BY_NAME:
            out |= _BY_NAME[tok]
            continue
        m = re.fullmatch(r"([A-Z+\-/]+?)_?(\d)", tok)
        if m and m.group(1) in _BY_NAME:
            out |= _BY_NAME[m.group(1)]
            index = index or m.group(2)
    return out, index


def same_function(a, b):
    """True, False or None (cannot tell) for two pin names."""
    if plain(a) == plain(b):
        return True
    (fa, ia), (fb, ib) = pin_function(a), pin_function(b)
    if not fa or not fb:
        return None
    if fa & fb:
        # GND1 and GND2 are one function; SW1 and SW2, D1 and D2 are not
        return None if not (ia and ib) or ia == ib or fa & {"gnd", "vin", "nc"} else False
    if any((fa & p) and (fb & p) for p in _ALIKE):
        return None
    return False


def compare_pins(pins, ref, pads=None):
    """[(kind, text)] for a card's pins [(number, name, type)] against a Reference's.

    kind: 'differs' (the two name other functions, or the card gives a pin another pin's name), 'missing' (a pin of
    the part the card does not have, and no other card pin has its function), 'extra' (the card has a numbered pin
    the part has not), 'unknown' (a name this module cannot place)."""
    out = []
    card = {str(n): (name, typ) for n, name, typ in pins}
    lib = ref.pins
    if not lib or not card:
        return out
    where = {}
    for n, f in lib.items():
        where.setdefault(plain(f), []).append(n)
    if _units_renamed(card, lib):
        lib = {n: card[n][0] if n in card else f for n, f in lib.items()}
    if {plain(name) for name, _ in card.values()} == {"A1", "A2"} and len(card) == 2:
        card = {n: ("", typ) for n, (_, typ) in card.items()}    # a TVS drawn as bidirectional names no polarity
    for n, (name, typ) in sorted(card.items(), key=lambda kv: _nat(kv[0])):
        if n not in lib:
            continue
        if not plain(name) or plain(name) == n:
            continue
        same = same_function(name, lib[n])
        if typ == "no_connect" and pin_function(lib[n])[0] and not pin_function(lib[n])[0] & {"nc", "pad"}:
            same = False
        others = [x for x in where.get(plain(name), []) if x != n]
        if same is None and others and plain(lib[n]) != plain(name) and not pin_function(name)[0] & {"nc"}:
            # the part has a pin of exactly this name, elsewhere
            same = False if not pin_function(name)[0] & pin_function(lib[n])[0] else None
        if same is False:
            at = f"; {plain(name)} is pin {'/'.join(others)}" if others else ""
            out.append(("differs", f"pin {n} is {name!r} on the card and {lib[n]!r} in the record{at}"))
        elif same is None and not (pin_function(name)[0] and pin_function(lib[n])[0]):
            out.append(("unknown", f"pin {n}: {name!r} against {lib[n]!r}"))
    served = [f for name, _ in card.values() for f in [pin_function(name)[0]]]
    spare = [n for n in card if n not in lib]
    for n, f in lib.items():
        fs = pin_function(f)[0]
        if n in card or fs & {"nc"} and not fs - {"nc", "pad"}:
            continue
        # a tab or a lead KiCad's footprint joins to another pad, or the exposed pad under another number
        if spare and (fs & {"pad", "gnd", "drain", "collector", "cathode"}):
            continue
        if (pads is None or n not in pads) and any(fs & s for s in served):
            continue
        if fs == {"pad"} and pads is not None and n not in pads:
            continue
        out.append(("missing", f"pin {n} ({f}) of the part is not on the card"))
    if any(n not in card and pin_function(f)[0] & {"pad", "gnd"} for n, f in lib.items()):
        spare = []                       # the exposed pad under another number
    for n in spare:
        fs = pin_function(card[n][0])[0]
        if fs & {"pad", "gnd", "drain", "collector", "cathode", "nc"} or not re.fullmatch(r"\d+", n):
            continue
        out.append(("extra", f"the card has a pin {n} ({card[n][0] or '-'}); the part has pins {_span(lib)}"))
    return out


def _units_renamed(card, lib):
    """A dual part whose two halves are numbered the other way round (E1 B1 C1 for E2 B2 C2) is the same part."""
    common = [n for n in card if n in lib]
    if len(common) < 4 or len(common) != len(lib):
        return False
    swap = {}
    for n in common:
        (fa, ia), (fb, ib) = pin_function(card[n][0]), pin_function(lib[n])
        if not (fa & fb) or bool(ia) != bool(ib) or (ia and swap.setdefault(ia, ib) != ib):
            return False
    return len(swap) == 2 and len(set(swap.values())) == 2


def _span(lib):
    ks = sorted(lib, key=_nat)
    return ", ".join(ks) if len(ks) <= 8 else f"{ks[0]} to {ks[-1]} ({len(ks)})"


def _nat(s):
    return [(0, int(t)) if t.isdigit() else (1, t) for t in re.findall(r"\d+|\D+", str(s))]


# ---------------------------------------------------------------------------------------------
# Packages

# (pattern, family, leads or None = the number in group 1). Order matters: the first match names the package.
_PACKAGES = [(re.compile(p, re.I), fam, n) for p, fam, n in [
    (r"\bSOT-?223-?([3-8])\b", "SOT-223", None), (r"\bSOT-?223\b", "SOT-223", 3),
    (r"\bSOT-?89-?([35])\b", "SOT-89", None), (r"\bSOT-?89\b", "SOT-89", 3),
    (r"SOT-?23-THIN[- ]?(\d)", "SOT-23", None), (r"\bT?SOT-?23-?([3568])L?\b", "SOT-23", None),
    (r"\bT?SOT-?25\b|\bTSOP-?5\b|SC-?74A\b", "SOT-23", 5), (r"\bT?SOT-?26\b|\bTSOP-?6\b|SC-?74\b|SuperSOT-?6", "SOT-23", 6),
    (r"SOT-?353|SC-?70-?5|SC-?88A", "SC-70", 5), (r"SOT-?363|SC-?70-?6|SC-?88\b", "SC-70", 6),
    (r"SOT-?323F?|SC-?70(-3)?\b", "SC-70", 3), (r"\bSOT-?23[AF]?\b|TO-?236|SuperSOT-?3|SC-?59", "SOT-23", 3),
    (r"SOT-?553", "SOT-553", 5), (r"SOT-?563", "SOT-563", 6), (r"SOT-?583", "SOT-583", 8), (r"SOT-?666", "SOT-666", 6),
    (r"SOT-?523|SC-?89|SC-?75", "SOT-523", 3), (r"SOT-?723", "SOT-723", 3), (r"SOT-?143", "SOT-143", 4),
    (r"SOD-?123", "SOD-123", 2), (r"SOD-?323|SC-?76|SC-?90", "SOD-323", 2), (r"SOD-?523|SC-?79", "SOD-523", 2),
    (r"SOD-?923", "SOD-923", 2), (r"SOD-?128", "SOD-128", 2), (r"MiniMELF|SOD-?80", "MiniMELF", 2),
    (r"DO-?214AC|\bSMA\b", "SMA", 2), (r"DO-?214AA|\bSMB\b", "SMB", 2), (r"DO-?214AB|\bSMC\b", "SMC", 2),
    (r"DO-?35|DO-?204AH", "DO-35", 2), (r"DO-?41|DO-?204AL", "DO-41", 2), (r"DO-?201", "DO-201", 2),
    (r"TO-?277", "TO-277", 3), (r"TO-?92", "TO-92", 3), (r"TO-?247", "TO-247", 3),
    (r"TO-?220-?([3-9])\b", "TO-220", None), (r"TO-?220", "TO-220", 3),
    (r"TO-?263-?([3-9])\b", "TO-263", None), (r"TO-?263|D2PAK", "TO-263", 3),
    (r"TO-?252-?([3-5])\b", "TO-252", None), (r"TO-?252|\bDPAK", "TO-252", 3),
    (r"(?:HT|T)SSOP-?(\d+)", "TSSOP", None), (r"(?:HV|V)SSOP-?(\d+)|H?MSOP-?(\d+)", "MSOP", None),
    (r"\bSSOP-?(\d+)", "SSOP", None),
    (r"\b(?:H|E|P)?(?:SOIC|SOP|SO)-?(\d+)", "SOIC", None),
    (r"[A-Z]*QFN[A-Z-]*?-?(\d+)", "no-lead", None), (r"(?:[A-Z]*SON|[A-Z]*DFN)[A-Z-]*?-?(\d+)", "no-lead", None),
    (r"[TL]?QFP-?(\d+)", "QFP", None), (r"\bDIP-?(\d+)", "DIP", None),
]]


def same_maker(a, b):
    """Whether two manufacturer names are one company, as far as the names tell; an unstated one does not differ."""
    if not a or not b:
        return True
    wa, wb = (re.findall(r"[a-z0-9]+", x.lower()) for x in (a, b))
    ini = lambda w: "".join(x[0] for x in w)
    return wa[0].startswith(wb[0]) or wb[0].startswith(wa[0]) or wa[0] in (ini(wb), ini(wb[:2])) or wb[0] in (ini(wa), ini(wa[:2]))


def package(text):
    """(family, leads, (short, long) body mm or None) of a package or footprint name, or None. Names of one land
    pattern give one family: SOT-25 = SOT-23-5 = TSOT-23-5 = TSOP-5, DPAK = TO-252, SMA = DO-214AC."""
    s = re.sub(r"_", " ", str(text or ""))
    for pat, fam, n in _PACKAGES:
        m = pat.search(s)
        if not m:
            continue
        if n is None:
            n = int(next(g for g in m.groups() if g))
            if fam in ("TO-252", "TO-263") and n == 2:
                n = 3
        d = re.search(r"(\d+(?:\.\d+)?)\s*(?:mm)?\s*[x×]\s*(\d+(?:\.\d+)?)\s*mm", s)
        return fam, n, tuple(sorted((float(d.group(1)), float(d.group(2))))) if d else None
    return None


def _lands_fit(lands, pads):
    """True when, in some quarter turn, every land and the footprint pad of its number have their centres inside each
    other (mere overlap would pass a 0.95 mm pitch part on 0.65 mm pads); False when none does; None when the numbers
    do not correspond. Both patterns are centred on their common pins first."""
    by = {}
    for p in pads:
        if p.copper:
            by.setdefault(p.number, []).append(p)
    common = [row for row in lands if row[0] in by]
    if len(common) < 2 or len(common) < 0.6 * len(lands):
        return None
    if any(len(by[r[0]]) > 1 for r in common) or len({r[0] for r in common}) != len(common):
        return None
    cx = [(min(r[i + 1] for r in common) + max(r[i + 1] for r in common)) / 2 for i in (0, 1)]
    ps = [by[r[0]][0] for r in common]
    px = [(min(getattr(p, a) for p in ps) + max(getattr(p, a) for p in ps)) / 2 for a in "xy"]
    for turn in range(4):
        ok = True
        for (_, x, y, w, h), p in zip(common, ps):
            x, y = x - cx[0], y - cx[1]
            for _ in range(turn):
                x, y, w, h = -y, x, h, w
            hx, hy = p.extents()
            if abs(x - (p.x - px[0])) > min(w / 2, hx) or abs(y - (p.y - px[1])) > min(h / 2, hy):
                ok = False
                break
        if ok:
            return True
    return False


def compare_package(footprint, ref, pads=None):
    """(True | False | None, text): does the card's footprint fit the part's package? The names decide when both are
    known and equal; otherwise the maker's land pattern (library records) laid over the footprint's pads."""
    a, b = package(footprint.split(":")[-1]), package(ref.package)
    says = f"{footprint.split(':')[-1]} against the part's {ref.package}"
    if a and b and a[0] == b[0] and a[1] == b[1]:
        body = b[2] or (tuple(sorted(ref.body)) if ref.body and b[0] == "no-lead" else None)
        if a[0] != "no-lead" or not (a[2] and body) or max(abs(x - y) for x, y in zip(a[2], body)) <= 0.25:
            return True, says
        return False, says + f" (body {body[0]:g} x {body[1]:g} mm)"
    fit = _lands_fit(ref.lands, pads) if ref.lands and pads else None
    if fit:
        return True, says + " (its land pattern fits)"
    if a and b:
        return False, says
    if fit is False:
        return False, says + " (its land pattern does not lie on the footprint's pads)"
    return None, says
