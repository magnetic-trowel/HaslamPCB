# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Build an unplaced .kicad_pcb from a haslamsynth project: KiCad's own Python does the work.

Run with KiCad's Python (pcbnew): `$HASLAM_KICAD_PYTHON sch_to_board.py OUT_DIR [BOARD_JSON]` (env.sh sets it for a
native KiCad, e.g. /usr/bin/python3; the PATH python3 may lack pcbnew), or `$HASLAM_KICAD_WRAP python3 ...` for the
container set-up. BOARD_JSON defaults to OUT_DIR/board.json, which `haslamsynth build` writes from d.board(...) and
d.place.fixed(...) (haslamsynth.boardgeom: slots and edge-strip keep-outs from a SlotBarrier, named rule areas, pours
by area). Every footprint library it loads from (the mounting holes' MountingHole too) is added to the project's
fp-lib-table, so KiCad's DRC reports no lib_footprint_issues.

OUT_DIR is a `haslamsynth build` output folder (<slug>.kicad_pro, .kicad_sch, fp-lib-table). The netlist comes from
`kicad-cli sch export netlist` on the schematic, so the board carries exactly what KiCad reads from the sheets
(the same netlist haslamsynth's round-trip gate checks). Footprints are linked to their symbols (sheet path + symbol
uuid), so KiCad's "Update PCB from Schematic" keeps working on the result.

BOARD_JSON (all lengths mm, KiCad board coordinates, y down, origin at the outline's top-left corner; edge-anchored
holes, fixed parts, seed area and keepouts are resolved by board_spec.py, and `--outline W H` overrides the outline):
  {"outline": [W, H],
   "holes": [[x, y], ...],                                  # M3 mounting holes, locked
   "fixed": {"REF": {"x":..,"y":..,"rot":..,"side":"top"}}, # placed and locked (connectors, modules); "face":
                                                            # "west" instead of rot (board_spec.py)
   "layers": 4,                                             # copper layers (default 2): F.Cu, In1.Cu, .., B.Cu
   "stackup": {...},                                        # overrides of the fab stackup (board_spec.stackup)
   "layer_types": {"In2.Cu": "signal"},                     # inner layers: default "power" when poured whole
   "zones": [{"net": "GND", "layer": "B.Cu"}, ...],         # pours: whole board, or "rect": [x0,y0,x1,y1]
   "slots": [[x0, y0, x1, y1], ...],                        # interior Edge.Cuts cut-outs (milled slots)
   "keepouts": [{"rect": [x0,y0,x1,y1], "layers": ["F.Cu","B.Cu"] or "all", "name": "...", "no": ["copper","vias"]}],
   "seed_area": [x0, y0, x1, y1]}                           # where unlocked parts start (a grid; the placer moves them)
Writes OUT_DIR/<slug>.kicad_pcb and prints a JSON summary. `--report` first prints, per fixed part, its courtyard
bbox, pad 1's position, the side its mating face points to (when the footprint shows it) and its nearest board edge,
and flags courtyards that overlap a hole's or another fixed part's (FRICTION.md #23).

`--update OUT_DIR BOARD_IN BOARD_OUT` makes the values and fields of a laid-out board the schematic's (no
geometry change; refuses when any pad's net changed).
"""
import json
import math
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import pcbnew

MM = pcbnew.FromMM


def sexpr(text):
    """Minimal s-expression reader (strings, atoms, lists)."""
    tok = re.findall(r'\(|\)|"(?:[^"\\]|\\.)*"|[^\s()]+', text)
    stack, cur = [], []
    for t in tok:
        if t == "(":
            stack.append(cur)
            cur = []
        elif t == ")":
            done, cur = cur, stack.pop()
            cur.append(done)
        else:
            cur.append(t[1:-1].replace('\\"', '"') if t.startswith('"') else t)
    return cur[0]


def find(node, key):
    return [c for c in node if isinstance(c, list) and c and c[0] == key]


def val(node, key, default=None):
    f = find(node, key)
    return f[0][1] if f and len(f[0]) > 1 else default


def fp_lib_dirs(out_dir):
    """Library nickname -> directory, from the project's fp-lib-table plus KiCad's stock libraries."""
    stock = Path(os.environ.get("KICAD10_FOOTPRINT_DIR", "/usr/share/kicad/footprints"))
    dirs = {p.stem: str(p) for p in stock.glob("*.pretty")}
    t = Path(out_dir) / "fp-lib-table"
    if t.exists():
        for lib in find(sexpr(t.read_text()), "lib"):
            env = dict(os.environ, KIPRJMOD=str(Path(out_dir).resolve()), KICAD10_FOOTPRINT_DIR=str(stock))
            uri = re.sub(r"\$\{(\w+)\}", lambda m: env.get(m.group(1), m.group(0)), val(lib, "uri"))
            dirs[val(lib, "name")] = os.path.normpath(uri)
    return dirs


def add_fp_libs(out_dir, nicknames, libs):
    """Add each library in `nicknames` that the project's fp-lib-table lacks (a stock one, e.g. MountingHole for
    the holes): KiCad's DRC flags a footprint whose library is in no table (lib_footprint_issues)."""
    t = Path(out_dir) / "fp-lib-table"
    text = t.read_text() if t.exists() else "(fp_lib_table\n  (version 7)\n)\n"
    have = {val(lib, "name") for lib in find(sexpr(text), "lib")}
    stock = Path(os.environ.get("KICAD10_FOOTPRINT_DIR", "/usr/share/kicad/footprints")).resolve()
    rows = []
    for nick in sorted(set(nicknames) - have):
        d = Path(libs[nick]).resolve()
        uri = f"${{KICAD10_FOOTPRINT_DIR}}/{d.name}" if d.parent == stock else str(d)
        rows.append(f'  (lib (name "{nick}")(type "KiCad")(uri "{uri}")(options "")(descr ""))')
    if rows:
        head, _, _ = text.rstrip().rpartition(")")
        t.write_text(head.rstrip("\n") + "\n" + "\n".join(rows) + "\n)\n")
    return rows


def netlist(out_dir, slug):
    with tempfile.TemporaryDirectory(dir=out_dir) as td:
        path = Path(td) / "net.kicad_net"
        subprocess.run(["kicad-cli", "sch", "export", "netlist", "--format", "kicadsexpr", "-o", str(path),
                        str(Path(out_dir) / f"{slug}.kicad_sch")], check=True, capture_output=True)
        return sexpr(path.read_text())


def add_rect(board, layer, x0, y0, x1, y1, width=0.1):
    for (a, b, c, d) in ((x0, y0, x1, y0), (x1, y0, x1, y1), (x1, y1, x0, y1), (x0, y1, x0, y0)):
        s = pcbnew.PCB_SHAPE(board)
        s.SetShape(pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(pcbnew.VECTOR2I(MM(a), MM(b)))
        s.SetEnd(pcbnew.VECTOR2I(MM(c), MM(d)))
        s.SetLayer(layer)
        s.SetWidth(MM(width))
        board.Add(s)


def zone(board, rect, layer_names, net=None, keepout=None, name=""):
    z = pcbnew.ZONE(board)
    ls = pcbnew.LSET()
    for ln in layer_names:
        ls.AddLayer(board.GetLayerID(ln))
    z.SetLayerSet(ls)
    x0, y0, x1, y1 = rect
    o = z.Outline()
    o.NewOutline()
    for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
        o.Append(MM(x), MM(y))
    if keepout is not None:
        z.SetIsRuleArea(True)
        z.SetDoNotAllowTracks("copper" in keepout or "tracks" in keepout)
        z.SetDoNotAllowVias("copper" in keepout or "vias" in keepout)
        z.SetDoNotAllowPads("pads" in keepout)
        z.SetDoNotAllowZoneFills("copper" in keepout or "pours" in keepout)
        z.SetDoNotAllowFootprints("footprints" in keepout)
    else:
        z.SetNet(board.FindNet(net))
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
        z.SetMinThickness(MM(0.25))
    if name:
        z.SetZoneName(name)
    board.Add(z)
    return z


sys.path.insert(0, str(Path(__file__).resolve().parent))
from board_spec import JLC_2L, JLC_4L, copper_layers, layer_types, stackup, stackup_text  # noqa: E402,F401


def write_stackup(path, spec):
    """Put the fab's stackup into the saved board (pcbnew's Python has no stackup API): haslam's field solver and
    capacitance read the copper heights and dielectric from it, and fall back to KiCad's default without one.
    board_spec.stackup: the fab default for the layer count (JLC_2L, JLC_4L), board.json "stackup" key by key on
    top. The board's (general (thickness)) becomes the stackup's total."""
    try:
        st = stackup(spec)
        block = stackup_text(st)
    except ValueError as e:
        raise SystemExit(f"stackup: {e}")
    txt = Path(path).read_text()
    if "(stackup" in txt:
        return st
    i = txt.index("\t(setup\n") + len("\t(setup\n")
    txt = txt[:i] + block + txt[i:]
    txt = re.sub(r"\(general\n\t\t\(thickness [0-9.]+\)", f"(general\n\t\t(thickness {st['thickness_mm']:g})", txt, count=1)
    Path(path).write_text(txt)
    return st


FAB_DIR = Path(__file__).resolve().parents[1] / "src" / "haslamsynth" / "fab"


def fab_profile(pro_path):
    """The fab profile named by the project's FAB_PROFILE text variable (haslamsynth writes it), or None."""
    try:
        name = json.loads(Path(pro_path).read_text()).get("text_variables", {}).get("FAB_PROFILE")
    except (OSError, ValueError):
        return None
    p = FAB_DIR / f"{name}.json" if name else None
    return json.loads(p.read_text()) if p and p.exists() else None


def _mm_box(bb):
    return [round(pcbnew.ToMM(v), 3) for v in (bb.GetLeft(), bb.GetTop(), bb.GetRight(), bb.GetBottom())]


def courtyard_box(fp):
    """The footprint's courtyard bbox (mm, board frame) on its side, or None without a courtyard."""
    if hasattr(fp, "BuildCourtyardCaches"):
        fp.BuildCourtyardCaches()
    cy = fp.GetCourtyard(pcbnew.B_CrtYd if fp.IsFlipped() else pcbnew.F_CrtYd)
    return _mm_box(cy.BBox()) if cy.OutlineCount() else None


def face_at_rot0(fp):
    """Which way the footprint's mating face points at rot 0, from its pad-to-courtyard gaps (board_spec.face_from_gaps),
    with the gaps; (None, gaps) when it does not show."""
    from board_spec import face_from_gaps
    c = pcbnew.FOOTPRINT(fp)
    if c.IsFlipped():
        c.Flip(c.GetPosition(), False)
    c.SetOrientationDegrees(0)
    c.SetPosition(pcbnew.VECTOR2I(0, 0))
    court, pads = courtyard_box(c), list(c.Pads())
    if not court or not pads:
        return None, {}
    bb = pads[0].GetBoundingBox()
    for p in pads[1:]:
        bb.Merge(p.GetBoundingBox())
    px0, py0, px1, py1 = _mm_box(bb)
    gaps = {"north": round(py0 - court[1], 3), "south": round(court[3] - py1, 3),
            "west": round(px0 - court[0], 3), "east": round(court[2] - px1, 3)}
    return face_from_gaps(gaps), gaps


def fixed_rotation(ref, fp, f):
    """A fixed part's rotation: board.json "rot", or the one that turns its mating face to "face" (top side only)."""
    from board_spec import DIRS, rot_for_face
    if "face" not in f:
        return float(f.get("rot", 0))
    if f["face"] not in DIRS:
        raise SystemExit(f"{ref}: face must be one of {', '.join(DIRS)}, not {f['face']!r}")
    if f.get("side", "top") == "bottom":
        raise SystemExit(f"{ref}: \"face\" is for top-side parts; give \"rot\" for a bottom-side part")
    f0, gaps = (f["face_at_rot0"], None) if f.get("face_at_rot0") else face_at_rot0(fp)
    if f0 is None:
        raise SystemExit(f"{ref}: cannot tell which way {fp.GetFPIDAsString()} faces from its pads and courtyard "
                         f"(pad-to-courtyard gaps at rot 0: {gaps}); give \"rot\", or \"face_at_rot0\" (the way its "
                         "mating face points at rot 0)")
    rot = rot_for_face(f0, f["face"])
    if "rot" in f and (float(f["rot"]) - rot) % 360:
        raise SystemExit(f"{ref}: rot {f['rot']} does not face {f['face']} ({fp.GetFPIDAsString()} faces {f0} at "
                         f"rot 0, so face {f['face']} is rot {rot:g}); drop one of them")
    return float(rot)


def fixed_report(board, fixed, outline):
    """Per fixed part: courtyard bbox, pad 1, rotation, the side its face points to (when the footprint shows it),
    the nearest board edge to its courtyard and the courtyards (holes, other fixed parts) its own overlaps."""
    from board_spec import facing
    W, H = outline
    fps = {fp.GetReference(): fp for fp in board.GetFootprints()}
    boxes = {r: courtyard_box(fp) for r, fp in fps.items() if r in fixed or r.startswith("H")}
    rows = []
    for ref in sorted(fixed):
        fp = fps.get(ref)
        if fp is None:
            continue
        cb = boxes.get(ref)
        pads = sorted(fp.Pads(), key=lambda p: (p.GetNumber() != "1", p.GetNumber()))
        p1 = [round(pcbnew.ToMM(pads[0].GetPosition().x), 3), round(pcbnew.ToMM(pads[0].GetPosition().y), 3)] \
            if pads else None
        f0, _ = (fixed[ref]["face_at_rot0"], None) if fixed[ref].get("face_at_rot0") else face_at_rot0(fp)
        rot = fp.GetOrientationDegrees() % 360
        row = dict(ref=ref, footprint=fp.GetFPIDAsString(), rot=round(rot, 3), courtyard=cb,
                   pad1=[pads[0].GetNumber()] + p1 if p1 else None,
                   faces=facing(f0, rot) if f0 and not fp.IsFlipped() else None)
        if cb:
            d = {"west": cb[0], "north": cb[1], "east": W - cb[2], "south": H - cb[3]}
            e = min(d, key=d.get)
            row["nearest_edge"], row["edge_gap_mm"] = e, round(d[e], 3)
            row["overlaps"] = sorted(r for r, b in boxes.items() if r != ref and b and b[0] < cb[2] and cb[0] < b[2]
                                     and b[1] < cb[3] and cb[1] < b[3])
        rows.append(row)
    return rows


def main(out_dir, board_json, outline=None, report=False):
    out_dir = Path(out_dir).resolve()
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from board_spec import resolve          # edge anchors -> absolute coordinates for this outline
    try:
        spec = resolve(json.loads(Path(board_json).read_text()), outline)
    except ValueError as e:
        raise SystemExit(f"{board_json}: {e}")
    slug = next(out_dir.glob("*.kicad_pro")).stem
    nl = netlist(out_dir, slug)
    libs = fp_lib_dirs(out_dir)
    board = pcbnew.BOARD()
    board.SetCopperLayerCount(spec["layers"])           # board.json "layers" (default 2): F.Cu, In1.Cu.., B.Cu
    lt = {"signal": pcbnew.LT_SIGNAL, "power": pcbnew.LT_POWER, "mixed": pcbnew.LT_MIXED, "jumper": pcbnew.LT_JUMPER}
    for name, typ in layer_types(spec).items():         # inner planes "power" (a whole-board zone), else "signal"
        board.SetLayerType(board.GetLayerID(name), lt[typ])

    W, H = spec["outline"]
    add_rect(board, pcbnew.Edge_Cuts, 0, 0, W, H)
    for x0, y0, x1, y1 in spec.get("slots", []):            # interior cut-outs: KiCad reads closed inner rings
        if not (0 < x0 < x1 < W and 0 < y0 < y1 < H):
            raise SystemExit(f"slot {[x0, y0, x1, y1]} is not strictly inside the {W} x {H} outline")
        add_rect(board, pcbnew.Edge_Cuts, x0, y0, x1, y1)

    fixed = spec.get("fixed", {})
    sx0, sy0, sx1, sy1 = spec.get("seed_area", [2, 2, W - 2, H - 2])
    comps = find(find(nl, "components")[0], "comp")
    fps, cursor = {}, [sx0, sy0, 0.0]
    for c in comps:
        ref, value, fpname = val(c, "ref"), val(c, "value"), val(c, "footprint")
        lib, name = fpname.split(":", 1)
        fp = pcbnew.FootprintLoad(libs[lib], name)
        if fp is None:
            raise SystemExit(f"{ref}: footprint {fpname} not found in {libs.get(lib)}")
        fp.SetFPID(pcbnew.LIB_ID(lib, name))
        fp.SetReference(ref)
        fp.SetValue(value)
        fields = {val(f, "name"): (f[2] if len(f) > 2 else "") for f in find(find(c, "fields")[0], "field")} \
            if find(c, "fields") else {}
        for k, key in (("Datasheet", "datasheet"), ("Description", "description")):
            if not fields.get(k) and val(c, key) and val(c, key) != "~":
                fields[k] = val(c, key)
        for k, v in fields.items():
            if k in ("Footprint", "Reference", "Value"):
                continue
            if k == "Datasheet":
                fp.GetField(pcbnew.FIELD_T_DATASHEET).SetText(v)
            elif k == "Description":
                fp.GetField(pcbnew.FIELD_T_DESCRIPTION).SetText(v)
            elif v:
                fp.SetField(k, v)
                fp.GetField(k).SetVisible(False)
        sheet = find(c, "sheetpath")[0]
        tstamps = val(sheet, "tstamps")                       # "/<uuid>/" path of sheet uuids
        sym = val(c, "tstamps")
        fp.SetPath(pcbnew.KIID_PATH(f"{tstamps}{sym}"))
        props = {val(p, "name"): val(p, "value") for p in find(c, "property")}
        if "dnp" in props:
            fp.SetDNP(True)
        if "exclude_from_bom" in props:
            fp.SetExcludedFromBOM(True)
        board.Add(fp)
        fps[ref] = fp
        if ref in fixed:
            f = fixed[ref]
            rot = fixed_rotation(ref, fp, f)
            if f.get("side", "top") == "bottom":
                fp.Flip(fp.GetPosition(), False)
            fp.SetOrientationDegrees(rot)
            fp.SetPosition(pcbnew.VECTOR2I(MM(f["x"]), MM(f["y"])))
            fp.SetLocked(True)
        else:                                                   # seed grid, row by row
            bb = fp.GetBoundingBox(False)
            w, h = pcbnew.ToMM(bb.GetWidth()), pcbnew.ToMM(bb.GetHeight())
            if cursor[0] + w > sx1:
                cursor = [sx0, cursor[1] + cursor[2] + 0.5, 0.0]
            fp.SetPosition(pcbnew.VECTOR2I(MM(cursor[0] + w / 2), MM(cursor[1] + h / 2)))
            cursor[0] += w + 0.5
            cursor[2] = max(cursor[2], h)

    # nets
    nets = {}
    for n in find(find(nl, "nets")[0], "net"):
        name = val(n, "name")
        ni = pcbnew.NETINFO_ITEM(board, name)
        board.Add(ni)
        nets[name] = ni
        for node in find(n, "node"):
            ref, pin = val(node, "ref"), val(node, "pin")
            hit = [p for p in fps[ref].Pads() if p.GetNumber() == pin]
            if not hit:
                raise SystemExit(f"{ref}: no pad {pin} for net {name}")
            for p in hit:
                p.SetNet(ni)
                if val(node, "pinfunction"):
                    p.SetPinFunction(val(node, "pinfunction"))
                if val(node, "pintype"):
                    p.SetPinType(val(node, "pintype"))

    for i, (x, y) in enumerate(spec.get("holes", [])):
        fp = pcbnew.FootprintLoad(libs["MountingHole"], "MountingHole_3.2mm_M3")
        fp.SetReference(f"H{i + 1}")
        fp.SetValue("MountingHole")
        fp.SetFPID(pcbnew.LIB_ID("MountingHole", "MountingHole_3.2mm_M3"))
        fp.SetBoardOnly(True)                                  # not in the schematic: no parity error
        fp.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y)))
        fp.SetLocked(True)
        board.Add(fp)

    for z in spec.get("zones", []):
        zone(board, z.get("rect", [0, 0, W, H]), [z["layer"]], net=z["net"], name=z.get("name", ""))
    for k in spec.get("keepouts", []):
        zone(board, k["rect"], k["layers"], keepout=set(k.get("no", ["copper"])), name=k.get("name", ""))

    # fab limits that live in the board file, not the project (haslamsynth/fab/<FAB_PROFILE>.json "board_file")
    prof = fab_profile(out_dir / f"{slug}.kicad_pro")
    if prof:
        bf = {k: v[0] for k, v in prof.get("board_file", {}).items()}
        if "solder_mask_min_width" in bf:
            board.GetDesignSettings().m_SolderMaskMinWidth = pcbnew.FromMM(bf["solder_mask_min_width"])
    # every footprint library the board loads from (the holes' MountingHole too, which the schematic does not
    # name) goes into the project's fp-lib-table: no lib_footprint_issues in KiCad's DRC (obd-solar FRICTION.md #48)
    add_fp_libs(out_dir, {str(fp.GetFPID().GetLibNickname()) for fp in board.GetFootprints()}, libs)
    path = out_dir / f"{slug}.kicad_pcb"
    # The project already contains generated fab limits and intent variables.
    if not pcbnew.SaveBoard(str(path), board, True):
        raise OSError(f"KiCad failed to save {path}")
    st = write_stackup(path, spec)
    summ = {"board": str(path), "footprints": len(fps), "nets": len(nets), "stackup": st["source"],
            "layers": copper_layers(spec["layers"]), "thickness_mm": st["thickness_mm"],
            "fixed": sorted(fixed), "holes": len(spec.get("holes", []))}
    if report:                                 # what each fixed part's rot did (FRICTION.md #23)
        summ["fixed_report"] = rows = fixed_report(board, fixed, (W, H))
        for r in rows:
            print(f"{r['ref']:6} rot {r['rot']:g}: courtyard {r['courtyard']}, pad {r['pad1'][0] if r['pad1'] else '-'} "
                  f"at {r['pad1'][1:] if r['pad1'] else '-'}, faces {r['faces'] or '? (footprint does not show it)'}, "
                  f"nearest edge {r.get('nearest_edge')} {r.get('edge_gap_mm')} mm"
                  + (f", OVERLAPS {', '.join(r['overlaps'])}" if r.get("overlaps") else ""))
    print(json.dumps(summ))


