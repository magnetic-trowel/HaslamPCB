# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""A design's own rules in a KiCad project: reading them from the source file, and writing rule changes.

`kicad-cli pcb import` writes no project, so a board imported from Eagle or Altium runs under KiCad's defaults
(0.2 mm clearance and track, 0.5 mm via, 0.5 mm copper to edge) whatever its file states. `read_source` reads what a
source states:

    .brd            Eagle XML <designrules> (md*: spacings, ms*: sizes, rl*/rv*: rings)
    .pcbdoc         Altium Rules6 stream (enabled rules of scope All/All, the highest priority of each kind)
    .kicad_pro      KiCad 6+ project
    .pro            KiCad 5 project (MinTrackWidth, ..., [pcbnew/Netclasses/*])

-> dict(format, file, values={dimension: mm}, text={dimension: what the file says}). A dimension the source does not
state is absent, never filled in. `source_changes` compares them with a project's rules and gives the rule changes that
make the project as fine as the source; `change` writes one rule change into a project (its rules:
haslam.feasibility.overrides).

Standard library only, and two copies kept equal by a test (haslam/tests/test_feasibility_mismatch.py):
haslam/src/haslam/feasibility/design_rules.py and bench/src/haslambench/design_rules.py (haslambench does not need haslam).
"""
from __future__ import annotations

import json
import re
import struct
import xml.etree.ElementTree as ET
from pathlib import Path

DIMS = ("clearance", "track_width", "via_diameter", "via_drill", "annular", "edge_clearance", "hole_clearance",
        "hole_to_hole")
_PRO_KEYS = dict(track_width="min_track_width", via_diameter="min_via_diameter", via_drill="min_through_hole_diameter",
                 annular="min_via_annular_width", edge_clearance="min_copper_edge_clearance",
                 hole_clearance="min_hole_clearance", hole_to_hole="min_hole_to_hole")
# KiCad's value of each rule where a project leaves it out (haslam.board.kicad_file.RULE_DEFAULTS; clearance: the
# Default net class's)
DEFAULTS = dict(clearance=0.2, track_width=0.2, via_diameter=0.5, via_drill=0.3, annular=0.1, edge_clearance=0.5,
                hole_clearance=0.25, hole_to_hole=0.25)
# The finest a fab builds, mm: a source rule below it is raised to it. Track and space, via (diameter, drill) per
# copper layer count: haslam.route.fab's JLCPCB profile, finest class; copper to the routed edge and hole to hole:
# docs/topics/rules/dfm-fab-limits.md
FINEST = {2: dict(track=0.10, space=0.10, via=(0.25, 0.15)), 4: dict(track=0.069, space=0.069, via=(0.20, 0.10))}
EDGE_FLOOR, HOLE_FLOOR = 0.2, 0.2
_UNIT = dict(mm=1.0, mil=0.0254, mic=0.001, inch=25.4)


def _mm(text):
    """'6mil', '0.15mm', '0.2' (Eagle: millimetres without a unit) -> mm, None when it is no length."""
    m = re.fullmatch(r"\s*([-+0-9.eE]+)\s*(mm|mil|mic|inch)?\s*", str(text or ""))
    try:
        return round(float(m.group(1)) * _UNIT[m.group(2) or "mm"], 5) if m else None
    except ValueError:
        return None


# ----------------------------------------------------------------------------- Eagle
def _eagle(path):
    try:
        root = ET.parse(path).getroot()
    except (ET.ParseError, ValueError, LookupError):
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


# ----------------------------------------------------------------------------- a project's rules and changes to them
def project_values(pro):
    """{dimension: mm} a KiCad 6+ project (dict) asks for: its board minimums, the clearance the smallest net class's
    (never under the board minimum), KiCad's defaults where it states none."""
    rules = ((pro.get("board") or {}).get("design_settings") or {}).get("rules") or {}
    out = {d: DEFAULTS[d] if rules.get(k) is None else float(rules[k]) for d, k in _PRO_KEYS.items()}
    cs = [float(c["clearance"]) for c in (pro.get("net_settings") or {}).get("classes") or [] if c.get("clearance") is not None]
    return dict(out, clearance=max(min(cs, default=DEFAULTS["clearance"]), float(rules.get("min_clearance") or 0)))


def source_changes(src, pro, layers):
    """(changes, stricter): the rule changes that give the project `pro` the finer rules the source `src` (read_source)
    states, for a board of `layers` copper layers, and the source's rules that are stricter than the project's, {dimension:
    (source, project)}. Only loosens: Eagle and Altium state several values where KiCad has one, so the stricter ones
    are facts to know, not rules to add. Minimums only: the class's track width and via (what a router lays) are not
    stated by the source and stay."""
    task, vals, text = project_values(pro), src["values"], src["text"]
    fine = FINEST[2 if layers <= 2 else 4]
    low = dict(clearance=fine["space"], track_width=fine["track"], via_diameter=fine["via"][0], via_drill=fine["via"][1],
               edge_clearance=EDGE_FLOOR, hole_to_hole=HOLE_FLOOR)
    val, why = {}, {}
    for d in DIMS:
        if d in vals and (v := round(max(vals[d], low.get(d, 0.0)), 4)) < task[d] - 1e-6:
            val[d] = v
            why[d] = f"{src['file']} states {text[d]}" + (
                f"; raised from {vals[d]:g} to the finest the fab builds" if vals[d] < low.get(d, 0.0) else "")
    out = []

    def add(rule, value, reason, **kw):
        out.append(dict(rule=rule, value=value, **kw, basis="source", reason=reason))
    if "clearance" in val:
        add("clearance", val["clearance"], why["clearance"])
    if "track_width" in val:
        add("track_width", val["track_width"], why["track_width"], scope="board")
    via = [d for d in ("via_diameter", "via_drill", "annular") if d in val]
    if via:
        D, d, ring = (val.get(k, task[k]) for k in ("via_diameter", "via_drill", "annular"))
        add("via", [round(max(D, d + 2 * ring), 4), d], "; ".join(f"{k}: {why[k]}" for k in via), scope="board")
    for d in ("edge_clearance", "hole_clearance", "hole_to_hole"):
        if d in val:
            add(d, val[d], why[d])
    return out, {d: (vals[d], task[d]) for d in DIMS if d in vals and vals[d] > task[d] + 1e-6}


APPLIED = ("clearance", "track_width", "via", "netclass_via", "microvia", "hole_clearance", "hole_to_hole",
           "edge_clearance", "dru", "facts")
RECORDED = ("stackup", "note")


def _classes(pro, scope):
    cls = (pro.get("net_settings") or {}).get("classes") or []
    if scope in (None, "", "all"):
        return cls
    if scope == "board":
        return []        # the board minimum only
    name = scope.split(":", 1)[1] if scope.startswith("netclass:") else scope
    out = [c for c in cls if c.get("name") == name]
    if not out:
        raise ValueError(f"no net class {name!r} in the project")
    return out


def _lower(obj, key, v, log):
    old = obj.get(key)
    if old is None or old > v + 1e-9:
        obj[key] = v
        log.append([key if "name" not in obj else f"{obj['name']}.{key}", old, v])


def _floor(obj, key, v, log):
    """Board minimums: lowered to v where above it (a minimum of 0 stays: it imposes nothing)."""
    old = obj.get(key)
    if old is not None and old > v + 1e-9:
        obj[key] = v
        log.append([key, old, v])


def change(pro, dru_lines, ch):
    """Apply one change to the project dict / custom-rule lines; -> [[what, before, after]] (None: recorded only)."""
    r = ch.get("rule")
    rules = pro.setdefault("board", {}).setdefault("design_settings", {}).setdefault("rules", {})
    scope = ch.get("scope", "all")
    log = []
    if r == "clearance":
        v = float(ch["value"])
        for c in _classes(pro, scope):
            _lower(c, "clearance", v, log)
        _floor(rules, "min_clearance", v, log)
    elif r == "track_width":
        v = float(ch["value"])
        for c in _classes(pro, scope):
            _lower(c, "track_width", v, log)
        _floor(rules, "min_track_width", v, log)
    elif r == "netclass_via":
        D, d = (float(x) for x in ch["value"])
        if not d < D:
            raise ValueError("a via's drill must be smaller than its diameter")
        for c in _classes(pro, scope):
            for key, v in (("via_diameter", D), ("via_drill", d)):
                if c.get(key) != v:
                    log.append([f"{c.get('name')}.{key}", c.get(key), v])
                    c[key] = v
    elif r in ("via", "microvia"):
        D, d = (float(x) for x in ch["value"])
        pre = "microvia_" if r == "microvia" else "via_"
        for c in _classes(pro, scope):
            _lower(c, pre + "diameter", D, log)
            _lower(c, pre + "drill", d, log)
        if r == "via":
            _floor(rules, "min_via_diameter", D, log)
            _floor(rules, "min_through_hole_diameter", d, log)
            _floor(rules, "min_via_annular_width", round((D - d) / 2, 6), log)
        else:
            _floor(rules, "min_microvia_diameter", D, log)
            _floor(rules, "min_microvia_drill", d, log)
    elif r == "hole_clearance":
        _floor(rules, "min_hole_clearance", float(ch["value"]), log)
    elif r == "hole_to_hole":
        _floor(rules, "min_hole_to_hole", float(ch["value"]), log)
    elif r == "edge_clearance":
        # KiCad's own default (0.5 mm) binds where the project leaves the key out
        rules.setdefault("min_copper_edge_clearance", DEFAULTS["edge_clearance"])
        _floor(rules, "min_copper_edge_clearance", float(ch["value"]), log)
    elif r == "dru":
        text = str(ch["text"]).strip()
        if not text.startswith("(rule"):
            raise ValueError("a dru change is one (rule ...) expression")
        dru_lines.append(text)
        log.append(["kicad_dru", None, text])
    elif r in RECORDED:
        return None
    else:
        raise ValueError(f"unknown rule change {r!r} (known: {', '.join(APPLIED + RECORDED)})")
    return log
