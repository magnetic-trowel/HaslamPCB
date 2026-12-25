# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The design rules a board's source states: which of its rules somebody set, and the values the original design
file gives.

A board without a .kicad_pro runs under KiCad's defaults (0.2 mm clearance and track, 0.5 mm via, 0.5 mm copper to
edge). `kicad-cli pcb import` writes no project, so an imported Eagle or Altium board loses the rules its file
holds, and a KiCad 6+ board committed without its project never had them. `stated_dims` says which rules the board's
own files set (the others are KiCad's defaults, nobody's decision); `read_source` reads a source's rules:

    .brd            Eagle XML <designrules> (md*: spacings, ms*: sizes, rl*/rv*: rings)
    .pcbdoc         Altium Rules6 stream (enabled rules of scope All/All, the highest priority of each kind)
    .kicad_pro      KiCad 6+ project
    .pro            KiCad 5 project (MinTrackWidth, ..., [pcbnew/Netclasses/*])

-> dict(format, file, values={dimension: mm}, text={dimension: what the file says}). Dimensions: clearance,
track_width (the minimum), via_diameter, via_drill, annular, edge_clearance, hole_to_hole, hole_clearance. A
dimension the source does not state is absent, never filled in.
"""
from __future__ import annotations

import json
import re
import struct
import xml.etree.ElementTree as ET
from pathlib import Path

from haslam.board.kicad_file import RULE_DEFAULTS

DIMS = ("clearance", "track_width", "via_diameter", "via_drill", "annular", "edge_clearance", "hole_clearance",
        "hole_to_hole")
_PRO_KEYS = dict(track_width="min_track_width", via_diameter="min_via_diameter", via_drill="min_through_hole_diameter",
                 annular="min_via_annular_width", edge_clearance="min_copper_edge_clearance",
                 hole_clearance="min_hole_clearance", hole_to_hole="min_hole_to_hole")
_SETUP_KEYS = dict(track_width="trace_min", via_diameter="via_min_size", via_drill="via_min_drill",
                   edge_clearance="edge_clearance")
DEFAULTS = dict({d: RULE_DEFAULTS[k] for d, k in _PRO_KEYS.items()}, clearance=0.2)
_UNIT = dict(mm=1.0, mil=0.0254, mic=0.001, inch=25.4)


def _mm(text):
    """'6mil', '0.15mm', '0.2' (Eagle: millimetres without a unit) -> mm, None when it is no length."""
    m = re.fullmatch(r"\s*([-+0-9.eE]+)\s*(mm|mil|mic|inch)?\s*", str(text or ""))
    try:
        return round(float(m.group(1)) * _UNIT[m.group(2) or "mm"], 5) if m else None
    except ValueError:
        return None


# ----------------------------------------------------------------------------- what the board itself states
def stated_dims(board_path):
    """{dimension: the file that states it} for a board as its author left it (the corpus's files, not a prepared
    task's: preparing a board writes a project holding KiCad's defaults)."""
    p = Path(board_path)
    pro = p.with_suffix(".kicad_pro")
    if pro.exists():
        try:
            d = json.loads(pro.read_text(encoding="utf-8", errors="replace"))
        except ValueError:
            return {}
        rules = ((d.get("board") or {}).get("design_settings") or {}).get("rules") or {}
        out = {dim: pro.name for dim, k in _PRO_KEYS.items() if rules.get(k) is not None}
        if any(c.get("clearance") is not None for c in (d.get("net_settings") or {}).get("classes") or []):
            out["clearance"] = pro.name
        return out
    text = p.read_text(encoding="utf-8", errors="replace")
    out = {dim: "board setup" for dim, k in _SETUP_KEYS.items() if re.search(rf"^\s*\({k} ", text, re.M)}
    if re.search(r"^\s*\(net_class ", text, re.M):
        out["clearance"] = "board setup"
    return out


# ----------------------------------------------------------------------------- Eagle
def _eagle(path):
    try:
        root = ET.parse(path).getroot()
    except ET.ParseError:
        return None      # a binary board (Eagle 5 and older, or Allegro's .brd)
    dr = root.find(".//board/designrules")
    if dr is None:
        return None
    par = {p.get("name"): p.get("value") for p in dr.findall("param")}
    vals, text = {}, {}

    def put(dim, names, pick):
        vs = [(v, n) for n in names if (v := _mm(par.get(n))) is not None and v > 0]     # 0: the check is off
        if vs:
            vals[dim] = pick(v for v, _ in vs)
            text[dim] = " ".join(f"{n}={par[n]}" for _, n in vs)
    # one KiCad class clearance stands for Eagle's per-kind spacings: the smallest, so what Eagle allows is legal
    put("clearance", ("mdWireWire", "mdWirePad", "mdWireVia", "mdPadPad", "mdPadVia", "mdViaVia", "mdSmdPad",
                      "mdSmdVia", "mdSmdSmd"), min)
    put("track_width", ("msWidth",), min)
    put("via_drill", ("msDrill",), min)
    put("annular", ("rlMinViaOuter",), min)
    put("edge_clearance", ("mdCopperDimension",), min)
    put("hole_to_hole", ("mdDrill",), min)
    if "via_drill" in vals and "annular" in vals:
        # Eagle sizes a via's ring as a share of its drill between two limits
        share = float(par.get("rvViaOuter") or 0) * vals["via_drill"]
        top = _mm(par.get("rlMaxViaOuter"))
        ring = max(vals["annular"], min(share, top) if top else share)
        vals["via_diameter"] = round(vals["via_drill"] + 2 * ring, 4)
        text["via_diameter"] = f"msDrill + 2 rings ({text['annular']}, rvViaOuter={par.get('rvViaOuter')})"
    classes = [c.attrib for c in root.findall(".//board/classes/class")]
    return dict(format="eagle", name=dr.get("name"), values=vals, text=text, classes=classes)


# ----------------------------------------------------------------------------- Altium
def cfb_stream(data, path):
    """One stream of a Microsoft compound file (Altium's .PcbDoc): path = the storage and stream names."""
    if data[:8] != b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        raise ValueError("not a compound file")
    ssz, mssz = 1 << struct.unpack_from("<H", data, 30)[0], 1 << struct.unpack_from("<H", data, 32)[0]
    nfat, dir0, _, cutoff, mfat0, _, difat0 = struct.unpack_from("<I I I I I I I", data, 44)

    def sector(i):
        return data[(i + 1) * ssz:(i + 2) * ssz]
    difat = list(struct.unpack_from("<109I", data, 76))
    k = ssz // 4
    seen = set()
    while difat0 < 0xFFFFFFFA and difat0 not in seen:
        seen.add(difat0)
        s = struct.unpack(f"<{k}I", sector(difat0))
        difat += s[:-1]
        difat0 = s[-1]
    fat = []
    for s in difat:
        if s < 0xFFFFFFFA:
            fat += struct.unpack(f"<{k}I", sector(s))

    def chain(i, table):
        out, been = [], set()
        while i < 0xFFFFFFFA and i not in been and i < len(table):
            been.add(i)
            out.append(i)
            i = table[i]
        return out
    dirs = b"".join(sector(i) for i in chain(dir0, fat))
    ents = []
    for o in range(0, len(dirs) - 127, 128):
        n = struct.unpack_from("<H", dirs, o + 64)[0]
        left, right, child = struct.unpack_from("<III", dirs, o + 68)
        start, size = struct.unpack_from("<IQ", dirs, o + 116)
        ents.append((dirs[o:o + max(n - 2, 0)].decode("utf-16-le", "replace"), left, right, child, start,
                     size & 0xFFFFFFFF))

    def kids(i):
        todo, out, been = [ents[i][3]], [], set()
        while todo:
            j = todo.pop()
            if j >= len(ents) or j in been:
                continue
            been.add(j)
            out.append(j)
            todo += [ents[j][1], ents[j][2]]
        return out
    at = 0
    for name in path:
        at = next((j for j in kids(at) if ents[j][0] == name), None)
        if at is None:
            raise KeyError("/".join(path))
    start, size = ents[at][4], ents[at][5]
    if size >= cutoff:
        return b"".join(sector(i) for i in chain(start, fat))[:size]
    mfat = [x for i in chain(mfat0, fat) for x in struct.unpack(f"<{k}I", sector(i))]
    mini = b"".join(sector(i) for i in chain(ents[0][4], fat))
    return b"".join(mini[i * mssz:(i + 1) * mssz] for i in chain(start, mfat))[:size]


def altium_rules(data):
    """[{key: text}] of an Altium board's rules, from its Rules6 stream: records of a 16-bit kind, a 32-bit length
    and '|KEY=value|...' text."""
    s = cfb_stream(data, ("Rules6", "Data"))
    out, i = [], 0
    while i + 6 <= len(s):
        n = struct.unpack_from("<I", s, i + 2)[0]
        rec = s[i + 6:i + 6 + n].rstrip(b"\0").decode("cp1252", "replace")
        out.append(dict(kv.split("=", 1) for kv in rec.split("|") if "=" in kv))
        i += 6 + n
    return out


def _altium(path):
    try:
        rules = altium_rules(Path(path).read_bytes())
    except (ValueError, KeyError, struct.error, IndexError):
        return None
    vals, text = {}, {}

    def put(dim, kind, key):
        rs = [r for r in rules if r.get("RULEKIND") == kind and r.get("ENABLED", "TRUE") == "TRUE"
              and r.get("SCOPE1EXPRESSION", "All") == "All" and r.get("SCOPE2EXPRESSION", "All") == "All"]
        if not rs:
            return
        r = min(rs, key=lambda r: int(r.get("PRIORITY") or 10 ** 6))        # 1 is Altium's highest priority
        v = _mm(r.get(key))
        if v:
            vals[dim] = v
            text[dim] = f"rule {r.get('NAME')!r}: {key}={r[key]}"
    put("clearance", "Clearance", "GAP")
    put("track_width", "Width", "MINLIMIT")
    put("via_diameter", "RoutingVias", "MINWIDTH")
    put("via_drill", "RoutingVias", "MINHOLEWIDTH")
    put("annular", "MinimumAnnularRing", "MINIMUMRING")
    put("hole_to_hole", "HoleToHoleClearance", "GAP")
    put("edge_clearance", "BoardOutlineClearance", "GAP")
    return dict(format="altium", values=vals, text=text, classes=[])


# ----------------------------------------------------------------------------- KiCad projects
def _kicad_pro(path):
    try:
        d = json.loads(Path(path).read_text(encoding="utf-8", errors="replace"))
    except ValueError:
        return None
    rules = ((d.get("board") or {}).get("design_settings") or {}).get("rules") or {}
    classes = (d.get("net_settings") or {}).get("classes") or []
    vals = {dim: float(rules[k]) for dim, k in _PRO_KEYS.items() if rules.get(k) is not None}
    text = {dim: f"{_PRO_KEYS[dim]}={v:g}" for dim, v in vals.items()}
    cs = [(float(c["clearance"]), c.get("name")) for c in classes if c.get("clearance") is not None]
    if cs:
        vals["clearance"] = max(min(cs)[0], float(rules.get("min_clearance") or 0))
        text["clearance"] = "net classes " + ", ".join(f"{n} {v:g}" for v, n in cs[:6])
    return dict(format="kicad", values=vals, text=text, classes=classes)


def _legacy_pro(path):
    sec, top, classes = "", {}, []
    for line in Path(path).read_text(encoding="utf-8", errors="replace").splitlines():
        if m := re.fullmatch(r"\[(.*)\]", line.strip()):
            sec = m.group(1)
            if sec.startswith("pcbnew/Netclasses/"):
                classes.append({})
        elif "=" in line:
            k, v = line.strip().split("=", 1)
            if sec.startswith("pcbnew/Netclasses/"):
                classes[-1][k] = v
            elif sec == "pcbnew":
                top[k] = v
    vals, text = {}, {}
    for dim, k in (("track_width", "MinTrackWidth"), ("via_diameter", "MinViaDiameter"), ("via_drill", "MinViaDrill"),
                   ("hole_to_hole", "MinHoleToHole"), ("edge_clearance", "CopperEdgeClearance")):
        v = _mm(top.get(k))
        if v:
            vals[dim], text[dim] = v, f"{k}={top[k]}"
    cs = [(v, c.get("Name")) for c in classes if (v := _mm(c.get("Clearance")))]
    if cs:
        vals["clearance"] = min(cs)[0]
        text["clearance"] = "net classes " + ", ".join(f"{n} {v:g}" for v, n in cs[:6])
    return dict(format="kicad5", values=vals, text=text, classes=classes) if vals else None


READERS = {".brd": _eagle, ".pcbdoc": _altium, ".kicad_pro": _kicad_pro, ".pro": _legacy_pro}


def read_source(path):
    """The rules a source design file states, or None when it is no format read here or states none."""
    p = Path(path)
    r = READERS.get(p.suffix.lower())
    out = r(p) if r else None
    if out is None:
        return None
    if "annular" not in out["values"] and {"via_diameter", "via_drill"} <= set(out["values"]):
        out["values"]["annular"] = round((out["values"]["via_diameter"] - out["values"]["via_drill"]) / 2, 5)
        out["text"]["annular"] = "half of via diameter - drill"
    return dict(out, file=p.name)
