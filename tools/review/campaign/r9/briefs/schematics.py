# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fresh HaslamSynth power-stage schematics from the public board requests.

Only the external mechanical interfaces are pinned. No traces or placements
from existing boards are read. The shared build step checks these pin roles
against the in-tree part records before constructing an actual KiCad netlist.
"""
from haslamsynth import Design, PinDef, Ratings, VLimit
from haslamsynth.lib import C, C_pol, D, IC, L, R, Conn

WIRE = "Connector_Wire:SolderWire-0.25sqmm_1x01_D0.65mm_OD1.7mm"
PAIR = "Connector_Wire:SolderWire-0.25sqmm_1x02_P4.2mm_D0.65mm_OD1.7mm"
INDUCTOR = "Inductor_SMD:L_1210_3225Metric"
JUMPER = "Jumper:SolderJumper-2_P1.3mm_Open_Pad1.0x1.5mm"


def controller(record, package, names):
    """Bind explicit electrical roles to the numbered package in the corpus."""
    expected = record["package"]["pins"]
    assert set(expected) == {str(p) for p in range(1, len(names) + 1)}
    pin_defs = []
    for num, name in enumerate(names, 1):
        if name != expected[str(num)].split()[0]:
            raise ValueError((name, num, expected[str(num)]))
        kind = {"GND": "power_in", "VIN": "power_in", "SW": "power_out",
                "VOUT": "power_out", "thermal": "passive", "COMP": "output"}.get(name, "input")
        pin_defs.append(PinDef(num, name, kind))
    limit = record["params"]["vin_abs_max_V"]
    source = next(s for s in record["sources"] if s["id"] == "ds")
    return IC(record["mpn"], manufacturer=record["manufacturer"], footprint=package,
              pins=pin_defs, ratings=Ratings(limits=[VLimit(("VIN",), ("GND",), limit["max"])]),
              datasheet=source["url"], source={"pins": record["package"]["loc"], "ratings": limit["loc"]})


def tile(name, title, outline, vin, vout, current, layers=2, thickness=1.6,
         output_current=None):
    d = Design(name, title=title, brief="Power-stage layout benchmark. Mechanical, safety and system validation open.")
    d.domain("supply", ref="GND", kind="selv", description="Nonisolated DC power stage")
    d.board(width_mm=outline[0], height_mm=outline[1], layers=layers, thickness_mm=thickness,
            zones=[{"net": "GND", "layer": "B.Cu"}], outline_required=True)
    gnd = d.net("GND", domain="supply", v=0, kind="ground")
    vi = d.net("VIN", domain="supply", v=(0, vin), kind="power", i_max=current, external=True)
    vo = d.net("VOUT", domain="supply", v=(0, vout), kind="high_current",
               i_max=output_current if output_current is not None else current, external=True)
    sw = d.net("SW", domain="supply", v=(0, max(vin, vout)), kind="high_current", i_max=current)
    return d, d.block("power", title=title), gnd, vi, vo, sw


def fixed(d, part, x, y, source, rotation=0):
    d.place.fixed(part, x, y, rotation=rotation, source=source)
    return part


def aa(record):
    """USB lead to AA contacts. JP1 open 1.50 V, bridged 3.00 V."""
    length, width = 46, 11
    d, b, gnd, vin, vo, sw = tile("r9aa", "USB to selectable AA supply", (length, width), 5.25, 3.15, 1.0)
    fb = d.net("FB", domain="supply", v=(0, 0.62))
    sel = d.net("SEL", domain="supply", v=(0, 0.62))
    en = d.net("EN", domain="supply", v=(0, 2.7))
    mech = "AA sleeve model. Axial end tabs and a side-exit two-wire pigtail at mid-span"
    lead = fixed(d, b.add(Conn(2, PAIR, i_max=1, v_max=6), ref="J1"), length/2 - 2.1, 1.9, mech)
    pos = fixed(d, b.add(Conn(1, WIRE, i_max=1, v_max=6), ref="J2"), length-2, width/2, mech)
    neg = fixed(d, b.add(Conn(1, WIRE, i_max=1, v_max=6), ref="J3"), 2, width/2, mech)
    u = b.add(controller(record, "Package_TO_SOT_SMD:SOT-563", ("FB","GND","VIN","SW","EN","OUT")), ref="U1")
    ci = b.add(C("22u", 10, "0805"), ref="C1")
    co = b.add(C("22u", 10, "0805"), ref="C2")
    l = b.add(L("1u", INDUCTOR, i_max=2, i_sat=3, generic=True), ref="L1")
    rh, rl, rs, re1, re2 = [b.add(R(v, "0402"), ref=f"R{i+1}")
                            for i, v in enumerate(("75k", "49.9k", "30.1k", "100k", "100k"))]
    jp = b.add(Conn(2, JUMPER, i_max=0.05, v_max=6, value="3V select", generic=True, in_bom=False), ref="JP1")
    vin.connect(lead[1], ci[1], u["VIN"], re1[1])
    en.connect(re1[2], re2[1], u["EN"])
    gnd.connect(lead[2], neg[1], ci[2], co[2], u["GND"], rl[2], re2[2], jp[2])
    sw.connect(u["SW"], l[1])
    vo.connect(l[2], u["OUT"], co[1], rh[1], pos[1])
    fb.connect(rh[2], rl[1], rs[1], u["FB"])
    sel.connect(rs[2], jp[1])
    d.place.near(ci, u["VIN"], "tight")
    d.place.near(l, u["SW"], "tight")
    d.place.near(co, l[2], "close")
    return d


def coach(record):
    """Railway coach rectifier and regulated output. No storage/charger."""
    length, width = 45, 14
    d, b, gnd, vin, vo, sw = tile("r9coach", "Railway lamp and audio supply",
                                   (length, width), 22, 5.25, 0.15)
    fb = d.net("FB", domain="supply", v=(0,0.63))
    d.domain("bootstrap", ref="SW", kind="elv", description="TPS54302 bootstrap capacitor rides on SW")
    bst = d.net("BOOT", domain="bootstrap", v=(0,5.5), kind="switching")
    mech = "Two rail leads and two load leads on opposite coach harness ends"
    pads = []
    for k in range(4):
        pad = b.add(Conn(1, "Connector_Wire:SolderWirePad_1x01_SMD_1.5x3mm", i_max=1, v_max=50,
                         generic=True, in_bom=False), ref=f"J{k+1}")
        pads.append(fixed(d, pad, 2 if k<2 else length-2, width*(1+2*(k%2))/4, mech))
    for k, rail in enumerate(("RAIL_A","RAIL_B")):
        line = d.net(rail, domain="supply", v=(-0.6,22), external=True)
        a, z = [b.add(D("SS14","Diode_SMD:D_SMA",40,1,kind="D_Schottky"), ref=f"D{i}")
                for i in (1+k,3+k)]
        line.connect(pads[k][1], a[2], z[1])
        vin.connect(a[1])
        gnd.connect(z[2])
    u = b.add(controller(record, "Package_TO_SOT_SMD:TSOT-23-6",
                         ("GND","SW","VIN","FB","EN","BOOT")), ref="U1")
    ci = b.add(C("22u",50,"1210"),ref="C1")
    co = b.add(C("22u",10,"0805"),ref="C2")
    cb = b.add(C("100n",16,"0402"),ref="C3")
    l = b.add(L("47u", INDUCTOR, i_max=0.5, i_sat=0.75, generic=True),ref="L1")
    rh, rl = [b.add(R(v, "0402"),ref=f"R{i+1}") for i,v in enumerate(("100k","13.5k"))]
    vin.connect(ci[1], u["VIN"])
    gnd.connect(ci[2], co[2], u["GND"], rl[2], pads[3][1])
    sw.connect(u["SW"], l[1], cb[2])
    vo.connect(l[2], co[1], rh[1], pads[2][1])
    bst.connect(u["BOOT"], cb[1])
    fb.connect(rh[2], rl[1], u["FB"])
    u.nc_pins("EN", reason="Internal enable pullup, TPS54302 pin functions and section on EN")
    d.place.near(ci, u["VIN"], "tight")
    d.place.near(l, u["SW"], "tight")
    d.place.near(cb, u["BOOT"], "tight")
    return d


def cap(record):
    """Single supercapacitor supplying a synchronous boost, with external latch control."""
    width, height = 56, 34
    d, b, gnd, vin, vo, sw = tile("r9cap", "Supercapacitor to 5 V",
                                   (width,height), 2.7, 5.25, 2, output_current=0.25)
    fb = d.net("FB", domain="supply", v=(0,0.63))
    ctrl = d.net("RUN", domain="supply", v=(0,3.3), external=True)
    mech = "Hand-crank enclosure. Can pocket at left, crank terminals below and top-access socket at right"
    crank = fixed(d, b.add(Conn(2, "TerminalBlock_CUI:TerminalBlock_CUI_TB007-508-02_1x02_P5.08mm_Horizontal",
                               i_max=5, v_max=50),ref="J1"), width/2+2, height-6.5, mech)
    socket = fixed(d, b.add(Conn(4, "Connector_USB:USB_A_Molex_105057_Vertical", symbol="Connector:USB_A",
                                i_max=1, v_max=6),ref="J2"), width-12.5, height/2, mech)
    store = fixed(d, b.add(C_pol("100",2.7, "Capacitor_THT:CP_Radial_D22.0mm_P10.00mm_SnapIn",
                                 i_ripple=3,generic=True),ref="C3"),8, height/2,mech)
    latch = fixed(d, b.add(Conn(1,WIRE,i_max=0.1,v_max=5),ref="J3"), width/2,2,mech)
    u = b.add(controller(record, "Package_DFN_QFN:Texas_RWU0007A_VQFN-7_2x2mm_P0.5mm",
                         ("GND","SW","VOUT","FB","EN","MODE","VIN")),ref="U1")
    ci = b.add(C("22u",10,"0805"),ref="C1")
    co = b.add(C("47u",10,"1210"),ref="C2")
    ff = b.add(C("100p",16,"0402",dielectric="C0G"),ref="C4")
    l = b.add(L("1u",INDUCTOR,i_max=3,i_sat=4,generic=True),ref="L1")
    rh, rl = [b.add(R(v, "0402"),ref=f"R{i+1}") for i,v in enumerate(("732k","100k"))]
    vin.connect(store[1], crank[1], ci[1], l[1], u["VIN"])
    sw.connect(u["SW"], l[2])
    vo.connect(u["VOUT"], co[1], socket[1], rh[1], ff[1])
    fb.connect(rh[2], rl[1], ff[2], u["FB"])
    ctrl.connect(latch[1], u["EN"], u["MODE"])
    gnd.connect(store[2], crank[2], socket[4], socket["SH"], ci[2], co[2], rl[2], u["GND"])
    socket.nc_pins(2,3,reason="Power-only USB-A load port")
    d.place.near(ci,u["VIN"],"tight")
    d.place.near(co,u["VOUT"],"tight")
    d.place.near(l,u["SW"],"tight")
    return d


def desk(record):
    """Desk loop supply. Panel protection, switch and USB-C frontend connect externally."""
    width, height = 43, 34
    d, b, gnd, vin, vo, sw = tile("r9desk", "USB-fed 24 V loop supply",
                                   (width,height),5.25,25.2,0.5,output_current=0.05)
    fb = d.net("FB",domain="supply",v=(0,1.26))
    comp = d.net("COMP",domain="supply",v=(0,3))
    rc = d.net("RC",domain="supply",v=(0,3))
    mech = "West USB protection harness. East positive and negative 4 mm panel sockets on 19 mm centres"
    lead = fixed(d, b.add(Conn(2,PAIR,i_max=1,v_max=6),ref="J1"),2,height/2-2.1,mech,270)
    jacks = [fixed(d, b.add(Conn(1,"Connector:Banana_Jack_1Pin",i_max=1,v_max=60),ref=f"J{k+2}"),
                   width-6.5,(height-19)/2+19*k,mech) for k in range(2)]
    u = b.add(controller(record,"Package_SON:WSON-6-1EP_2x2mm_P0.65mm_EP1x1.6mm",
                         ("FB","COMP","GND","SW","CTRL","VIN","thermal")),ref="U1")
    ci = b.add(C("4.7u",16,"0805"),ref="C1")
    co = b.add(C("4.7u",50,"1210"),ref="C2")
    cc = b.add(C("680p",16,"0402",dielectric="C0G"),ref="C3")
    l = b.add(L("15u",INDUCTOR,i_max=1,i_sat=1.5,generic=True),ref="L1")
    diode = b.add(D("SS14","Diode_SMD:D_SMA",40,1,kind="D_Schottky"),ref="D1")
    rh, rl, rcomp = [b.add(R(v,"0603"),ref=f"R{i+1}") for i,v in enumerate(("187k","10.1k","10k"))]
    vin.connect(lead[1], u["VIN"], u["CTRL"], l[1], ci[1])
    sw.connect(u["SW"], l[2], diode[2])
    vo.connect(diode[1], co[1], jacks[0][1], rh[1])
    gnd.connect(lead[2], u["thermal"], u["GND"], jacks[1][1], rl[2], ci[2], co[2], cc[2])
    fb.connect(rh[2], rl[1], u["FB"])
    comp.connect(u["COMP"], rcomp[1])
    rc.connect(rcomp[2], cc[1])
    d.place.near(l,u["SW"],"tight")
    d.place.near(co,diode[1],"tight")
    d.place.near(diode, u["SW"],"tight")
    return d


def stamp(record):
    """A 12 mm buck tile, with all five castellations on one perfboard row."""
    side, pitch = 12, 2.54
    d, b, gnd, vin, vo, sw = tile("r9stamp", "Castellated 3.3 V tile",
                                   (side,side),15,3.4,2,thickness=0.6)
    d.domain("bootstrap", ref="SW", kind="elv", description="AP63203 bootstrap rides on SW")
    bst = d.net("BST", domain="bootstrap", v=(0,5.5), kind="switching")
    en = d.net("EN",domain="supply",v=(0,15),external=True)
    edge = []
    for i in range(5):
        p = b.add(Conn(1, "R9_IO:Edge_half_hole", i_max=2, v_max=35, generic=True,
                       in_bom=False),ref=f"J{i+1}")
        edge.append(fixed(d,p,side/2+(i-2)*pitch,0,
                          "Five plate-through half holes centered in one 2.54 mm pitch row"))
    u = b.add(controller(record, "Package_TO_SOT_SMD:TSOT-23-6",
                         ("FB","EN","VIN","GND","SW","BST")),ref="U1")
    ci = b.add(C("22u",25,"1206"),ref="C1")
    co = b.add(C("22u",10,"0805"),ref="C2")
    cb = b.add(C("100n",16,"0402"),ref="C3")
    co2 = b.add(C("22u",10,"0805"),ref="C4")
    l = b.add(L("3.9u", INDUCTOR, i_max=2.5, i_sat=3.2, generic=True), ref="L1")
    vin.connect(edge[0][1], ci[1], u["VIN"])
    gnd.connect(edge[1][1], edge[3][1], ci[2], co[2], co2[2], u["GND"])
    en.connect(edge[2][1], u["EN"])
    bst.connect(u["BST"], cb[1])
    sw.connect(u["SW"],l[1],cb[2])
    vo.connect(edge[4][1], l[2], u["FB"], co[1], co2[1])
    d.place.near(ci,u["VIN"],"tight")
    d.place.near(cb,u["BST"],"tight")
    d.place.near(l,u["SW"],"tight")
    return d


def stamp_project(src, record_path):
    """Supply a project-local electrical pad for a plated hole cut through its axis."""
    from shutil import copyfile
    lib = src / "footprints/R9_IO.pretty"
    lib.mkdir(parents=True,exist_ok=True)
    (lib/"Edge_half_hole.kicad_mod").write_text("""(footprint "Edge_half_hole"
  (version 20241229)
  (generator "haslampcb")
  (layer "F.Cu")
  (attr through_hole exclude_from_pos_files exclude_from_bom)
  (fp_rect (start -0.75 0.05) (end 0.75 1.05)
    (stroke (width 0.05) (type solid)) (fill none) (layer "F.CrtYd"))
  (pad "1" thru_hole oval (at 0 0) (size 1.2 1.6) (drill 0.6)
    (property pad_prop_castellated) (layers "*.Cu" "*.Mask"))
)
""")
    copyfile(record_path,src/"controller.json")
    # HaslamSynth resolves project-local footprint libraries relative to design.py.
    design = src/"design.py"
    design.write_text("""from schematics import stamp
from pathlib import Path
import json

def build():
    return stamp(json.loads(Path(__file__).with_name("controller.json").read_text()))
""")
    return design
