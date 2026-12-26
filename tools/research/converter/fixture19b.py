# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Two resistive test hosts for the power19 battery module. Research cards only."""
import json
import os
from pathlib import Path

from haslamsynth.ir import Design, PartDef, PinDef
from haslamsynth.lib import R, Conn


def land_pattern(part):
    pads = []
    w = h = 0
    for p in part['pads']:
        x,y,a,b = p['land']
        w,h = max(w,abs(x)+a/2),max(h,abs(y)+b/2)
        pads.append(f'(pad "{p["number"]}" smd rect (at {x} {y}) (size {a} {b}) (layers "F.Cu" "F.Mask" "F.Paste"))')
    if part['ref'].startswith('L'):
        h = max(h,1.5)
    x,y = round(w+.25,3),round(h+.25,3)
    return (f'(footprint "{part["ref"]}" (version 20240108) (generator "haslam") (layer "F.Cu") (attr smd) '
            f'(fp_rect (start {-x} {-y}) (end {x} {y}) (stroke (width 0.05) (type default)) (fill none) (layer "F.CrtYd")) '
            + ' '.join(pads) + ')\n')


def build():
    folder = Path(__file__).resolve().parent
    split = folder.name == 'split'
    d = Design(folder.name, title="Battery buck load fixture")
    d.board(width_mm=29, height_mm=20, layers=2, copper_oz=1.0, fab="jlc-2layer-1oz",
            zones=[dict(net="GND", layer="B.Cu", name="GND_POUR")])
    d.domain("LV",ref="GND",kind="selv")
    g = d.net("GND",domain="LV",kind="ground",v=0)
    v = d.net("BAT",domain="LV",kind="power",v=(2,4.3),i_max=.1,external=True)
    o = d.net("CORE",domain="LV",kind="power",v=1.8,i_max=.05)
    host = d.block("load",domain="LV")
    host.wire(Conn(2,"Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical"),"J1",{"1":v,"2":g})
    for i in range(2 if split else 1):
        host.wire(R("72" if split else "36","1206"),f"R{i+1}",{"1":o,"2":g})
    recipe = json.loads(Path(os.environ["HASLAM_POWER_RECIPE"]).read_text())
    cards = {}
    # These geometry fixtures carry no reviewed part ratings. Preserve the
    # recipe roles so the schematic checker sees passives, not extra ICs
    # whose terminal names happen to contain SW.
    categories = {"U": "ic", "C": "capacitor_ceramic", "L": "inductor", "R": "resistor"}
    def pin_label(key, pad):
        if not key.startswith("U"):
            return pad["number"]
        # OUT is the post-inductor sense node in this buck recipe. OUTn
        # denotes a switching driver to the circuit checker.
        # A suffix on SW denotes a separate converter channel, not a pin
        # number. PinDef already carries the physical pin number.
        return {"SW": "SW", "OUT": "SENSE"}.get(pad["net"], pad["net"] + pad["number"])

    for key, item in recipe["parts"].items():
        cards[item["value"]] = PartDef(mpn=item["value"],footprint="Bench:"+item["ref"],
            category=categories[key[0]],
            pins=[PinDef(p["number"],pin_label(key,p))
                  for p in item["pads"]])
    d.block("supply",domain="LV").power_module(cards,vin=v,vout=o,gnd=g)
    return d


if __name__ == "__main__":
    folder = Path(__file__).resolve().parent
    lib = folder/"footprints/Bench.pretty"
    lib.mkdir(parents=True,exist_ok=True)
    recipe = json.loads(Path(os.environ["HASLAM_POWER_RECIPE"]).read_text())
    for item in recipe["parts"].values():
        (lib/(item["ref"]+".kicad_mod")).write_text(land_pattern(item))
    fixed = {"J1":{"x":2.5,"y":8,"rot":0},"R1":{"x":25,"y":9,"rot":90}}
    if folder.name=="split":
        fixed.update(R1={"x":25,"y":4,"rot":0},R2={"x":25,"y":16,"rot":0})
    (folder/"board.json").write_text(json.dumps(dict(outline=[29,20],fixed=fixed,outline_required=True)))