def _fields(c):
    fields = {val(f, "name"): (f[2] if len(f) > 2 else "") for f in find(find(c, "fields")[0], "field")} \
        if find(c, "fields") else {}
    for k, key in (("Datasheet", "datasheet"), ("Description", "description")):
        if not fields.get(k) and val(c, key) and val(c, key) != "~":
            fields[k] = val(c, key)
    return fields


# fields KiCad itself or its footprint library gives every part
NOT_ORDERED = ("Footprint", "Reference", "Value", "Datasheet", "Description", "KiLib_Generator")


def order_data(out_dir, slug=None, nl=None):
    """{ref: {fields: {name: text}, dnp, no_bom}} the schematic states: what decides which part is bought and placed.
    Empty fields are left out."""
    nl = nl or netlist(out_dir, slug or next(Path(out_dir).glob("*.kicad_pro")).stem)
    out = {}
    for c in find(find(nl, "components")[0], "comp"):
        props = {val(p, "name") for p in find(c, "property")}
        out[val(c, "ref")] = dict(fields={k: v for k, v in _fields(c).items() if v and k not in NOT_ORDERED},
                                  dnp="dnp" in props, no_bom="exclude_from_bom" in props)
    return out


def board_order_data(fp):
    """The same of a footprint on a board."""
    return dict(fields={f.GetName(): f.GetText() for f in fp.GetFields() if f.GetText() and f.GetName() not in NOT_ORDERED},
                dnp=bool(fp.IsDNP()), no_bom=bool(fp.IsExcludedFromBOM()))


