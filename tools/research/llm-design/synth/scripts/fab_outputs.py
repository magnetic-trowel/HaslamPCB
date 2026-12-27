# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fabrication outputs of a routed board for JLCPCB (docs/topics/workflow/brief-to-board.md, S10/G12).

    python fab_outputs.py ROUTED.kicad_pcb OUTDIR [--allow-open] [--no-silk] [--no-review] [--no-render]
                          [--render-quality high]

KiCad's Python: HASLAM_KICAD_PYTHON, else $HASLAM_KICAD_WRAP python3 (as preflight.py); kicad-cli: HASLAM_KICAD_CLI,
else $HASLAM_KICAD_WRAP kicad-cli. The board's .kicad_pro/.kicad_dru (and the project's fp-lib-table) beside it.
0. Silkscreen (--no-silk skips): silk_refs.py moves each reference designator to a free spot beside its part
   (or to F.Fab when there is none); its report goes into fab-report.json "silk".
1. Copies the board, refills its zones with KiCad (router outputs store no fills) and saves it as OUTDIR/<stem>.kicad_pcb.
2. Review images OUTDIR/review-top.png, review-bottom.png (review_render.py: pads, tracks, courtyards, references,
   pours outlined), written for every board, also one that fails the gate (--no-review skips them).
3. Gate: KiCad DRC on the filled board: 0 errors and 0 unconnected items, else no outputs (--allow-open: write
   them anyway, for a review copy; the report says so). Silkscreen DRC items (silk_overlap, silk_over_copper,
   silk_edge_clearance, ...) are warnings, counted in "silk" and listed in "gate_warnings": JLC clips silk on
   pads, so the board builds, but its assembly drawing is unreadable.
4. Gerbers (every copper layer the board has, mask, paste, silk, Edge.Cuts) and Excellon drill files, zipped:
   OUTDIR/<stem>-gerbers.zip. Second gate, on the zip as written (package_problems): one file per copper layer, in
   order, with content where the board has copper there, both masks, paste where the board has paste, the outline, and
   as many plated and non-plated holes as the board; else no outputs. "layers" in the report is the layer order,
   "order" the figures JLC's order form asks for (layer count, thickness, copper weights) and the stackup.
