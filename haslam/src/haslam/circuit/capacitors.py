# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""What kind of capacitor a board's text and footprint name: one decision for the circuit roles, the simulators and the parts library.

    of('100uF 25V', 'Capacitor_SMD:CP_Elec_6.3x7.7')      Kind(tech='aluminium electrolytic', ...), .polarized True

The hints are read in the order of what they prove; the first level that says anything decides, and a weaker one is not asked:

    number     a part number: the record of the parts library that has it, else a maker's series (SERIES), else the one technology of all
               records whose numbers open with the same letters
    (stated    a technology that the facts give, in STATED: over everything but a record's)
    word       in value or fields: a dielectric code (X7R), 'ceramic', 'tantalum', 'electrolytic', 'film', 'polymer'
    footprint  what the footprint is named for: CP_Elec_6.3x7.7, CP_EIA-3528-21, C_Disc, C_Rect, C_0603_1608Metric
    hint       a case letter (KEMET_D), 'pol', a chip's size, a diameter, a word in the library's name

Hints of one level that contradict each other are said to be ambiguous (Kind.ambiguous); the footprint alone then decides, and such a part
gets class values, no estimate. Names are matched as whole words, so that a maker's (Murata_Electronics, Samsung_Electro_Mechanics) is none."""
from dataclasses import dataclass
from functools import lru_cache
import re

from . import values as V

STATED = "stated "            # stands before a technology that the facts state (haslam.intent.facts.part_words)
STATED_RX = re.compile(rf"(?<![A-Z]){STATED.upper()}(ELECTROLYTIC|POLYMER|HYBRID)(?![A-Z])")
CHIPS = r"(?:01005|0201|0402|0603|0805|1206|1210|1808|1812|2010|2220|2225)"
_B = r"(?<![A-Z0-9])"
# makers' series, by the form of the whole part number (letters, then the digits of voltage or capacitance)
SERIES = (
    ("ceramic", rf"CL\d\d[A-Z]\d[\dR]\d|G(?:RM|RT|RJ|CM|CJ|CG|CQ|JM|QM|MD|MA)\d{{2}}|KC[AM]\d\d|LLL\d\d|C{CHIPS}[CXSFT]\d[\dR]\d|[AC]C{CHIPS}[A-Z]{{2}}|"
                r"C\d{4}(?:X[5-8][RSTL]|C0G|COG|NP0|CH|JB|Y5V|Z5U)|CGA\d[A-Z0-9]\d?[A-Z]|CKG\d\d|[A-Z]MK\d{3}|M[SAL]AS[A-Z]\d|"
                rf"{CHIPS}(?:[A-Z]{{1,2}}|[1-7][ACDG]|X[57]R|NPO|CG)\d[\dR]\d[A-Z]|VJ\d{{4}}[A-Z]|C[1-6]\d\dC\d{{3}}[A-Z]\d|8850\d{{8}}|TCC{CHIPS}|CC{CHIPS}|MC{CHIPS}"),
    ("tantalum polymer", r"TP[BCEFGHLSU](?![A-Z0-9])|T5(?:2\d|3\d|9[1-9])-?[A-Z](?:\d{3}|(?![A-Z0-9]))|T5[589]-?[A-Z]{1,2}(?:\d|(?![A-Z0-9]))|TC[JMNQR][A-Z]\d{3}[KM]|F38\d[A-Z]\d{3}|"
                         r"\d{1,2}(?:R\d)?T[PQCDHV](?!V)[A-Z]{1,2}\d{2,4}M"),
    ("tantalum", r"(?:TAJ|TPS|NOJ|NOS|TRJ|THJ|TPM|TLJ|TMJ|TAC|TLC|TCS|TAP|TAR)[A-Z]?\d{3}[KMJ]|TAJ-?[A-Z](?![A-Z0-9])|T4(?:9\d)-?[A-Z](?:\d{3}|(?![A-Z0-9]))|T510-?[A-Z]\d{3}|"
                 r"(?:293|298|593|595|597)D\d{3}|TR3[A-Z]\d{3}|F9\d[\dA-Z][A-Z]\d{3}|TEES|CA45"),
    ("aluminium hybrid", r"EEH[A-Z]{2,3}\d?|HHX[A-Z]|HX[A-Z]\d{3}ARA|GY[A-E]\d[A-Z]\d{3}M|PH[RV]\d[A-Z]{3}\d{3}M|(?:AHA|AHD|RHA)\d{7}M"),
    ("aluminium polymer", r"A7[0-6]\d-?[A-Z]{0,2}\d{3}M|A7[0-6]\d(?![0-9A-Z])|EEF-?[A-Z]{2}\d|\d{1,3}(?:R\d)?S(?:VP|EP|EQP|XV)[A-Z]{0,2}\d+R?\d*M|P[CL][A-Z]\d[A-Z]\d[\dR]\dM|"
                          r"RN[ELSU]\d[A-Z]\d{3}M|AP[XS][A-Z]\d[\dR]\d|P(?:X[A-Z]|S[ACEFG])\d[\dR]\d[AE]|\d{1,3}(?:R\d)?A(?:VEA|VHA|REA|REP|RCP)\d{3}M|87[05]\d{9}|MAL218\d|"
                          r"[NV]P[LXTG][A-E]\d{4}|O[RV][KZ]\d{3}M"),
    ("aluminium electrolytic", r"EEE-?(?:[A-Z]{2}|T[A-Z])?\d[A-Z][A-Z]?\d[\dR]\d|EEE-?F[A-Z]{2}\d{3}|EE[UV][A-Z]{2}\d|EC[AE]-?[A-Z]?\d[A-Z][A-Z]{0,3}\d|U[A-Z]{2}\d[A-Z]\d[\dR]\d[MK]|"
                               r"E(?!MK)[A-Z]{2,3}\d[\dR]\d[AE][A-Z]{2}\d|86[0-5]\d{9}|MAL2(?!18|196)\d|VE[A-Z]\d{3}M|"
                               r"\d{1,3}(?:\.\d)?(?:YX[A-Z]|ZL[A-Z]?|RX30|SEV|T[ZPGRL]V|PX|PK|PW|MH5|MH7|ML)\d{1,5}M|RV[TESM]\d[A-Z]\d{3}|R[XZ][WKJ]\d{3}M"),
    ("film", r"(?:MK[SPT]|FK[SP])\d[A-Z]?\d{5}|(?:SMDI|SMDT)[A-Z]\d{5}|B32\d{3}|R[47]6[A-Z]{2}\d|C4A[A-Z]{3}\d|EC[QW][A-Z]?\d|ECH[UAS]\d|ECPU\d"),
)
SERIES_RX = tuple((tech, re.compile(rf"{_B}(?:{form})")) for tech, form in SERIES)
_CERAMIC = r"(?<![A-Z])(?:X[5-8][RSTUPL]|Y5[UV]|Z5U|C0G|COG|NP0|NPO|U2J)(?![A-Z0-9])|CERAMI|KERAMI|KERKO|(?<![A-Z])MLCC"
_TANTALUM = r"TANTAL|钽|(?<![A-Z])TANT(?![A-Z])|POSCAP|POLYTAN"
_ALUMINIUM = r"ELECTROLY|铝电解|ELEKTROLYT|(?<![A-Z])ELKO|(?<![A-Z])ELCO(?![A-Z])|ALUMIN|(?<![A-Z])(?:ALUM|ELECTRO(?![-_ ]?MECH))(?![A-Z])|(?<![A-Z])OS-?CON(?![A-Z])|(?<![A-Z])SP-?CAP(?![A-Z])"
_FILM = r"POLYPROP|POLYEST|(?<![A-Z])FILM|MYLAR|(?<![A-Z])MICA(?![A-Z])|(?<![A-Z])[MF]K[SPT]\d?(?![A-Z])|(?<![A-Z])WIMA(?![A-Z])"
_OTHER = r"SUPER-?CAP|(?<![A-Z])SUPER(?![A-Z])|(?<![A-Z])EDLC(?![A-Z])|GOLD-?CAP"
WORDS = tuple((k, re.compile(rx)) for k, rx in (
    ("ceramic", _CERAMIC), ("tantalum", _TANTALUM), ("aluminium", _ALUMINIUM), ("film", _FILM), ("other", _OTHER),
    ("polymer", r"POLYMER|POLYTAN|POSCAP|(?<![A-Z])OS-?CON(?![A-Z])|(?<![A-Z])SP-?CAP(?![A-Z])"), ("hybrid", r"(?<![A-Z])HYBRID")))
BODIES = tuple((k, re.compile(rx)) for k, rx in (
    ("tantalum", _TANTALUM + r"|(?<![A-Z])CP_EIA"),
    ("aluminium", _ALUMINIUM + r"|(?<![A-Z])C?ELEC(?![A-Z])|CAPELCO|(?<![A-Z])CAP_AL(?![A-Z])|ALUCAP|^E\d+(?:,\d)?-\d+|(?<![A-Z])CAP_?EL(?![A-Z])|(?<![A-Z])CAP[-_]?AE|(?<![A-Z])PANASONIC_[A-H]\d*(?![A-Z0-9])|SMD_BD\d"),
    ("ceramic", _CERAMIC + r"|(?<![A-Z])DIS[CK](?![A-Z])"), ("film", _FILM), ("other", _OTHER)))
RADIAL_RX = re.compile(r"(?<![A-Z])RADIAL(?!.*(?:BIPOLAR|RECT))|(?<![A-Z])CP_RADIAL|(?<![A-Z])CP_AXIAL")
POL_RX = re.compile(r"(?<![A-Z])CP_|(?:(?<![A-Z])(?:SMD)?C?|\d)_?(?<!NON)(?<!NON[-_ ])(?<!BI)(?<!BI[-_ ])(?<!UN)POL(?:AR(?:I[SZ]ED)?)?(?![A-Z])")
CAN_SIZE_RX = re.compile(r"(?<![A-Z])CPOL-?\d+(?:\.\d+)?X\d")
ROUND_RX = re.compile(r"^(?!.*(?:AXIAL|DIS[CK]|TRIM|CERAM)|D\dL$).*(?<![A-Z])B?D(?:[3-9]|[1-4]\d)(?:\.\d+)?(?!\d)")      # a diameter from 3 mm up: a round body, but a disc or an axial one
CASE_RX = re.compile(r"(?<![A-Z])(?:(?:CASE|SIZE)[-_ ]?|(?:KEMET|AVX|EIA)[-_]?)([A-EVWXYRPSTUHN])(?![A-Z0-9])|(?<![A-Z0-9])(?:EIA[-_ ]?)?(?:1411|2312|2917|3528|6032|7132|7343|7360|7361)(?!\d)")
PLAIN_CHIP_RX = re.compile(rf"(?<![A-Z0-9.])(?:C|CAP|CAPC|SMD|SM|R)?[-_]?{CHIPS}(?![0-9.])|CAPC\d{{4}}X?\d*|METRIC")
LIB_ID_RX = re.compile(r"[^\s:]+:(?!//)[^\s:]+")            # a footprint in a joined text
SOLID_RX = re.compile(r"(?<![A-Z])SOLID(?![A-Z])")
POLY_RX = re.compile(r"(?<![A-Z])POLY(?![A-Z])")
NON_POLAR_RX = re.compile(r"(?:BI|NON)[-_ ]?POL|(?<![A-Z0-9])(?:BP|NP)(?![A-Z0-9])|"
                          r"(?<![A-Z0-9])(?:U(?:EP|ES|VP|WP)\d[A-Z]\d|ECE-?A\d[A-Z]N\d)")          # makers' bipolar series
NON_POLAR_BODY_RX = re.compile(r"(?<![A-Z])C_(?:RADIAL_D[\d.]+MM_H|AXIAL_L)")     # KiCad: 'Non-Polar Electrolytic Capacitor'


SMALL_RX = re.compile(r"\s*[\d.,]+\s*[PNUµΜ]")      # a value with its unit: a bare 470 on a can is 470 uF
SMALLEST_UF = 0.1          # no aluminium or tantalum capacitor of less is made: the records' smallest are 0.1 and 0.22 uF


@dataclass(frozen=True)
class Kind:
    """tech: 'ceramic', 'film', 'other', 'aluminium electrolytic', 'aluminium polymer', 'aluminium hybrid', 'tantalum', 'tantalum polymer', or None
    where nothing says; why: the words that decided, and where they stand; ambiguous: what contradicts what ('' for nothing)."""
    tech: str | None
    level: str = ""
    why: str = ""
    ambiguous: str = ""
    non_polar: bool = False

    @property
    def polarized(self):
        """An electrolytic body, tantalum or aluminium: much ESR and inductance, no ceramic. (A bipolar electrolytic is one.)"""
        return (self.tech or "").startswith(("aluminium", "tantalum"))


def _record(text):
    """The technology on the record of a part number in the text, or None."""
    from haslam.parts import generic, library
    path = generic.path_of("capacitor", text)
    if path is None:
        return None
    r = library.load(path)
    t = r.get("technology") or generic.DIELECTRIC.search(f"{r.get('family')} {r.get('summary')}") and "ceramic"
    return t and (t.split()[0] if t.startswith("film") else "tantalum" if t.startswith("niobium") else t), r["mpn"]


def _opening(text):
    """(technology, number) where every record whose number opens with the same letters as one in the text is of one technology, or None."""
    from haslam.parts import generic
    hit = generic.by_opening(text, "same")
    if hit and not hit[0].startswith("niobium"):
        return ("ceramic" if hit[0].startswith("class") else hit[0].split()[0] if hit[0].startswith("film") else hit[0]), hit[1]


def _body(name):
    """({kind: the words} that a footprint's name says of a body, without weighing them)."""
    hits = {k: m[0] for k, rx in BODIES if (m := rx.search(name))}
    if not hits and RADIAL_RX.search(name):
        hits["aluminium"] = "RADIAL"                     # (a mounting word beside a technology; alone the round can)
    if not hits and CAN_SIZE_RX.search(name):
        hits["aluminium"] = CAN_SIZE_RX.search(name)[0]
    return hits


def _hints(name, text):
    """The weak ones, of a footprint's name first: a case letter, a polarity mark on a chip, a plain chip, a round body."""
    chip, pol, case = V.package(name).size or PLAIN_CHIP_RX.search(name), POL_RX.search(name), CASE_RX.search(name)
    if case and (pol or not chip):
        return "tantalum", case[0]
    if chip:
        return ("tantalum", pol[0]) if pol else ("ceramic", "a chip")
    if pol:
        return "aluminium", pol[0]
    if ROUND_RX.search(name):
        return "aluminium", "round"
    case, pol = CASE_RX.search(text), POL_RX.search(text)
    return ("tantalum", case[0]) if case else ("aluminium", pol[0]) if pol else (None, "")


def _name(family, hits):
    if family == "tantalum":
        return "tantalum polymer" if "polymer" in hits else "tantalum"
    if family == "aluminium":
        return "aluminium " + ("hybrid" if "hybrid" in hits else "polymer" if "polymer" in hits else "electrolytic")
    return family


@lru_cache(maxsize=65536)
def of(text, lib_id=""):
    """The Kind of a capacitor from its text (value and part-number fields; the footprint in it is not read twice) and its footprint's id."""
    lib_id = lib_id or next(iter(LIB_ID_RX.findall(text or "")), "")
    if facts := STATED_RX.findall((text or "").upper()):
        own = of(STATED_RX.sub(" ", text.upper()), lib_id)
        if own.why.startswith("record "):
            return own
        said = facts[-1].lower()
        solid = (own.tech or "").startswith("tantalum") or own.tech == "ceramic" and own.level == "hint"
        return Kind(("tantalum polymer" if said == "polymer" else "tantalum" if said == "electrolytic" else "aluminium hybrid") if solid else f"aluminium {said}",
                    "word", f"'{said}' stated in the facts", non_polar=own.non_polar)
    said = (text or "").replace(lib_id, " ").upper() if lib_id else (text or "").upper()
    nick, _, name = lib_id.upper().rpartition(":")
    name = name or said                                  # a footprint without a library is a word of the text like others
    # (a text that holds its footprint without the part the name spells is of another part, by the facts: haslam.circuit.values.footprint_text)
    whole = said if ":" in said and lib_id not in text else f"{said} {name} {nick}"
    non_polar = bool(NON_POLAR_RX.search(f"{said} {name}") or NON_POLAR_BODY_RX.search(name) and not POL_RX.search(said))
    words = {k: m[0] for k, rx in WORDS if (m := rx.search(said))}
    body = _body(name)
    weak, mark = _hints(name, said)
    if not weak and (n := _body(nick)):
        weak, mark = next(iter(n.items()))
    of_body = next(iter(body), None) or weak

    def kind(tech, level, why, against=""):
        return Kind(tech, level, why, against, non_polar and (tech or "").startswith("aluminium"))

    hit = _record(whole)
    if hit:
        return kind(hit[0], "number", f"record {hit[1]}")
    joined = whole.replace("-", "")
    found = {t: m[0] for t, rx in SERIES_RX if (m := rx.search(whole) or rx.search(joined))}
    if not found and (k := _opening(whole)):
        found = dict([k])
    if not {"polymer", "hybrid"} & set(words) and POLY_RX.search(said):      # of a polarized body its polymer, of any other a film
        words["polymer" if of_body in ("tantalum", "aluminium") else "film"] = "POLY"
    if of_body == "aluminium" and SOLID_RX.search(said):                     # an aluminium can with a solid electrolyte is a polymer one
        words.setdefault("polymer", "SOLID")
    qualified = {**body, **words}
    # 'polymer' and 'hybrid' name no body by themselves
    families = {k: v for k, v in words.items() if k not in ("polymer", "hybrid")}
    if {"polymer", "hybrid"} & set(words) and not families and of_body in ("tantalum", "aluminium"):
        families = {of_body: "polymer"}
    if {"polymer", "hybrid"} & set(words) and not families and of_body in ("ceramic", None):
        families = {"tantalum": "polymer"} if of_body else {"aluminium": "polymer"}
    C = SMALL_RX.match(said) and V.capacitance((text or "").replace(lib_id, " ") if lib_id else text)
    if C and C * 1e6 < SMALLEST_UF * (1 - 1e-6) and not found and not families and of_body in ("tantalum", "aluminium"):
        return kind(None, "footprint", "the value", f"the footprint is of a {of_body} capacitor, and none is made of {V.si(C, 'F')}")
    for level, hits in (("number", found), ("word", families), ("footprint", body)):
        if len(hits) > 1 and level == "word" and set(hits) == {"tantalum", "aluminium"} and "ELECTROLY" in hits["aluminium"]:
            hits = {"tantalum": hits["tantalum"]}        # a tantalum electrolytic capacitor
        if len(hits) == 1:
            (k, v), = hits.items()
            return kind(k if level == "number" else _name(k, qualified), level, v)
        if hits:
            against = " and ".join(f"'{v.strip()}' ({k})" for k, v in hits.items())
            return kind(_name(of_body, qualified) if of_body else None, level, "the footprint", f"{against} contradict each other")
    return kind(_name(weak, qualified) if weak else None, "hint", mark)


# the dielectric in makers' part numbers: Murata GRM155R71H (R7), Samsung CL05B, KEMET C0402C102K8R, TDK C1005X7R, Yageo CC0402KRX7R, AVX 04025C102K
_MURATA = {"R7": "X7R", "R6": "X5R", "C7": "X7S", "C8": "X6S", "D7": "X7T", "Z7": "X7R", "5C": "C0G"}
_SAMSUNG = {"A": "X5R", "B": "X7R", "C": "C0G", "X": "X6S", "Y": "X7S", "Z": "X7T"}
_KEMET = {"R": "X7R", "G": "C0G", "P": "X5R"}
_AVX = {"A": "C0G", "C": "X7R", "D": "X5R", "Z": "X7S"}
NUMBER_DIELECTRIC = (
    (re.compile(rf"{_B}G(?:RM|RT|CM|CG|CJ|JM|QM)\d{{2}}[0-9A-Z]({'|'.join(_MURATA)})"), _MURATA),
    (re.compile(rf"{_B}CL\d\d([{''.join(_SAMSUNG)}])\d[\dR]\d"), _SAMSUNG),
    (re.compile(rf"{_B}C{CHIPS}[CXSFT]\d[\dR]\d[A-Z]\d([{''.join(_KEMET)}])"), _KEMET),
    (re.compile(rf"{_B}{CHIPS}[1-9ZYD]([{''.join(_AVX)}])\d[\dR]\d[A-Z]"), _AVX),
    (re.compile(rf"{_B}(?:C\d{{4}}|CGA\w{{3,4}}|[AC]C{CHIPS}[A-Z]{{2}})(X[5-8][RSTL]|C0G|NPO|NP0)"), None))


def dielectric_of_number(text):
    """The dielectric a ceramic capacitor's part number codes (GRM155R71H102KA01: X7R), or None."""
    for rx, codes in NUMBER_DIELECTRIC:
        if m := rx.search((text or "").upper()):
            return codes[m[1]] if codes else m[1].replace("NPO", "C0G").replace("NP0", "C0G")
    return None


def of_footprint(fp):
    """The Kind of a board footprint (haslam.board.model.Footprint) or netlist part."""
    return of(V.part_text(fp.value or "", fp.lib_id or "", getattr(fp, "fields", None)), fp.lib_id)
