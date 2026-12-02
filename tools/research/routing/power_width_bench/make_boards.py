# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Generate the power-width harness boards: small 2-layer boards with fixed placement and current-sized net classes.

    /usr/bin/python3 make_boards.py [--out boards] [--only NAME,...]

Runs in KiCad's Python (pcbnew). Each board lands in OUT/<name>/ as <name>.kicad_pcb, .kicad_pro (net classes,
JLC-like board setup copied from obd-solar's project), .kicad_dru (JLC fab rules), netlist.json (haslamsynth's shape:
nets with i_max, board.trace_rise_c; for width_check.py) and injections.json (DC paths, {net: {"REF.PAD": A}}).
Boards (README.md says what each one tests):
- buck_tssop: buck IC in TSSOP-20 + EP (0.65 mm pitch, 0.40 mm pads), VIN 1.5 / SW 2.0 / VOUT 2.0 / GND 1.5 mm, B.Cu GND pour.
- ldo_sot23: SOT-23-5 LDO, VIN / VOUT / GND 1.0 mm into 0.6 mm pads, a row of six 0402 caps on VOUT, no pour.
- dense_cross: buck_tssop shifted down, a QFN-32 (0.5 mm pitch) MCU on VOUT below it whose 10 signals go to a header
  above the power path, no pour (GND routed at 1.5 mm).
- obd_u301: the obd-solar LTC3115-1 (U301) stage cropped from handoff/routed-s1 (positions, footprints, net classes
  and DRC rules as there) plus an input (VBAT) and output (VBUS) header, B.Cu GND pour.