5. OUTDIR/<stem>-cpl.csv (Designator, Mid X, Mid Y, Layer, Rotation), SMD and through-hole parts; DNP, board-only,
   "exclude from position files" parts and those left out of the BOM (6) are not placed. The format is the one
   JLCPCB documents for KiCad (jlcpcb.com/help/article/how-to-generate-the-bom-and-centroid-file-from-kicad: KiCad's
   position file, mm, both sides in one file, columns renamed) and the coordinates follow its recommended plugin,
   bennymeg/Fabrication-Toolkit (plugins/process.py): KiCad's board origin with Y negated (Y up, so Y is negative
   on a board drawn below the origin), the same frame as the Gerbers written here (no auxiliary origin on either);
   X is not negated on the bottom. The position is the footprint origin of an SMD part and the centre of the pads
   of a through-hole part. Rotation: KiCad's on the top; 180 - KiCad's on the bottom (JLC reads rotations as seen
   from above); then the per-footprint correction of haslamsynth/fab/jlc_cpl_rotations.csv (that plugin's table,
   first matching regex on the footprint name), after the cited rows of jlc_cpl_rotations_extra.csv (beside this
   script). JLC's zero orientation is the part's orientation in its tape, so jlc_tape_quadrants.csv (pin-1 quadrant per
   package, from manufacturers' tape tables) tells which corrections have evidence: SOT-23 is 180, not the -90 of
   JLCKicadTools' table; a QFN has no single value (its quadrant depends on the part). The report lists every corrected
   part, and in `check_in_jlc_preview`, each with its `why`, the parts to look at in JLC's placement preview: a
   correction the quadrants do not confirm or that differs from the plugin's, and a polarised part (3+ pads, diodes, LEDs, electrolytics) with none.
6. OUTDIR/<stem>-bom.csv (Comment, Designator, Footprint, LCSC Part #) grouped by value, footprint and LCSC
   number, from the footprints' fields; parts marked DNP, excluded from the BOM, board-only, or with an
   "Assembly" field saying they are not JLC's (a plug-in module) are left out and listed in the report.
7. OUTDIR/fab-report.json: DRC summary, file list, BOM lines without an LCSC number, parts left out, the CPL
   corrections and parts to check, the unique LCSC numbers that are extended parts (each one a JLC setup fee
   per order) or carry no JLC field, and `tombstone_risk`: small two-terminal parts with asymmetric pad copper
   (tombstone_check.py, OUTDIR/tombstone.json; reported, not gated here).
8. Review renders (--no-render skips): render.sh writes OUTDIR/<stem>-{top,bottom,iso}.png with KiCad's 3D
   renderer (basic quality; bare pads unless KiCad's 3D models, kicad-packages3d, are installed).
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import re
import shlex
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROT_TABLE = HERE.parent / "src" / "haslamsynth" / "fab" / "jlc_cpl_rotations.csv"
TAPE_TABLE = HERE / "jlc_tape_quadrants.csv"             # pin-1 quadrant in the tape per package, with sources
ROT_EXTRA = HERE / "jlc_cpl_rotations_extra.csv"         # cited rows the upstream table lacks, matched first
OTHER_LAYERS = ["F.Paste", "B.Paste", "F.Silkscreen", "B.Silkscreen", "F.Mask", "B.Mask", "Edge.Cuts"]
REFILL = r'''
import sys, pcbnew
b = pcbnew.LoadBoard(sys.argv[1])
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
pcbnew.SaveBoard(sys.argv[2], b)
rows = []
for fp in b.GetFootprints():
    f = {fld.GetName(): fld.GetText() for fld in fp.GetFields()}
    pads = list(fp.Pads())
    pos = fp.GetPosition()
    # centre of the pads' box in the footprint's own frame, turned back by its rotation (exact at any angle)
    c = pcbnew.FOOTPRINT(fp)
    c.SetOrientationDegrees(0)
    c.SetPosition(pcbnew.VECTOR2I(0, 0))
    cx = cy = 0
    if pads:
        bb = list(c.Pads())[0].GetBoundingBox()
        for p in c.Pads():
            bb.Merge(p.GetBoundingBox())
        cx, cy = bb.GetCenter().x, bb.GetCenter().y
    import math
    a = math.radians(fp.GetOrientationDegrees())
    attrs = fp.GetAttributes()
    rows.append(dict(ref=fp.GetReference(), value=fp.GetValue(), fpid=fp.GetFPIDAsString(),
                     dnp=bool(fp.IsDNP()), no_bom=bool(fp.IsExcludedFromBOM()), board_only=bool(fp.IsBoardOnly()),
                     no_pos=bool(attrs & pcbnew.FP_EXCLUDE_FROM_POS_FILES), smd=bool(attrs & pcbnew.FP_SMD),
                     x=pcbnew.ToMM(pos.x), y=pcbnew.ToMM(pos.y), rot=fp.GetOrientationDegrees(),
                     bottom=bool(fp.IsFlipped()), npads=len([p for p in pads if p.GetNumber()]),
                     pcx=pcbnew.ToMM(pos.x + cx * math.cos(a) + cy * math.sin(a)),
                     pcy=pcbnew.ToMM(pos.y - cx * math.sin(a) + cy * math.cos(a)),
                     lcsc=f.get("LCSC", ""), jlc=f.get("JLC", ""), assembly=f.get("Assembly", "")))
import json
print("FPJSON " + json.dumps(rows))
# what the fab package must contain (package_problems): the copper layers top to bottom with the copper on each, the
# pads that open mask and paste per side, the holes
pads = [p for fp in b.GetFootprints() for p in fp.Pads()]
copper = []
for layer in b.GetEnabledLayers().CuStack():
    tracks = sum(1 for t in b.GetTracks() if t.Type() != pcbnew.PCB_VIA_T and t.IsOnLayer(layer))
    zones = sum(1 for z in b.Zones() if not z.GetIsRuleArea() and z.IsOnLayer(layer)
                and z.GetFilledPolysList(layer).OutlineCount())
    lands = sum(1 for p in pads if p.IsOnLayer(layer) and p.FlashLayer(layer))
    copper.append(dict(layer=pcbnew.BOARD.GetStandardLayerName(layer), tracks=tracks, zones=zones, pads=lands))
holes = [p for p in pads if p.GetDrillSizeX() > 0]
vias = [t for t in b.GetTracks() if t.Type() == pcbnew.PCB_VIA_T]
on = lambda layer: sum(1 for p in pads if p.IsOnLayer(layer))
print("BOARDJSON " + json.dumps(dict(
    copper=copper, plated=len(vias) + sum(1 for p in holes if p.GetAttribute() != pcbnew.PAD_ATTRIB_NPTH),
    nonplated=sum(1 for p in holes if p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH),
    mask=dict(Top=on(pcbnew.F_Mask), Bot=on(pcbnew.B_Mask)),
    paste=dict(Top=on(pcbnew.F_Paste), Bot=on(pcbnew.B_Paste)))))
'''


def kicad_python():
    """KiCad's Python as preflight.py finds it: HASLAM_KICAD_PYTHON, else $HASLAM_KICAD_WRAP python3."""
    if os.environ.get("HASLAM_KICAD_PYTHON"):
        return shlex.split(os.environ["HASLAM_KICAD_PYTHON"])
    return shlex.split(os.environ.get("HASLAM_KICAD_WRAP", "")) + ["python3"]


def kicad_cli():
    if os.environ.get("HASLAM_KICAD_CLI"):
        return shlex.split(os.environ["HASLAM_KICAD_CLI"])
    return shlex.split(os.environ.get("HASLAM_KICAD_WRAP", "")) + ["kicad-cli"]


def tool(args, timeout=1800):
    """Run kicad-cli (args[0] == "kicad-cli") or KiCad's Python (args[0] == "python3")."""
    head = {"kicad-cli": kicad_cli, "python3": kicad_python}[args[0]]()
    return subprocess.run(head + args[1:], capture_output=True, text=True, timeout=timeout)


# ------------------------------------------------------------------------------------------------ fab package
FUNCTION = re.compile(r"TF\.FileFunction,([^*\r\n]+)")
DRAWS = re.compile(r"D0?[13]\*")                                      # Gerber: a draw/region edge or a flash
HIT = re.compile(r"^(?:X-?[\d.]+)?(?:Y-?[\d.]+)?(?:G85.*)?$|^G00[XY]")   # Excellon: a hole, a slot, a routed slot


def read_package(path):
    """[{name, function: [fields], objects}] of a fab zip, from each file's own X2 attributes (not its name, which
    follows the board's layer names): objects = draws and flashes of a Gerber, holes of a drill file. Files that
    state no function (the .gbrjob) are left out."""
    out = []
    with zipfile.ZipFile(path) as zf:
        for name in sorted(zf.namelist()):
            text = zf.read(name).decode("utf-8", "replace")
            m = FUNCTION.search(text)
            if not m:
                continue
            drill = text.lstrip().startswith("M48")
            n = sum(1 for ln in text.splitlines() if ln and HIT.match(ln)) if drill else len(DRAWS.findall(text))
            out.append(dict(name=name, function=m.group(1).split(","), objects=n))
    return out


def package_problems(files, board):
    """(layer order [{order, layer, file, objects}], [problems]) of read_package's files against the board (REFILL's
    BOARDJSON). Before, the export named F.Cu and B.Cu only, and a 4-layer board's zip went out without its inner
    layers and with no message."""
    bad, order = [], []
    cu = board["copper"]
    by = {}
    for f in files:
        by.setdefault(f["function"][0], []).append(f)
    copper = {}
    for f in by.get("Copper", []):
        copper.setdefault(f["function"][1], []).append(f)              # Copper,L2,Inr
    for i, c in enumerate(cu, 1):
        side = "Top" if i == 1 else "Bot" if i == len(cu) else "Inr"
        got = copper.pop(f"L{i}", [])
        if len(got) != 1:
            bad.append(f"copper layer {i} of {len(cu)} ({c['layer']}): " + (
                f"{len(got)} files claim it ({', '.join(g['name'] for g in got)})" if got else "no Gerber file"))
            continue
        f = got[0]
        order.append(dict(order=i, layer=c["layer"], file=f["name"], objects=f["objects"]))
        if f["function"][2:3] != [side]:
            bad.append(f"{f['name']}: says {','.join(f['function'])}, but {c['layer']} is layer {i} of {len(cu)} ({side})")
        if not f["objects"] and c["tracks"] + c["zones"] + c["pads"]:
            bad.append(f"{f['name']}: empty, but the board has {c['tracks']} tracks, {c['zones']} pours and "
                       f"{c['pads']} pads on {c['layer']}")
    bad += [f"{g['name']}: copper {k} is not a layer of this {len(cu)}-layer board" for k, v in copper.items() for g in v]
    for what, func, need in (("solder mask", "Soldermask", board["mask"]), ("paste", "Paste", board["paste"])):
        for side, pads in need.items():
            got = [f for f in by.get(func, []) if f["function"][1] == side]
            if len(got) != 1:
                bad.append(f"{what} {side}: {len(got)} files")
            elif pads and not got[0]["objects"]:
                bad.append(f"{got[0]['name']}: empty, but {pads} pads have {what} on that side")
    edge = by.get("Profile", [])
    if len(edge) != 1 or not edge[0]["objects"]:
        bad.append("board outline (Edge.Cuts): " + ("empty" if len(edge) == 1 else f"{len(edge)} files"))
    for func, key in (("Plated", "plated"), ("NonPlated", "nonplated")):
        n = sum(f["objects"] for f in by.get(func, []))
        if n != board[key]:
            bad.append(f"drill: {n} {key} holes in the files, {board[key]} on the board")
        for f in by.get(func, []):
            if f["function"][1:3] != ["1", str(len(cu))] and func == "NonPlated":
                bad.append(f"{f['name']}: spans layers {'-'.join(f['function'][1:3])} of a {len(cu)}-layer board")
    return order, bad


def order_figures(job, copper):
    """(what JLC's order form asks for, [warnings]) from KiCad's Gerber job file: layer count, finished thickness,
    outer and inner copper weight, and the stackup top to bottom (the board file's, written by sch_to_board.py)."""
    spec = job.get("GeneralSpecs") or {}
    stack = [dict(type=s.get("Type"), name=s.get("Name"), mm=s.get("Thickness"), material=s.get("Material"))
             for s in job.get("MaterialStackup") or []]
    cu = [s["mm"] for s in stack if s["type"] == "Copper" and s["mm"]]
    oz = lambda mm: round(2 * mm / 0.035) / 2                         # 1 oz/ft2 is 35 um; fabs sell half ounces
    out = dict(layers=len(copper), thickness_mm=spec.get("BoardThickness"),
               outer_copper_oz=oz(cu[0]) if cu else None, inner_copper_oz=oz(cu[1]) if len(cu) > 2 else None,
               stackup=stack)
    warn = []
    if spec.get("LayerNumber") != len(copper):
        warn.append(f"the job file says {spec.get('LayerNumber')} layers, the board has {len(copper)}")
    if len(cu) != len(copper):
        warn.append(f"the board file states no stackup for its {len(copper)} copper layers: the thicknesses to order "
                    "are KiCad's defaults, not a choice")
    return out, warn


# ------------------------------------------------------------------------------------------------ CPL
def load_rotations(path=ROT_TABLE):
    """[(compiled regex, pattern, rotation, dx, dy)] in file order (first match wins)."""
    rows = []
    lines = [ln for ln in Path(path).read_text().splitlines() if ln.strip() and not ln.startswith("#")]
    for r in csv.reader(lines[1:]):
        r = [x.strip() for x in r]
        rows.append((re.compile(r[0]), r[0], float(r[1] or 0), float(r[2] or 0) if len(r) > 2 else 0.0,
                     float(r[3] or 0) if len(r) > 3 else 0.0))
    return rows


def match_rotation(fpid, table):
    """The first table row whose regex is found in the footprint name (the library nickname is matched only when
    the pattern names one with ':', then against the whole id; else the library name is tried last), as the
    Fabrication Toolkit does; None without one."""
    lib, _, name = fpid.rpartition(":")
    for row in table:
        if re.search(row[0], fpid if ":" in row[1] else name):
            return row
    for row in table if lib else []:
        if ":" not in row[1] and re.search(row[0], lib):
            return row
    return None


# Correction for a footprint with pin 1 top left at 0 degrees, per EIA-481 pin-1 quadrant of its tape. JLC's zero
# is the tape with its sprocket holes on the left, a quarter turn anticlockwise from EIA-481's view, so pin 1 of a Q2
# part is top left as KiCad draws it. That turn is fixed by SOIC (Q1, 270) and SOT-223, SOT-89 (Q3, 180), on which
# every public table agrees.
QUADRANT_CORRECTION = {"Q1": 270.0, "Q2": 0.0, "Q3": 180.0, "Q4": 90.0}


def load_quadrants(path=TAPE_TABLE):
    """[(compiled regex, {quadrant: ...}, source)] in file order (first match wins)."""
    lines = [ln for ln in Path(path).read_text().splitlines() if ln.strip() and not ln.startswith("#")]
    return [(re.compile(r[0]), tuple(r[1].split()), r[2]) for r in csv.reader(lines[1:])]


def rotation_doubt(fpid, correction, quadrants, plugin=None):
    """Why a CPL rotation needs a look in JLC's placement preview, or None when the package's tape quadrant confirms the
    correction (None: no correction was applied) and the plugin's own table (its rows, `plugin`) does not say otherwise."""
    name = fpid.rpartition(":")[2]
    row = next((r for r in quadrants if r[0].search(name)), None)
    if row is None:
        return "no correction known for this package" if correction is None else "correction from the plugin's table only"
    _, quads, src = row
    if len(quads) > 1:
        return f"tape orientation differs between parts of this package ({', '.join(quads)}: {src})"
    if QUADRANT_CORRECTION[quads[0]] != (correction or 0.0) % 360:
        return f"{correction or 0:g} applied, but tape quadrant {quads[0]} would be {QUADRANT_CORRECTION[quads[0]]:g} ({src})"
    theirs = match_rotation(fpid, plugin or [])
    if theirs and theirs[2] % 360 != (correction or 0.0) % 360:
        return f"{correction or 0:g} from tape quadrant {quads[0]} ({src}), where the plugin's table has {theirs[2]:g}"
    return None


POLAR_REF = re.compile(r"^(D|LED|BT|Q|U|IC|VR|ZD)\d", re.I)
POLAR_FP = re.compile(r"CP_|C_Elec|Elec|Tantal|LED|Diode|^D_|SOD|SMA|SMB|SMC|MELF", re.I)


def polarised(ref, fpid, npads):
    """Placement is orientation-sensitive: 3+ pads, or a diode, LED, battery, electrolytic or tantalum part."""
    name = fpid.rpartition(":")[2]
    return npads >= 3 or bool(POLAR_REF.match(ref)) or bool(POLAR_FP.search(name))


def cpl_row(f, table):
    """(Designator, Mid X, Mid Y, Layer, Rotation, record) of one footprint record (fab_outputs' REFILL rows)."""
    x, y = (f["x"], f["y"]) if f.get("smd", True) else (f["pcx"], f["pcy"])
    mid_x, mid_y = x, -y
    rot = (180.0 - f["rot"]) if f["bottom"] else f["rot"]
    m = match_rotation(f["fpid"], table)
    rec = dict(ref=f["ref"], footprint=f["fpid"], kicad_rot=round(f["rot"] % 360, 4), side="bottom" if f["bottom"] else "top")
    if m:
        _, pat, corr, dx, dy = m
        if dx or dy:                               # the table's offset is in the footprint's frame
            a = math.radians(f["rot"])
            if f["bottom"]:
                dx, dy = dx * math.cos(a) + dy * math.sin(a), dx * math.sin(a) - dy * math.cos(a)
            else:
                dx, dy = dx * math.cos(a) - dy * math.sin(a), dx * math.sin(a) + dy * math.cos(a)
            mid_x, mid_y = mid_x + dx, mid_y + dy
        rot += corr
        rec.update(pattern=pat, correction=corr, offset=[dx, dy])
    rot %= 360.0
    rec["cpl_rot"] = round(rot, 4)
    return (f["ref"], f"{mid_x:.4f}mm", f"{mid_y:.4f}mm", "Bottom" if f["bottom"] else "Top", f"{round(rot, 4):g}",
            rec, m is not None)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("board")
    ap.add_argument("outdir")
    ap.add_argument("--allow-open", action="store_true", help="write the outputs even when the DRC gate fails")
    ap.add_argument("--no-silk", action="store_true", help="keep the references where they are (no silk_refs.py)")
    ap.add_argument("--no-review", action="store_true", help="no review-top.png / review-bottom.png")
    ap.add_argument("--no-render", action="store_true", help="no KiCad 3D review renders (render.sh)")
    ap.add_argument("--render-quality", default="basic", choices=("basic", "high"))
    a = ap.parse_args(argv)
    src = Path(a.board).resolve()
    out = Path(a.outdir).resolve()
    out.mkdir(parents=True, exist_ok=True)
    stem = src.stem
    pcb = out / f"{stem}.kicad_pcb"
    for ext in (".kicad_pro", ".kicad_dru"):
        if src.with_suffix(ext).exists():
            (out / f"{stem}{ext}").write_bytes(src.with_suffix(ext).read_bytes())
    for name in ("fp-lib-table", "sym-lib-table"):        # the project's libraries: no lib_footprint_issues
        if (src.parent / name).exists() and src.parent != out:
            (out / name).write_bytes((src.parent / name).read_bytes())
    # an earlier run's outputs must not outlive this one's verdict, nor its Gerbers get into this zip
    shutil.rmtree(out / "gerbers", ignore_errors=True)
    for name in ("gerbers.zip", "cpl.csv", "bom.csv"):
        (out / f"{stem}-{name}").unlink(missing_ok=True)
    silk, base = None, src
    if not a.no_silk:
        sj = out / "silk.json"
        r = tool(["python3", str(HERE / "silk_refs.py"), str(src), str(pcb), "--json", str(sj)])
        if r.returncode != 0 or not sj.exists():
            print(r.stdout[-2000:], r.stderr[-2000:], file=sys.stderr)
            raise SystemExit("silk_refs.py failed (--no-silk skips it)")
        silk, base = json.loads(sj.read_text()), pcb
        sj.unlink()
        print(f"silk: {silk['silk']} references placed on silk, {len(silk['to_fab'])} moved to Fab")
    script = out / "refill.py"
    script.write_text(REFILL)
    r = tool(["python3", str(script), str(base), str(pcb)])
    script.unlink()
    data = {k: json.loads(v) for k, _, v in (ln.partition(" ") for ln in r.stdout.splitlines()) if k in (
        "FPJSON", "BOARDJSON")}
    if r.returncode != 0 or len(data) != 2:
        print(r.stdout[-2000:], r.stderr[-2000:], file=sys.stderr)
        raise SystemExit("zone refill failed")
    fps, facts = data["FPJSON"], data["BOARDJSON"]
    rep = dict(board=str(src), filled=str(pcb))
    if not a.no_review:
        sys.path.insert(0, str(HERE))
        from review_render import render
        try:
            rep["review"] = [str(p) for p in render(pcb, out)]
        except Exception as e:  # noqa: BLE001 - a review image never blocks the fab files
            rep["review_error"] = f"{type(e).__name__}: {e}"
            print(f"review images failed: {rep['review_error']}", file=sys.stderr)
    # tombstoning risk (FRICTION.md #68): a warning in the report, not a gate (pipeline.py's warnings stage gates it)
    tsj = out / "tombstone.json"
    tool(["python3", str(HERE / "tombstone_check.py"), str(pcb), "--json", str(tsj)])
    if tsj.exists():
        ts = json.loads(tsj.read_text())
        rep["tombstone_risk"] = [f"{w['ref']} ({w['size']}): {w['why']}" for w in ts["warnings"]]
        print(f"tombstone check: {len(ts['warnings'])} of {ts['checked']} small two-terminal parts with asymmetric "
              f"pad copper" + (f" ({', '.join(w['ref'] for w in ts['warnings'][:12])})" if ts["warnings"] else ""))
    drc = out / "drc.json"
    # --severity-all: the silk warnings are counted below, and unconnected items a project made warnings still listed
    tool(["kicad-cli", "pcb", "drc", "--all-track-errors", "--format", "json", "--severity-all", "-o", str(drc), str(pcb)])
    d = json.loads(drc.read_text())
    errs = [v for v in d.get("violations") or [] if v.get("severity") == "error"]
    opens = d.get("unconnected_items") or []
    by = {}
    for v in errs:
        by[v["type"]] = by.get(v["type"], 0) + 1
    rep["drc"] = dict(errors=len(errs), by_type=by, unconnected=len(opens))
    sby = {}
    for v in d.get("violations") or []:
        if v["type"].startswith("silk"):
            sby[v["type"]] = sby.get(v["type"], 0) + 1
    rep["silk"] = dict(drc_items=sum(sby.values()), by_type=sby,
                       placed_by="silk_refs.py" if silk is not None else "unchanged (--no-silk)",
                       refs_on_silk=(silk or {}).get("silk"), refs_to_fab=(silk or {}).get("to_fab"),
                       refs_below_jlc_min_height=(silk or {}).get("below_jlc_min_height"))
    rep["gate_warnings"] = [f"silkscreen: {sum(sby.values())} DRC items {sby}: references overlap or are clipped "
                            "(run without --no-silk, or move them in KiCad)"] if sby else []
    ok = not errs and not opens
    rep["gate"] = "pass" if ok else ("fail (outputs written for review only)" if a.allow_open else "fail")
    print(f"DRC: {len(errs)} errors {by}, {len(opens)} unconnected: gate {rep['gate']}")
    for w in rep["gate_warnings"]:
        print(f"WARN {w}")
    if not ok and not a.allow_open:
        (out / "fab-report.json").write_text(json.dumps(rep, indent=1))
        return 1
    gd = out / "gerbers"
    gd.mkdir(exist_ok=True)
    layers = [c["layer"] for c in facts["copper"]] + OTHER_LAYERS
    r1 = tool(["kicad-cli", "pcb", "export", "gerbers", "--layers", ",".join(layers), "--subtract-soldermask",
               "-o", str(gd) + "/", str(pcb)])
    r2 = tool(["kicad-cli", "pcb", "export", "drill", "--format", "excellon", "--excellon-separate-th",
               "--generate-map", "--map-format", "gerberx2", "-o", str(gd) + "/", str(pcb)])
    if r1.returncode or r2.returncode:
        raise SystemExit(f"gerber/drill export failed: {r1.stderr[-500:]} {r2.stderr[-500:]}")
    z = out / f"{stem}-gerbers.zip"
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in sorted(gd.iterdir()):
            zf.write(f, f.name)
    rep["layers"], bad = package_problems(read_package(z), facts)
    job = next(gd.glob("*.gbrjob"), None)
    rep["order"], warn = order_figures(json.loads(job.read_text()) if job else {}, facts["copper"])
    warn += [f"{c['layer']} has no track and no pour: an empty layer is ordered and paid for"
             for c in facts["copper"][1:-1] if not c["tracks"] + c["zones"]]
    for w in warn:
        print(f"WARN {w}")
    rep["gate_warnings"] += warn
    rep["package_problems"] = bad
    print("layers: " + ", ".join(f"L{x['order']} {x['layer']} = {x['file']}" for x in rep["layers"])
          + f"; order {rep['order']['layers']} layers, {rep['order']['thickness_mm'] or 0:.1f} mm, copper "
          f"{rep['order']['outer_copper_oz']} oz outer"
          + (f", {rep['order']['inner_copper_oz']} oz inner" if len(layers) > 9 else ""))
    if bad:
        rep["gate"] = "fail (outputs written for review only)" if a.allow_open else "fail"
        for b in bad:
            print(f"FAIL {b}")
        print(f"fab package: {len(bad)} problems: gate {rep['gate']}")
        if not a.allow_open:
            z.unlink()
            (out / "fab-report.json").write_text(json.dumps(rep, indent=1))
            return 1
    info = {f["ref"]: f for f in fps}
    left_out = {}

    def excluded(ref):
        f = info.get(ref) or {}
        why = ("DNP" if f.get("dnp") else "excluded from BOM" if f.get("no_bom") else "board-only"
               if f.get("board_only") else f"assembly: {f['assembly']}" if f.get("assembly") else None)
        if why:
            left_out[ref] = why
        return why is not None
    plugin = load_rotations()
    table = load_rotations(ROT_EXTRA) + plugin
    cpl = out / f"{stem}-cpl.csv"
    quadrants = load_quadrants()
    corrected, unchecked = [], []
    with open(cpl, "w", newline="") as fo:
        w = csv.writer(fo)
        w.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
        for f in sorted(fps, key=lambda f: f["ref"]):
            if excluded(f["ref"]) or f.get("no_pos"):
                continue
            *row, rec, hit = cpl_row(f, table)
            w.writerow(row)
            if hit:
                corrected.append(rec)
            if hit or polarised(f["ref"], f["fpid"], f.get("npads", 0)):
                why = rotation_doubt(f["fpid"], rec.get("correction"), quadrants, plugin)
                if why:
                    unchecked.append(dict(rec, why=why))
    groups = {}
    for f in fps:
        if excluded(f["ref"]):
            continue
        key = (f["value"], f["fpid"].split(":")[-1], f["lcsc"])
        groups.setdefault(key, []).append(f["ref"])
    bom = out / f"{stem}-bom.csv"
    missing = []
    with open(bom, "w", newline="") as fo:
        w = csv.writer(fo)
        w.writerow(["Comment", "Designator", "Footprint", "LCSC Part #"])
        for (val, fp, lcsc), refs in sorted(groups.items(), key=lambda kv: sorted(kv[1])[0]):
            w.writerow([val, ",".join(sorted(refs)), fp, lcsc])
            if not lcsc:
                missing.append(f"{val} {fp}: {','.join(sorted(refs))}")
    kind = {f["lcsc"]: ("basic" if f.get("jlc", "").startswith("base") else "extended" if f.get("jlc") else "unknown")
            for f in fps if f["lcsc"] and not excluded(f["ref"])}
    ext = sorted(k for k, v in kind.items() if v != "basic")
    rep.update(files=[str(z), str(cpl), str(bom)], bom_lines=len(groups), bom_without_lcsc=missing,
               left_out=left_out, lcsc_unique=len(kind), extended_or_unknown=len(ext), extended_lcsc=ext,
               cpl=dict(convention="KiCad board origin, Y negated (Gerber frame); SMD at the footprint origin, "
                                   "THT at the pads' centre; bottom rotation 180 - KiCad's; then the table correction",
                        table=f"{ROT_EXTRA.name}, then {ROT_TABLE.name}", corrected=corrected,
                        check_in_jlc_preview=unchecked))
    if not a.no_render:
        r = subprocess.run(["bash", str(HERE / "render.sh"), str(pcb), str(out), a.render_quality],
                           capture_output=True, text=True, timeout=3600)
        rep["renders"] = [ln.split(": ", 1)[1] for ln in r.stdout.splitlines() if ln.startswith("render: ")]
        if r.returncode:
            rep["gate_warnings"].append("render failed: " + r.stderr.strip()[-300:])
        elif "no 3D models" in r.stderr:
            rep["renders_note"] = "no 3D models installed (kicad-packages3d): parts render as bare pads"
    (out / "fab-report.json").write_text(json.dumps(rep, indent=1))
    print(f"wrote {z.name}, {cpl.name}, {bom.name}: {len(groups)} BOM lines, {len(missing)} without an LCSC number, "
          f"{len(left_out)} parts left out; {len(ext)} of {len(kind)} unique parts extended (or unmarked); CPL: "
          f"{len(corrected)} rotations corrected, {len(unchecked)} parts whose rotation nothing confirms "
          f"({', '.join(r['ref'] for r in unchecked[:12])}{' ...' if len(unchecked) > 12 else ''}): check them in "
          f"JLC's placement preview" + (f"; {len(rep['renders'])} renders" if "renders" in rep else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
