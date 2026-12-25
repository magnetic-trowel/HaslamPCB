# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""structures.py as KiCad boards: run with KiCad's own Python (pcbnew).

    $HASLAM_KICAD_WRAP python3 panel.py OUTDIR [em th]       -> OUTDIR/physics-coupon-em.kicad_pcb, -th.kicad_pcb

Every board carries its stackup, its fab rules (.kicad_dru beside it) and filled zones; export.py checks and exports it.
"""
from __future__ import annotations

import json
import os
import sys

import pcbnew

import structures as S

MM = pcbnew.FromMM
FPDIR = os.environ.get("KICAD10_FOOTPRINT_DIR", "/usr/share/kicad/footprints")
LAY = {"F.Cu": pcbnew.F_Cu, "In1.Cu": pcbnew.In1_Cu, "In2.Cu": pcbnew.In2_Cu, "B.Cu": pcbnew.B_Cu}
ZONE_CLEARANCE = 0.3            # JLC: inner plated hole to copper 0.3 mm


def v(p):
    return pcbnew.VECTOR2I(MM(p[0]), MM(p[1]))


class Panel:
    def __init__(self, board):
        self.b, self.name = pcbnew.CreateEmptyBoard(), board
        self.b.SetCopperLayerCount(4)
        self.nets = {}

    def net(self, name):
        if name not in self.nets:
            n = pcbnew.NETINFO_ITEM(self.b, name)
            self.b.Add(n)
            self.nets[name] = n
        return self.nets[name]

    def track(self, net, layer, a, b, w):
        t = pcbnew.PCB_TRACK(self.b)
        t.SetStart(v(a)), t.SetEnd(v(b)), t.SetWidth(MM(w)), t.SetLayer(LAY[layer]), t.SetNet(self.net(net))
        self.b.Add(t)

    def via(self, net, p, size=S.VIA):
        x = pcbnew.PCB_VIA(self.b)
        x.SetPosition(v(p)), x.SetWidth(MM(size[0])), x.SetDrill(MM(size[1])), x.SetNet(self.net(net))
        self.b.Add(x)

    def zone(self, net, layer, pts, priority=0, keepout=False):
        z = pcbnew.ZONE(self.b)
        z.SetLayer(LAY[layer])
        o = z.Outline()
        o.NewOutline()
        for p in pts:
            o.Append(MM(p[0]), MM(p[1]))
        if keepout:
            z.SetIsRuleArea(True), z.SetDoNotAllowZoneFills(True), z.SetDoNotAllowTracks(False)
            z.SetDoNotAllowVias(False), z.SetDoNotAllowPads(False), z.SetDoNotAllowFootprints(False)
        else:
            z.SetNet(self.net(net)), z.SetLocalClearance(MM(ZONE_CLEARANCE)), z.SetMinThickness(MM(0.2))
            z.SetAssignedPriority(priority), z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)
            z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_NEVER)      # the thermal planes float on purpose
        self.b.Add(z)

    def text(self, p, t, size=1.0, layer=pcbnew.F_SilkS):
        x = pcbnew.PCB_TEXT(self.b)
        x.SetText(t), x.SetPosition(v(p)), x.SetLayer(layer), x.SetTextSize(pcbnew.VECTOR2I(MM(size), MM(size)))
        x.SetTextThickness(MM(0.15))
        self.b.Add(x)

    def rect(self, r):
        s = pcbnew.PCB_SHAPE(self.b, pcbnew.SHAPE_T_RECT)
        s.SetStart(v(r[:2])), s.SetEnd(v(r[2:])), s.SetLayer(pcbnew.Edge_Cuts), s.SetWidth(MM(0.1))
        self.b.Add(s)

    # -------------------------------------------------------------------------------------------- parts
    def pad(self, fp, num, x, y, w, h, net, kind="smd", drill=0.0, mask=True):
        p = pcbnew.PAD(fp)
        p.SetNumber(num)
        p.SetSize(pcbnew.VECTOR2I(MM(w), MM(h)))
        if kind == "tht":
            p.SetAttribute(pcbnew.PAD_ATTRIB_PTH), p.SetShape(pcbnew.PAD_SHAPE_CIRCLE)
            p.SetDrillSize(pcbnew.VECTOR2I(MM(drill), MM(drill))), p.SetLayerSet(p.PTHMask())
        else:
            p.SetAttribute(pcbnew.PAD_ATTRIB_SMD), p.SetShape(pcbnew.PAD_SHAPE_RECT)
            ls = pcbnew.LSET()
            ls.AddLayer(pcbnew.F_Cu)
            p.SetLayerSet(ls)
        p.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y)))
        p.SetNet(self.net(net))
        fp.Add(p)

    def part(self, s, q):
        k = q["kind"]
        if k in ("ufl", "r0402"):
            lib, fn = (("Connector_Coaxial", "U.FL_Hirose_U.FL-R-SMT-1_Vertical") if k == "ufl" else
                       ("Resistor_SMD", "R_0402_1005Metric"))
            fp = pcbnew.FootprintLoad(f"{FPDIR}/{lib}.pretty", fn)
            fp.SetFPID(pcbnew.LIB_ID(lib, fn))
            for p in fp.Pads():
                p.SetNet(self.net(q["nets"][int(p.GetNumber()) - 1]))
        else:
            fp = pcbnew.FOOTPRINT(self.b)
            fp.SetFPID(pcbnew.LIB_ID("coupon", k))
            fp.SetAttributes(pcbnew.FP_BOARD_ONLY | pcbnew.FP_EXCLUDE_FROM_BOM | pcbnew.FP_EXCLUDE_FROM_POS_FILES)
            if k == "tht":
                self.pad(fp, "1", 0, 0, q["dia"], q["dia"], q["nets"][0], "tht", q["drill"])
            else:                                # net ties: two abutting copper pads under solder mask
                l, r, h = (q["left"], q["right"], q["h"]) if k == "tie" else (0.78, 0.78, 0.5)
                self.pad(fp, "1", -l / 2, 0, l, h, q["nets"][0])
                self.pad(fp, "2", r / 2, 0, r, h, q["nets"][1])
                fp.AddNetTiePadGroup("1,2")
        fp.SetReference(q["ref"]), fp.SetValue(q.get("value", k))
        fp.Reference().SetVisible(False), fp.Value().SetVisible(False)
        self.b.Add(fp)
        fp.SetPosition(v(S.xy(s, (q["x"], q["y"]))))
        fp.SetOrientationDegrees(-(q["rot"] + s["rot"]))     # KiCad turns counter-clockwise seen with y down

    def structure(self, s):
        for net, l, a, b, w in s["tracks"]:
            self.track(net, l, S.xy(s, a), S.xy(s, b), w)
        for net, x, y in s["vias"]:
            self.via(net, S.xy(s, (x, y)))
        for l, b in s["keepouts"]:
            self.zone(None, l, S.box_pts(s, b), keepout=True)
        for net, l, b in s["zones"]:
            self.zone(net, l, S.box_pts(s, b), priority=2)
        for q in s["parts"]:
            self.part(s, q)


def stackup_text():
    o = ['\t\t(stackup', '\t\t\t(layer "F.SilkS" (type "Top Silk Screen"))', '\t\t\t(layer "F.Paste" (type "Top Solder Paste"))',
         '\t\t\t(layer "F.Mask" (type "Top Solder Mask") (thickness 0.01))']
    n = 0
    for r in S.STACK:
        if r[0].endswith(".Cu"):
            o.append(f'\t\t\t(layer "{r[0]}" (type "copper") (thickness {r[1]}))')
        else:
            n += 1
            o.append(f'\t\t\t(layer "dielectric {n}" (type "{r[0]}") (thickness {r[1]}) (material "{r[3]}") '
                     f'(epsilon_r {r[2]}) (loss_tangent 0.02))')
    o += ['\t\t\t(layer "B.Mask" (type "Bottom Solder Mask") (thickness 0.01))', '\t\t\t(layer "B.Paste" (type "Bottom Solder Paste"))',
          '\t\t\t(layer "B.SilkS" (type "Bottom Silk Screen"))', '\t\t\t(copper_finish "HAL lead-free")',
          '\t\t\t(dielectric_constraints no)', '\t\t)']
    return "\n".join(o) + "\n"


# JLCPCB multilayer, standard (no-surcharge) class: docs/topics/rules/dfm-fab-limits.md
RULES = dict(min_clearance=0.09, min_track_width=0.09, min_via_diameter=0.45, min_through_hole_diameter=0.2,
             min_via_annular_width=0.15, min_copper_edge_clearance=0.3, min_hole_clearance=0.25, min_hole_to_hole=0.45,
             min_text_height=1.0, min_text_thickness=0.15, min_silk_clearance=0.0, max_error=0.005)
DRU = '''(version 1)
(rule "JLC inner via to copper"
  (constraint hole_clearance (min 0.2mm))
  (condition "A.Type == 'Via'"))
(rule "JLC plated hole to track"
  (constraint hole_clearance (min 0.28mm))
  (condition "A.Type == 'Pad' && A.Pad_Type == 'Through-hole'"))
(rule "JLC routed edge"
  (constraint edge_clearance (min 0.3mm)))
'''


def build(name, out):
    P = Panel(name)
    for s in S.structures(name):
        P.structure(s)
        x, y = S.xy(s, (0, 0))
        if name == "em":
            if "dut" in s and s["dut"] and s["dut"]["length"] > 1:
                P.text(S.xy(s, (13.0, -3.0)), s["name"])
            elif s["name"].startswith("RS"):
                P.text(S.xy(s, (13.0, 2.4)), s["name"])
            else:
                P.text(S.xy(s, (6.2, -4.5)), s["name"], 1.0)
        else:
            P.text((x - 8, y - 11.5), f"{s['name']}  {s['factor']}" if len(s["factor"]) < 30 else s["name"], 1.2)
    P.rect((0, 0, S.BOARD, S.BOARD))
    if name == "em":
        e = 0.5
        P.zone("GND", "In1.Cu", [(e, e), (S.BOARD - e, e), (S.BOARD - e, S.BOARD - e), (e, S.BOARD - e)])
        P.text((85, 98), "HaslamPCB physics coupon EM")
    else:
        for r in S.slots_th():
            P.rect(r)
        P.text((78, 98.2), "HaslamPCB physics coupon TH")
    path = os.path.join(out, f"physics-coupon-{name}.kicad_pcb")
    pcbnew.SaveBoard(path, P.b)
    t = open(path).read()
    i = t.index("(setup\n") + len("(setup\n")
    open(path, "w").write(t[:i] + stackup_text() + t[i:])
    pro = path.replace(".kicad_pcb", ".kicad_pro")
    d = json.load(open(pro)) if os.path.exists(pro) else {}
    d.setdefault("board", {}).setdefault("design_settings", {})["rules"] = RULES
    # the ties and wire pads live in this generator, not in a library; the thermal planes float on purpose
    d["board"]["design_settings"]["rule_severities"] = dict(lib_footprint_issues="ignore", isolated_copper="ignore")
    d.setdefault("net_settings", {})["classes"] = [dict(name="Default", clearance=0.13, track_width=0.25, via_diameter=0.6, via_drill=0.3)]
    json.dump(d, open(pro, "w"), indent=1)
    open(path.replace(".kicad_pcb", ".kicad_dru"), "w").write(DRU)
    b = pcbnew.LoadBoard(path)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    pcbnew.SaveBoard(path, b)
    print("wrote", os.path.basename(path), len(b.GetTracks()), "tracks+vias", len(b.GetFootprints()), "footprints")


if __name__ == "__main__":
    os.makedirs(sys.argv[1], exist_ok=True)
    for n in sys.argv[2:] or ("em", "th"):
        build(n, sys.argv[1])