Placement is fixed and courtyard-legal (checked by `kicad-cli pcb drc` in --check).
"""
import argparse
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path

import pcbnew

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
FP = Path("/usr/share/kicad/footprints")
OBD = REPO / "tools/research/llm-design/designs/obd-solar"
OBD_PCB = OBD / "handoff/routed-s1/obd-solar.kicad_pcb"
TEMPLATE_PRO = OBD / "handoff/routed-s1/obd-solar.kicad_pro"
OX, OY = 100.0, 100.0          # board origin on the sheet
MIN_TRACK = 0.127
SIG_W = 0.2

TSSOP = ("Package_SO", "TSSOP-20-1EP_4.4x6.5mm_P0.65mm_EP2.15x3.35mm")
QFN = ("Package_DFN_QFN", "QFN-32-1EP_5x5mm_P0.5mm_EP3.45x3.45mm")
SOT5 = ("Package_TO_SOT_SMD", "SOT-23-5")
IND = ("Inductor_SMD", "L_Sunlord_SWPA8040S")
HDR2 = ("Connector_PinHeader_2.54mm", "PinHeader_1x02_P2.54mm_Vertical")
HDR10 = ("Connector_PinHeader_2.54mm", "PinHeader_1x10_P2.54mm_Vertical")
C1206 = ("Capacitor_SMD", "C_1206_3216Metric")
C0805 = ("Capacitor_SMD", "C_0805_2012Metric")
C0603 = ("Capacitor_SMD", "C_0603_1608Metric")
C0402 = ("Capacitor_SMD", "C_0402_1005Metric")
R0603 = ("Resistor_SMD", "R_0603_1608Metric")
R0402 = ("Resistor_SMD", "R_0402_1005Metric")


def two(a, b):
    return {"1": a, "2": b}


# buck IC pinout (TSSOP-20 + EP 21): left 1-10 top to bottom, right 11-20 bottom to top
BUCK_PINS = {"1": "VIN", "2": "VIN", "3": "VIN", "4": "EN", "5": "SS", "6": "COMP", "7": "FB", "8": "GND", "9": "GND",
             "10": "GND", "11": "GND", "12": "GND", "13": "GND", "16": "VCC", "17": "BOOT", "18": "SW", "19": "SW",
             "20": "SW", "21": "GND"}


def buck_parts(dy=0.0):
    """(ref, (lib, fp), x, y, rot, {pad: net}) of the buck stage, board-relative mm."""
    return [
        ("J1", HDR2, 3.5, 14.0 + dy, 0, two("VIN", "GND")),
        ("C1", C1206, 9.5, 15.0 + dy, 90, two("VIN", "GND")),
        ("C2", C1206, 13.5, 15.0 + dy, 90, two("VIN", "GND")),
        ("U1", TSSOP, 22.0, 17.0 + dy, 0, BUCK_PINS),
        ("C5", C0603, 27.3, 10.5 + dy, 90, two("BOOT", "SW")),
        ("C6", C0603, 27.3, 23.5 + dy, 90, two("VCC", "GND")),
        ("L1", IND, 33.0, 17.0 + dy, 90, two("SW", "VOUT")),
        ("C3", C1206, 40.0, 15.0 + dy, 90, two("VOUT", "GND")),
        ("C4", C1206, 40.0, 21.0 + dy, 90, two("VOUT", "GND")),
        ("J2", HDR2, 45.5, 16.5 + dy, 0, two("VOUT", "GND")),
        ("R3", R0603, 16.0, 10.5 + dy, 0, two("VIN", "EN")),
        ("R1", R0603, 16.0, 22.5 + dy, 0, two("VOUT", "FB")),
        ("R2", R0603, 16.0, 25.0 + dy, 0, two("FB", "GND")),
        ("C7", C0603, 11.5, 22.5 + dy, 0, two("SS", "GND")),
        ("R4", R0603, 11.5, 25.0 + dy, 0, two("COMP", "CZ")),
        ("C8", C0603, 11.5, 27.5 + dy, 0, two("CZ", "GND")),
    ]


BUCK_CLASSES = {"PWR_IN": (1.5, ["VIN"]), "PWR_SW": (2.0, ["SW"]), "PWR_OUT": (2.0, ["VOUT"]), "PWR_GND": (1.5, ["GND"])}
BUCK_IMAX = {"VIN": 2.5, "SW": 3.0, "VOUT": 3.0, "GND": 3.0}
BUCK_INJ = {"VIN": {"J1.1": 1.0, "U1.1": -0.34, "U1.2": -0.33, "U1.3": -0.33},
            "SW": {"U1.18": 0.34, "U1.19": 0.33, "U1.20": 0.33, "L1.1": -1.0},
            "VOUT": {"L1.2": 1.0, "J2.1": -1.0},
            "GND": {"J2.2": 1.0, "J1.2": -1.0}}


def mcu_pins():
    """QFN-32: 4/20 VDD (VOUT), 5/21 GND, EP 33 GND; pins 23-32 are S0..S9 to the header."""
    p = {"4": "VOUT", "20": "VOUT", "5": "GND", "21": "GND", "33": "GND"}
    for k, pin in enumerate(range(23, 33)):
        p[str(pin)] = f"S{k}"
    return p


def boards():
    dense = [(r, fp, x, y, rot, nets) for r, fp, x, y, rot, nets in buck_parts(dy=9.0)]
    dense += [("U2", QFN, 30.0, 42.5, 0, mcu_pins()),
              ("C9", C0402, 25.0, 41.0, 90, two("VOUT", "GND")),
              ("C10", C0402, 35.0, 44.0, 90, two("VOUT", "GND")),
              ("J3", HDR10, 36.0, 3.5, -90, {str(k + 1): f"S{k}" for k in range(10)})]
    dense_inj = json.loads(json.dumps(BUCK_INJ))
    dense_inj["VOUT"] = {"L1.2": 1.0, "J2.1": -0.9, "U2.4": -0.05, "U2.20": -0.05}
    ldo_row = [(f"C{3 + k}", C0402, 20.0 + 1.5 * k, 10.0, 90, two("VOUT", "GND")) for k in range(6)]
    return {
        "buck_tssop": dict(size=(49.0, 31.0), parts=buck_parts(), classes=BUCK_CLASSES, imax=BUCK_IMAX,
                           inj=BUCK_INJ, pour=[("GND", "B.Cu")]),
        "ldo_sot23": dict(size=(33.5, 18.0), parts=[
            ("J1", HDR2, 3.5, 8.5, 0, two("VIN", "GND")),
            ("C1", C0805, 8.5, 10.0, 90, two("VIN", "GND")),
            ("U1", SOT5, 13.0, 10.0, 0, {"1": "VIN", "2": "GND", "3": "EN", "5": "VOUT"}),
            ("R1", R0402, 13.0, 14.5, 0, two("VIN", "EN")),
            ("C2", C0805, 17.0, 10.0, 90, two("VOUT", "GND")),
            *ldo_row,
            ("J2", HDR2, 30.5, 8.5, 0, two("VOUT", "GND"))],
            classes={"PWR": (1.0, ["VIN", "VOUT", "GND"])}, imax={"VIN": 1.0, "VOUT": 1.0, "GND": 1.0},
            inj={"VIN": {"J1.1": 1.0, "U1.1": -1.0}, "VOUT": {"U1.5": 1.0, "J2.1": -1.0},
                 "GND": {"J2.2": 1.0, "J1.2": -0.99, "U1.2": -0.01}}, pour=[]),
        "dense_cross": dict(size=(49.0, 48.0), parts=dense, classes=BUCK_CLASSES, imax=BUCK_IMAX, inj=dense_inj,
                            pour=[]),
    }


# obd_u301: footprints kept from the obd-solar handoff board (the U301 stage), plus two headers
OBD_KEEP = ["U301", "L301", "C303", "C304", "C305", "C307", "C308", "C312", "C302", "C309", "R301", "R303", "R304",
            "R305", "R306", "R311", "C104"]
OBD_WINDOW = (35.0, 27.0, 72.0, 52.0)       # absolute mm: x0, y0, x1, y1
OBD_HEADERS = [("J1", HDR2, 37.6, 37.5, 0, two("VBAT", "GND")), ("J2", HDR2, 69.6, 44.5, 0, two("VBUS", "GND"))]
OBD_INJ = {"VBAT": {"J1.1": 1.0, "U301.17": -0.95, "U301.13": -0.05},
           "VBUS": {"U301.4": 1.0, "J2.1": -1.0},
           "/USB/BB_SW1": {"U301.18": 1.0, "L301.1": -1.0},
           "/USB/BB_SW2": {"L301.2": 1.0, "U301.3": -1.0},
           "GND": {"J2.2": 1.0, "J1.2": -1.0}}


def mm(v):
    return pcbnew.FromMM(v)


def pt(x, y):
    return pcbnew.VECTOR2I(mm(x), mm(y))


def net_of(board, name, cache):
    if name not in cache:
        n = pcbnew.NETINFO_ITEM(board, name)
        board.Add(n)
        cache[name] = n
    return cache[name]


def place(board, ref, libfp, x, y, rot, nets, cache, origin=(OX, OY)):
    lib, name = libfp
    f = pcbnew.FootprintLoad(str(FP / f"{lib}.pretty"), name)
    f.SetReference(ref)
    f.SetValue(name)
    f.SetFPIDAsString(f"{lib}:{name}")
    board.Add(f)
    f.SetPosition(pt(origin[0] + x, origin[1] + y))
    f.SetOrientationDegrees(rot)
    for p in f.Pads():
        n = nets.get(p.GetNumber())
        if n:
            p.SetNet(net_of(board, n, cache))
    return f


def outline(board, x0, y0, x1, y1):
    for a, b in [((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))]:
        s = pcbnew.PCB_SHAPE(board)
        s.SetShape(pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(pt(*a))
        s.SetEnd(pt(*b))
        s.SetLayer(pcbnew.Edge_Cuts)
        s.SetWidth(mm(0.05))
        board.Add(s)


def pour(board, net, layer, x0, y0, x1, y1, cache):
    z = pcbnew.ZONE(board)
    z.SetLayer(board.GetLayerID(layer))
    z.SetNet(net_of(board, net, cache))
    z.SetZoneName(f"{net}_{layer[0]}")
    ol = z.Outline()
    ol.NewOutline()
    for x, y in [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]:
        ol.Append(mm(x), mm(y))
    z.SetLocalClearance(mm(0.2))
    z.SetMinThickness(mm(0.2))
    z.SetThermalReliefGap(mm(0.3))
    z.SetThermalReliefSpokeWidth(mm(0.4))
    z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
    board.Add(z)
    return z


def write_pro(path, classes, dru_src=None):
    """The .kicad_pro: obd-solar's board setup (JLC rules, severities) with these net classes:
    classes {name: (width, [nets])}; every class clearance 0.2, Default 0.2 mm wide, 0.15 clearance."""
    d = json.loads(TEMPLATE_PRO.read_text())
    d["meta"]["filename"] = path.name
    ds = d["board"]["design_settings"]
    ds["rules"]["min_track_width"] = MIN_TRACK
    rs = ds["rule_severities"]
    for k in ("lib_footprint_issues", "lib_footprint_mismatch"):   # library bookkeeping, not routing
        rs[k] = "ignore"
    tmpl = dict(d["net_settings"]["classes"][0])
    out = [dict(tmpl, name="Default", track_width=SIG_W, clearance=0.15, via_diameter=0.6, via_drill=0.3)]
    pats = []
    for i, (name, (w, nets)) in enumerate(sorted(classes.items())):
        out.append(dict(tmpl, name=name, track_width=w, clearance=0.2, via_diameter=0.8, via_drill=0.4, priority=i))
        pats += [{"netclass": name, "pattern": n} for n in nets]
    ns = d["net_settings"]
    ns["classes"], ns["netclass_patterns"], ns["netclass_assignments"], ns["net_colors"] = out, pats, {}, {}
    path.write_text(json.dumps(d, indent=2) + "\n")


def fab_dru(path):
    """The JLC fab rules of obd-solar's .kicad_dru (its functional-spacing rules name obd-solar's nets)."""
    src = (OBD / "handoff/routed-s1/obd-solar.kicad_dru").read_text().split("\n")
    keep, on = ["(version 1)", ""], False
    for ln in src:
        if ln.startswith("# fab profile"):
            keep.append(ln)
        if ln.startswith('(rule "FAB:'):
            on = True
        if on:
            keep.append(ln)
            if ln.endswith(")))"):
                on = False
    path.write_text("\n".join(keep) + "\n")


def write_side(d, name, spec):
    nets = [{"name": n, "i_max": a} for n, a in sorted(spec["imax"].items())]
    (d / "netlist.json").write_text(json.dumps({"design": name, "nets": nets, "board": {"copper_oz": 1.0,
                                                                                       "trace_rise_c": 10.0}},
                                               indent=1) + "\n")
    (d / "injections.json").write_text(json.dumps(spec["inj"], indent=1) + "\n")


def fill_and_save(board, path):
    if board.Zones():
        pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    pcbnew.SaveBoard(str(path), board)
    Path(path).with_suffix(".kicad_prl").unlink(missing_ok=True)      # per-user view state


def make_generated(name, spec, out):
    d = out / name
    d.mkdir(parents=True, exist_ok=True)
    pcb = d / f"{name}.kicad_pcb"
    b = pcbnew.NewBoard(str(pcb))
    b.SetCopperLayerCount(2)
    cache = {}
    w, h = spec["size"]
    outline(b, OX, OY, OX + w, OY + h)
    for ref, fp, x, y, rot, nets in spec["parts"]:
        place(b, ref, fp, x, y, rot, nets, cache)
    for net, layer in spec["pour"]:
        pour(b, net, layer, OX + 0.3, OY + 0.3, OX + w - 0.3, OY + h - 0.3, cache)
    fill_and_save(b, pcb)
    write_pro(d / f"{name}.kicad_pro", spec["classes"])
    fab_dru(d / f"{name}.kicad_dru")
    write_side(d, name, spec)
    return pcb


def make_obd(out):
    name = "obd_u301"
    d = out / name
    d.mkdir(parents=True, exist_ok=True)
    pcb = d / f"{name}.kicad_pcb"
    b = pcbnew.LoadBoard(str(OBD_PCB))
    for t in list(b.GetTracks()):
        b.Delete(t)
    for z in list(b.Zones()):
        b.Delete(z)
    for dr in list(b.GetDrawings()):
        b.Delete(dr)
    for f in list(b.GetFootprints()):
        if f.GetReference() not in OBD_KEEP:
            b.Delete(f)
    cache = {n.GetNetname(): n for n in b.GetNetsByName().values()}
    x0, y0, x1, y1 = OBD_WINDOW
    outline(b, x0, y0, x1, y1)
    for ref, fp, x, y, rot, nets in OBD_HEADERS:
        place(b, ref, fp, x, y, rot, nets, cache, origin=(0.0, 0.0))
    pour(b, "GND", "B.Cu", x0 + 0.3, y0 + 0.3, x1 - 0.3, y1 - 0.3, cache)
    fill_and_save(b, pcb)
    # the real net classes and DRC rules; the footprint library table for the custom LTC footprint
    shutil.copy(TEMPLATE_PRO, d / f"{name}.kicad_pro")
    p = json.loads((d / f"{name}.kicad_pro").read_text())
    p["meta"]["filename"] = f"{name}.kicad_pro"
    for k in ("lib_footprint_issues", "lib_footprint_mismatch"):
        p["board"]["design_settings"]["rule_severities"][k] = "ignore"
    (d / f"{name}.kicad_pro").write_text(json.dumps(p, indent=2) + "\n")
    shutil.copy(OBD / "handoff/routed-s1/obd-solar.kicad_dru", d / f"{name}.kicad_dru")
    nl = json.loads((OBD / "handoff/unplaced/netlist.json").read_text())
    present = {pd.GetNetname() for f in b.GetFootprints() for pd in f.Pads() if pd.GetNetname()}
    spec = dict(imax={n["name"]: n["i_max"] for n in nl["nets"] if n.get("i_max") and n["name"] in present},
                inj=OBD_INJ)
    write_side(d, name, spec)
    return pcb


def check(pcb):
    """Courtyard and clearance problems of the unrouted board (kicad-cli DRC); returns the offending types."""
    rep = pcb.with_suffix(".drc.json")
    subprocess.run(["kicad-cli", "pcb", "drc", "--format", "json", "--severity-all", "-o", str(rep), str(pcb)],
                   check=True, capture_output=True)
    d = json.loads(rep.read_text())
    rep.unlink()
    bad = {}
    for v in d.get("violations", []):
        if v["type"] in ("courtyards_overlap", "clearance", "shorting_items", "copper_edge_clearance",
                         "edge_clearance", "items_not_allowed", "malformed_courtyard", "solder_mask_bridge"):
            bad.setdefault(v["type"], []).append(" / ".join(i["description"] for i in v["items"]))
    return bad, len(d.get("unconnected_items", []))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", default=str(HERE / "boards"))
    ap.add_argument("--only", default="")
    ap.add_argument("--no-check", action="store_true")
    a = ap.parse_args(argv)
    out = Path(a.out)
    only = set(filter(None, a.only.split(",")))
    made = []
    for name, spec in boards().items():
        if not only or name in only:
            made.append(make_generated(name, spec, out))
    if not only or "obd_u301" in only:
        made.append(make_obd(out))
    ok = True
    for pcb in made:
        if a.no_check:
            print(pcb)
            continue
        bad, unc = check(pcb)
        print(f"{pcb.stem}: {unc} unconnected (to route); placement problems: {sum(map(len, bad.values()))}")
        for t, items in bad.items():
            ok = False
            for i in items[:6]:
                print(f"  {t}: {i}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