def update(out_dir, board_in, board_out):
    """Make the values, fields (LCSC, MPN, ...), DNP and not-in-BOM marks of an already laid-out board the schematic's,
    as KiCad's "Update PCB from Schematic" does for text: no part moves and no copper changes. A field the schematic no
    longer has is cleared: a part number removed because it was wrong was ordered all the same. Refuses (exit 2) when any
    pad's net differs from the schematic's: a changed netlist needs a new layout."""
    out_dir = Path(out_dir).resolve()
    slug = next(out_dir.glob("*.kicad_pro")).stem
    nl = netlist(out_dir, slug)
    board = pcbnew.LoadBoard(str(board_in))
    fps = {fp.GetReference(): fp for fp in board.GetFootprints()}
    want = {}
    for n in find(find(nl, "nets")[0], "net"):
        for node in find(n, "node"):
            want[(val(node, "ref"), val(node, "pin"))] = val(n, "name")
    bad = []
    for (ref, pin), net in want.items():
        fp = fps.get(ref)
        got = [p.GetNetname() for p in fp.Pads() if p.GetNumber() == pin] if fp else []
        if not got or any(g != net for g in got):
            bad.append(f"{ref}.{pin}: board {got or 'missing'}, schematic {net}")
    if bad:
        print(json.dumps({"error": "netlist changed: lay the board out again", "pads": bad[:20]}))
        return 2
    changed = []
    order = order_data(out_dir, slug, nl)
    for c in find(find(nl, "components")[0], "comp"):
        ref = val(c, "ref")
        fp = fps.get(ref)
        if fp is None:
            continue
        if fp.GetValue() != val(c, "value"):
            changed.append(f"{ref}.Value")
            fp.SetValue(val(c, "value"))
        for k, v in _fields(c).items():
            if k in ("Footprint", "Reference", "Value") or not v:
                continue
            if k == "Datasheet":
                fld = fp.GetField(pcbnew.FIELD_T_DATASHEET)
            elif k == "Description":
                fld = fp.GetField(pcbnew.FIELD_T_DESCRIPTION)
            else:
                fld = fp.GetField(k)
            if fld is None:
                fp.SetField(k, v)
                fp.GetField(k).SetVisible(False)
                changed.append(f"{ref}.{k}")
            elif fld.GetText() != v:
                fld.SetText(v)
                changed.append(f"{ref}.{k}")
        want, have = order[ref], board_order_data(fp)
        for k in sorted(set(have["fields"]) - set(want["fields"])):
            fp.GetField(k).SetText("")
            changed.append(f"{ref}.{k} (cleared)")
        if have["dnp"] != want["dnp"]:
            fp.SetDNP(want["dnp"])
            changed.append(f"{ref} DNP")
        if have["no_bom"] != want["no_bom"]:
            fp.SetExcludedFromBOM(want["no_bom"])
            changed.append(f"{ref} not in BOM")
    # The project already contains generated fab limits and intent variables.
    if not pcbnew.SaveBoard(str(board_out), board, True):
        raise OSError(f"KiCad failed to save {board_out}")
    print(json.dumps({"board": str(board_out), "changed": len(changed), "fields": changed[:40]}))
    return 0


if __name__ == "__main__":
    if sys.argv[1] == "--update":                    # --update OUT_DIR BOARD_IN BOARD_OUT
        sys.exit(update(sys.argv[2], sys.argv[3], sys.argv[4]))
    ol = None
    args = list(sys.argv[1:])
    if "--outline" in args:                          # --outline W H: the size search's override of board.json
        i = args.index("--outline")
        ol = (float(args[i + 1]), float(args[i + 2]))
        del args[i:i + 3]
    report = "--report" in args
    args = [x for x in args if x != "--report"]
    main(args[0], args[1] if len(args) > 1 else Path(args[0]) / "board.json", ol, report=report)
