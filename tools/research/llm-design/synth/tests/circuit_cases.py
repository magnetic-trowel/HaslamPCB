# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Circuits with one mistake each, and correct ones that look unusual (test_circuit.py).

Written by an author who knew the kinds of mistake to plant and not the checks, so what the checks miss stays in the
list: `find` names the checks that report a wrong circuit, empty for the known misses. On a correct circuit it names
a known false warning (errors are not allowed there). `body` is what follows
the helpers in HEAD; `edits` replace text in examples/usb-led/design.py instead.
"""

HEAD = '''from haslamsynth import Design, PinDef, Ratings, VLimit
from haslamsynth.lib import *

HDR = "Connector_PinHeader_2.54mm:PinHeader_1x%02d_P2.54mm_Vertical"
SCREW = "TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-2-5.08_1x02_P5.08mm_Horizontal"


def hdr(n, i_max=3):
    return Conn(n, HDR % n, i_max=i_max, v_max=50)


def build():
    d = Design(SLUG, title=SLUG)
    gnd = d.net("GND", domain="LV", v=0, kind="ground")
    d.domain("LV", ref="GND", kind="selv")
    b = d.block("main", title=SLUG)

    def net(name, lo, hi, kind="signal", i=None, **kw):
        return d.net(name, domain="LV", v=(lo, hi), kind=kind, i_max=i, **kw)

'''

TAIL = '''    d.board(width_mm=50, height_mm=40, layers=2, zones=[{"net": "GND", "layer": "B.Cu", "name": "GND_B"}])
    return d
'''

CASES = [
    dict(id='ok_active_low_enable_grounded', wrong=False,
         why='ON/OFF tied to ground is the always-on connection of this active-low pin; FEEDBACK goes straight to the 5 V output (fixed version)',
         find=[],
         body='''    u = IC("LM2596S-5.0/NOPB", manufacturer="Texas Instruments", footprint="Package_TO_SOT_SMD:TO-263-5_TabPin3",
           datasheet="https://www.ti.com/lit/ds/symlink/lm2596.pdf", description="3 A 150 kHz step-down, 5 V fixed",
           pins=[PinDef(1, "VIN", "power_in"), PinDef(2, "OUTPUT", "output"), PinDef(3, "GND", "power_in"),
                 PinDef(4, "FEEDBACK", "input"), PinDef(5, "ON/OFF", "input")],
           ratings=Ratings(limits=[VLimit(("VIN",), ("GND",), 45, v_rec=40), VLimit(("FEEDBACK", "ON/OFF"), ("GND",), 25)]),
           source={"pins": "LM2596 DS pin functions, KTT", "ratings": "LM2596 DS abs max"})
    vin = net("VIN", 0, 15, "power", 1.0, external=True)
    v5 = net("+5V", 0, 5.25, "power", 1.2)
    sw = net("SW", -0.6, 15, "switching", 1.2)
    b.wire(hdr(2), "J1", {"1": "VIN", "2": "GND"})
    b.wire(u, "U1", {"VIN": "VIN", "OUTPUT": "SW", "GND": "GND", "FEEDBACK": "+5V", "ON/OFF": "GND"})
    b.wire(C_pol("470uF", 35, "Capacitor_SMD:CP_Elec_10x10", mpn="RVT1V471M1010", datasheet="https://www.lcsc.com/datasheet/C976030.pdf",
                 source={"ratings": "LCSC listing"}), "C1", {"1": "VIN", "2": "GND"})
    b.wire(D("SS34", "Diode_SMD:D_SMA", v_rrm=40, i_f=3, kind="D_Schottky", manufacturer="MDD", datasheet="https://www.lcsc.com/datasheet/C8678.pdf",
             source={"ratings": "SS34 DS"}), "D1", {"K": "SW", "A": "GND"})
    b.wire(L("33uH", "Inductor_SMD:L_Changjiang_FXL0630", i_max=1.8, mpn="FXL0630-330-M", manufacturer="cjiang", datasheet="https://www.szcjcoil.com/",
             source={"ratings": "FXL0630 table"}), "L1", {"1": "SW", "2": "+5V"})
    b.wire(C_pol("220uF", 16, "Capacitor_SMD:CP_Elec_8x10", mpn="RVT1C221M0810", datasheet="https://www.lcsc.com/",
                 source={"ratings": "LCSC listing"}), "C2", {"1": "+5V", "2": "GND"})
    b.wire(hdr(2), "J2", {"1": "+5V", "2": "GND"})
'''),
    dict(id='ok_antiparallel_leds', wrong=False,
         why="antiparallel pair on purpose: each LED clamps the other's reverse voltage to its forward drop; about 4 mA",
         find=[],
         body='''    a, z, m = net("IO_A", 0, 3.4, external=True), net("IO_B", 0, 3.4, external=True), net("LED_M", 0, 3.4)
    b.wire(hdr(4), "J1", {"1": "IO_A", "2": "IO_B", "3": "GND", "4": "GND"}, notes="both low = off, A high = red, B high = green")
    b.wire(R("330"), "R1", {"1": "IO_A", "2": "LED_M"}, p_diss=0.01)
    b.wire(LED("red"), "D1", {"A": "LED_M", "K": "IO_B"}, v_across=2.4)
    b.wire(LED("green"), "D2", {"A": "IO_B", "K": "LED_M"}, v_across=2.4)
'''),
    dict(id='ok_back_to_back_pmos', wrong=False,
         why='common-source pair: the body diodes oppose, so the switch blocks in both directions; -12 V Vgs on a 20 V gate',
         find=[],
         body='''    q = PMOS("AO3407A", "Package_TO_SOT_SMD:SOT-23", vds=30, vgs=20, i_d=4.2, pinmap=PINMAP_SOT23_FET, manufacturer="Alpha & Omega",
             datasheet="https://www.aosmd.com/res/datasheets/AO3407A.pdf", source={"pinmap": "DS: 1 G, 2 S, 3 D", "ratings": "DS abs max"})
    n = NMOS("2N7002", "Package_TO_SOT_SMD:SOT-23", vds=60, vgs=20, i_d=0.115, pinmap=PINMAP_SOT23_FET, manufacturer="onsemi", datasheet="https://www.onsemi.com/pdf/datasheet/2n7002-d.pdf",
             source={"pinmap": "DS: 1 G, 2 S, 3 D", "ratings": "DS abs max"})
    a, z = net("SUPPLY_A", 0, 13.2, "power", 1, external=True), net("SUPPLY_B", 0, 13.2, "power", 1, external=True)
    s, g = net("SRC", 0, 13.2, "power", 1), net("GATE", 0, 13.2)
    ctl = net("CTL", 0, 5.0, external=True)
    b.wire(hdr(2), "J1", {"1": "SUPPLY_A", "2": "GND"})
    b.wire(hdr(2), "J2", {"1": "SUPPLY_B", "2": "GND"})
    b.wire(hdr(2), "J3", {"1": "CTL", "2": "GND"})
    b.wire(q, "Q1", {"D": "SUPPLY_A", "S": "SRC", "G": "GATE"})
    b.wire(q, "Q2", {"D": "SUPPLY_B", "S": "SRC", "G": "GATE"})
    b.wire(R("100k"), "R1", {"1": "SRC", "2": "GATE"}, notes="off by default")
    b.wire(n, "Q3", {"D": "GATE", "S": "GND", "G": "CTL"}, i_through=0.001)
    b.wire(R("100k"), "R2", {"1": "CTL", "2": "GND"})
'''),
    dict(id='ok_buck_enable_floating', wrong=False,
         why='EN is left open on purpose: an internal source enables the part; divider gives 3.33 V',
         find=[],
         body='''    u = IC("MP1584EN-LF-Z", manufacturer="MPS", footprint="Package_SO:SOIC-8-1EP_3.9x4.9mm_P1.27mm_EP2.29x3mm",
           datasheet="https://www.monolithicpower.com/en/mp1584.html", description="28 V 3 A buck",
           pins=[PinDef(1, "SW", "output"), PinDef(2, "EN", "input"), PinDef(3, "COMP", "passive"), PinDef(4, "FB", "input"),
                 PinDef(5, "GND", "power_in"), PinDef(6, "FREQ", "passive"), PinDef(7, "VIN", "power_in"),
                 PinDef(8, "BST", "passive"), PinDef(9, "EP", "power_in")],
           ratings=Ratings(limits=[VLimit(("VIN", "SW"), ("GND",), 30, v_rec=28), VLimit(("BST",), ("SW",), 6, derate=False)]),
           source={"pins": "MP1584 DS pin functions", "ratings": "MP1584 DS abs max"})
    vin = net("VIN", 0, 15, "power", 1.0, external=True)
    v33 = net("+3V3", 0, 3.4, "power", 1.0)
    sw = net("SW", -0.6, 15, "switching", 1.2)
    d.domain("BSTD", ref="SW", kind="elv")
    bst = d.net("BST", domain="BSTD", v=(0, 5.2), kind="signal")
    fb, comp, cz, freq = net("FB", 0, 0.9, "analog"), net("COMP", 0, 2.1, "analog"), net("COMP_Z", 0, 2.1, "analog"), net("FREQ", 0, 1.5, "analog")
    b.wire(hdr(2), "J1", {"1": "VIN", "2": "GND"})
    b.wire(u, "U1", {"SW": "SW", "COMP": "COMP", "FB": "FB", "GND": "GND", "EP": "GND", "FREQ": "FREQ", "VIN": "VIN", "BST": "BST"},
           nc=["EN"], nc_reason="EN floating = enabled (internal 1 uA pull-up, DS)")
    b.wire(C("10u", 25, "1206", dielectric="X5R"), "C1", {"1": "VIN", "2": "GND"})
    b.wire(C("100n", 50), "C2", {"1": "VIN", "2": "GND"})
    b.wire(C("100n", 25), "C3", {"1": "BST", "2": "SW"})
    b.wire(L("10uH", "Inductor_SMD:L_Changjiang_FXL0630", i_max=3.8, i_sat=4.9, mpn="FXL0630-100-M", manufacturer="cjiang", datasheet="https://www.szcjcoil.com/",
             source={"ratings": "FXL0630 table"}), "L1", {"1": "SW", "2": "+3V3"})
    b.wire(D("SS34", "Diode_SMD:D_SMA", v_rrm=40, i_f=3, kind="D_Schottky", manufacturer="MDD", datasheet="https://www.lcsc.com/datasheet/C8678.pdf",
             source={"ratings": "SS34 DS"}), "D1", {"K": "SW", "A": "GND"})
    b.wire(C("22u", 10, "1210", dielectric="X5R"), "C4", {"1": "+3V3", "2": "GND"})
    b.wire(C("22u", 10, "1210", dielectric="X5R"), "C5", {"1": "+3V3", "2": "GND"})
    b.wire(R("68k"), "R3", {"1": "COMP", "2": "COMP_Z"})
    b.wire(C("150p", 50, dielectric="C0G"), "C6", {"1": "COMP_Z", "2": "GND"})
    b.wire(R("200k"), "R4", {"1": "FREQ", "2": "GND"})
    b.wire(R("31.6k"), "R1", {"1": "+3V3", "2": "FB"}, notes="FB 0.8 V")
    b.wire(R("10k"), "R2", {"1": "FB", "2": "GND"})
    b.wire(hdr(2), "J2", {"1": "+3V3", "2": "GND"})
'''),
    dict(id='ok_comparator_with_hysteresis', wrong=False,
         why='feedback from output to the non-inverting input is intended: a comparator with hysteresis (about 75 mV at the input)',
         find=[],
         body='''    u = IC("TLV7031DBVR", manufacturer="Texas Instruments", footprint="Package_TO_SOT_SMD:SOT-23-5", datasheet="https://www.ti.com/lit/ds/symlink/tlv7031.pdf", description="push-pull comparator",
           pins=[PinDef(1, "OUT", "output"), PinDef(2, "V-", "power_in"), PinDef(3, "IN+", "input"), PinDef(4, "IN-", "input"), PinDef(5, "V+", "power_in")],
           ratings=Ratings(limits=[VLimit(("V+", "IN+", "IN-"), ("V-",), 7, v_rec=6.5)]), source={"pins": "TLV7031 DS Table 4-1", "ratings": "DS 5.1"})
    net("+3V3", 0, 3.4, "power", 0.01, external=True), net("VBAT", 0, 4.3, "power", 0.01, external=True)
    net("INP", 0, 2.4, "analog"), net("REF", 0, 1.7, "analog"), net("BAT_OK", 0, 3.4, external=True)
    b.wire(hdr(4), "J1", {"1": "+3V3", "2": "VBAT", "3": "BAT_OK", "4": "GND"})
    b.wire(R("100k"), "R1", {"1": "VBAT", "2": "INP"})
    b.wire(R("100k"), "R2", {"1": "INP", "2": "GND"})
    b.wire(R("2.2M"), "R3", {"1": "BAT_OK", "2": "INP"}, notes="hysteresis")
    b.wire(R("100k"), "R4", {"1": "+3V3", "2": "REF"})
    b.wire(R("100k"), "R5", {"1": "REF", "2": "GND"})
    b.wire(u, "U1", {"OUT": "BAT_OK", "V-": "GND", "V+": "+3V3", "IN+": "INP", "IN-": "REF"})
    b.wire(C("100n", 16), "C1", {"1": "+3V3", "2": "GND"})
'''),
    dict(id='ok_dual_diode_or', wrong=False,
         why='common-cathode part, supplies on the anodes',
         find=[],
         body='''    bat = IC("BAT54CLT1G", manufacturer="onsemi", footprint="Package_TO_SOT_SMD:SOT-23", category="diode", datasheet="https://www.onsemi.com/pdf/datasheet/bat54clt1-d.pdf",
             description="dual Schottky, common cathode", pins=[PinDef(1, "A1", "passive"), PinDef(2, "A2", "passive"), PinDef(3, "K", "passive")],
             ratings=Ratings(limits=[VLimit(("K",), ("A1", "A2"), 30)], pin_i_max={"A1": 0.2, "A2": 0.2, "K": 0.2}), source={"pins": "BAT54 DS pinout", "ratings": "BAT54 DS"})
    usb = net("USB_5V", 0, 5.25, "power", 0.1, external=True)
    aux = net("AUX_5V", 0, 5.25, "power", 0.1, external=True)
    v = net("V_OR", 0, 5.25, "power", 0.1)
    b.wire(hdr(2), "J1", {"1": "USB_5V", "2": "GND"})
    b.wire(hdr(2), "J2", {"1": "AUX_5V", "2": "GND"})
    b.wire(bat, "D1", {"A1": "USB_5V", "A2": "AUX_5V", "K": "V_OR"}, notes="diode OR of two 5 V supplies")
    b.wire(C("10u", 16, "0805", dielectric="X5R"), "C1", {"1": "V_OR", "2": "GND"})
    b.wire(hdr(2), "J3", {"1": "V_OR", "2": "GND"})
'''),
    dict(id='ok_enable_through_resistor', wrong=False,
         why='EN pulled to the input through 100 k: the enable input draws microamperes and sits well above 1.5 V',
         find=[],
         edits=[('cout = pwr.add(C("1u", 16, "0603"))', 'cout = pwr.add(C("1u", 16, "0603"))\n    ren = pwr.add(R("100k", "0603"))\n    en = pwr.net("LDO_EN", v=(0, 5.5))\n    en.connect(ren[2], u["EN"])'), ('u["VIN"], u["EN"], cin[1]', 'u["VIN"], ren[1], cin[1]')]),
    dict(id='ok_esd_channels_in_any_order', wrong=False,
         why='the two protection channels are identical, so D- on I/O 1 is as good as D+',
         find=[],
         body='''    usb = PartDef(symbol="Connector:USB_B_Micro", footprint="Connector_USB:USB_Micro-B_Molex-105017-0001", mpn="105017-0001", manufacturer="Molex", category="connector",
                  value="USB micro-B", datasheet="https://www.molex.com/", ratings=Ratings(v_max=30, i_max=1.8), source={"ratings": "Molex 105017"})
    esd = IC("PRTR5V0U2X,215", manufacturer="Nexperia", footprint="Package_TO_SOT_SMD:SOT-143", datasheet="https://assets.nexperia.com/documents/data-sheet/PRTR5V0U2X.pdf", category="tvs",
             pins=[PinDef(1, "GND", "passive"), PinDef(2, "IO1", "passive"), PinDef(3, "IO2", "passive"), PinDef(4, "VCC", "passive")],
             ratings=Ratings(limits=[VLimit(("VCC", "IO1", "IO2"), ("GND",), 5.5, v_rec=5.5)]), source={"pins": "PRTR5V0U2X DS pinning", "ratings": "DS"})
    ch = IC("CH340C", None, "Package_SO:SOIC-16_3.9x9.9mm_P1.27mm", manufacturer="WCH", symbol="Interface_USB:CH340C", datasheet="https://www.wch-ic.com/", source={"ratings": "CH340 DS"},
            ratings=Ratings(limits=[VLimit(("VCC",), ("GND",), 6, v_rec=5.5)]))
    vbus = net("VBUS", 0, 5.25, "power", 0.1, external=True)
    v3 = net("CH_V3", 0, 3.4, "power")
    dp, dm = net("USB_DP", 0, 3.6, external=True), net("USB_DM", 0, 3.6, external=True)
    tx, rx = net("UART_TX", 0, 5.25), net("UART_RX", 0, 5.25)
    b.wire(usb, "J1", {"VBUS": "VBUS", "D+": "USB_DP", "D-": "USB_DM", "GND": "GND", "Shield": "GND"}, nc=["ID"], nc_reason="device: ID open")
    b.wire(esd, "U2", {"GND": "GND", "VCC": "VBUS", "IO1": "USB_DM", "IO2": "USB_DP"})
    b.wire(ch, "U1", {"UD+": "USB_DP", "UD-": "USB_DM", "GND": "GND", "VCC": "VBUS", "V3": "CH_V3", "TXD": "UART_TX", "RXD": "UART_RX"},
           nc=["9", "10", "11", "12", "13", "14", "15"], nc_reason="modem signals unused (CH340 DS: may be left open)")
    b.wire(C("100n", 16), "C1", {"1": "CH_V3", "2": "GND"})
    b.wire(C("100n", 16), "C2", {"1": "VBUS", "2": "GND"})
    b.wire(C("10u", 16, "0805", dielectric="X5R"), "C3", {"1": "VBUS", "2": "GND"})
    b.wire(hdr(3), "J2", {"1": "UART_TX", "2": "UART_RX", "3": "GND"})
'''),
    dict(id='ok_fixed_buck_direct_feedback', wrong=False,
         why='no divider and an open EN are the datasheet connection of the fixed version',
         find=[],
         body='''    u = IC("AP63203WU-7", manufacturer="Diodes Inc.", footprint="Package_TO_SOT_SMD:TSOT-23-6", datasheet="https://www.diodes.com/assets/Datasheets/AP63200-AP63201-AP63203-AP63205.pdf",
           description="3.8-32 V 2 A synchronous buck",
           pins=[PinDef(1, "FB", "input"), PinDef(2, "EN", "input"), PinDef(3, "VIN", "power_in"), PinDef(4, "GND", "power_in"),
                 PinDef(5, "SW", "output"), PinDef(6, "BST", "passive")],
           ratings=Ratings(limits=[VLimit(("VIN", "EN", "SW"), ("GND",), 35, v_rec=32), VLimit(("FB",), ("GND",), 6), VLimit(("BST",), ("SW",), 6, derate=False)]),
           source={"pins": "AP63203 DS pin descriptions", "ratings": "AP63203 DS abs max"})
    vin = net("VIN", 0, 15, "power", 1.0, external=True)
    v33 = net("+3V3", 0, 3.4, "power", 1.5)
    sw = net("SW", -0.6, 15, "switching", 1.5)
    d.domain("BSTD", ref="SW", kind="elv")
    bst = d.net("BST", domain="BSTD", v=(0, 5.2), kind="signal")
    b.wire(hdr(2), "J1", {"1": "VIN", "2": "GND"})
    b.wire(u, "U1", {"FB": "+3V3", "VIN": "VIN", "GND": "GND", "SW": "SW", "BST": "BST"}, nc=["EN"], nc_reason="EN open = enabled (internal pull-up, DS)")
    b.wire(C("10u", 25, "1206", dielectric="X5R"), "C1", {"1": "VIN", "2": "GND"})
    b.wire(C("100n", 25), "C2", {"1": "BST", "2": "SW"})
    b.wire(L("4.7uH", "Inductor_SMD:L_Changjiang_FNR4030S", i_max=2.0, i_sat=2.9, mpn="FNR4030S4R7MT", manufacturer="cjiang", datasheet="https://www.szcjcoil.com/",
             source={"ratings": "FNR4030S table"}), "L1", {"1": "SW", "2": "+3V3"})
    b.wire(C("22u", 10, "1210", dielectric="X5R"), "C3", {"1": "+3V3", "2": "GND"})
    b.wire(C("22u", 10, "1210", dielectric="X5R"), "C4", {"1": "+3V3", "2": "GND"})
    b.wire(hdr(2), "J2", {"1": "+3V3", "2": "GND"})
'''),
    dict(id='ok_ldo_1117_tab_output', wrong=False,
         why='correct 1117: tab and pin 2 are the output, 1.7 V headroom, 0.5 W, 22 uF tantalum',
         find=[],
         body='''    u = IC("AMS1117-3.3", manufacturer="AMS", footprint="Package_TO_SOT_SMD:SOT-223-3_TabPin2", datasheet="https://www.lcsc.com/", description="1 A LDO 3.3 V",
           pins=[PinDef(1, "GND", "power_in"), PinDef(2, "OUT", "power_out"), PinDef(3, "IN", "power_in")],
           ratings=Ratings(limits=[VLimit(("IN",), ("GND",), 15)]), source={"pins": "datasheet pin configuration", "ratings": "datasheet abs max"})
    vin = net("VIN", 0, 5.5, "power", 0.3, external=True)
    vo = net("VOUT", 0, 3.4, "power", 0.3)
    b.wire(hdr(2), "J1", {"1": "VIN", "2": "GND"})
    b.wire(u, "U1", {"IN": "VIN", "OUT": "VOUT", "GND": "GND"})
    b.wire(C_pol("22uF", 35, "Capacitor_Tantalum_SMD:CP_EIA-7343-31_Kemet-D", mpn="TAJD226K035RNJ", manufacturer="AVX", datasheet="https://www.lcsc.com/", source={"ratings": "TAJ table"}), "C1", {"1": "VIN", "2": "GND"})
    b.wire(C_pol("22uF", 16, "Capacitor_Tantalum_SMD:CP_EIA-6032-28_Kemet-C", mpn="TAJC226K016RNJ", manufacturer="AVX", datasheet="https://www.lcsc.com/", source={"ratings": "TAJ table"}), "C2", {"1": "VOUT", "2": "GND"})
    b.wire(hdr(2), "J2", {"1": "VOUT", "2": "GND"})
'''),
    dict(id='ok_ldo_alternate_pin_names', wrong=False,
         why="same pads and nets, other makers' names for the pins (IN, VSS, CE, VO)",
         find=[],
         edits=[('PinDef(1, "VIN", "power_in"), PinDef(2, "GND", "power_in"), PinDef(3, "EN", "input")', 'PinDef(1, "IN", "power_in"), PinDef(2, "VSS", "power_in"), PinDef(3, "CE", "input")'), ('PinDef(5, "VOUT", "power_out")', 'PinDef(5, "VO", "power_out")'), ('VLimit(("VIN",), ("GND",), 6.5)', 'VLimit(("IN",), ("VSS",), 6.5)'), ('u["GND"], cin[2]', 'u["VSS"], cin[2]'), ('u["VIN"], u["EN"], cin[1]', 'u["IN"], u["CE"], cin[1]'), ('u["VOUT"], cout[1]', 'u["VO"], cout[1]'), ('near(cin, u["VIN"]', 'near(cin, u["IN"]')]),
    dict(id='ok_ldo_tsot_footprint', wrong=False,
         why='TSOT-23-5 has the same pin order, 0.95 mm pitch and row spacing as SOT-25 / SOT-23-5; only the body height differs',
         find=[],
         edits=[('Package_TO_SOT_SMD:SOT-23-5', 'Package_TO_SOT_SMD:TSOT-23-5')]),
    dict(id='ok_led_resistor_in_cathode_leg', wrong=False,
         why='a series resistor limits the LED current on either side of the LED',
         find=[],
         edits=[('v33.connect(rl[1])', 'v33.connect(led["A"])'), ('a.connect(rl[2], led["A"])', 'a.connect(led["K"], rl[1])'), ('led = drv.add(LED("green"))', 'led = drv.add(LED("green"), i_through=0.009)'), ('k.connect(led["K"], q["D"])', 'k.connect(rl[2], q["D"])')]),
    dict(id='ok_liion_charger', wrong=False,
         why='4.2 V charger on a 4.2 V cell, 500 mA = C/2, LED sunk by STAT',
         find=[],
         body='''    u = IC("MCP73831T-2ACI/OT", manufacturer="Microchip", footprint="Package_TO_SOT_SMD:SOT-23-5", datasheet="https://ww1.microchip.com/downloads/en/DeviceDoc/MCP73831-Family-Data-Sheet-DS20001984H.pdf",
           description="single-cell lithium charger", pins=[PinDef(1, "STAT", "tri_state"), PinDef(2, "VSS", "power_in"), PinDef(3, "VBAT", "power_out"), PinDef(4, "VDD", "power_in"), PinDef(5, "PROG", "passive")],
           ratings=Ratings(limits=[VLimit(("VDD",), ("VSS",), 7, v_rec=6), VLimit(("VBAT", "STAT", "PROG"), ("VSS",), 7)]), source={"pins": "DS20001984 SOT-23-5", "ratings": "DS abs max"})
    vbus = net("VBUS", 0, 5.25, "power", 0.6, external=True)
    cell = net("CELL_P", 3.0, 4.25, "power", 0.5, external=True, notes="1S Li-ion cell, 4.2 V, 1000 mAh")
    prog, st, la = net("PROG", 0, 1.1, "analog"), net("STAT", 0, 5.25), net("LED_A", 0, 5.25)
    b.wire(hdr(2), "J1", {"1": "VBUS", "2": "GND"})
    b.wire(Conn(2, "Connector_JST:JST_PH_B2B-PH-K_1x02_P2.00mm_Vertical", i_max=2, v_max=100, mpn="B2B-PH-K-S", manufacturer="JST", datasheet="https://www.jst-mfg.com/product/pdf/eng/ePH.pdf", source={"ratings": "JST PH"}),
           "J2", {"1": "CELL_P", "2": "GND"}, notes="1S Li-ion cell, 4.2 V, 1000 mAh")
    b.wire(u, "U1", {"STAT": "STAT", "VSS": "GND", "VBAT": "CELL_P", "VDD": "VBUS", "PROG": "PROG"})
    b.wire(R("2k"), "R1", {"1": "PROG", "2": "GND"}, notes="500 mA")
    b.wire(R("1k"), "R2", {"1": "VBUS", "2": "LED_A"}, p_diss=0.01)
    b.wire(LED("red"), "D1", {"A": "LED_A", "K": "STAT"}, v_across=2.2)
    b.wire(C("4.7u", 16, "0805"), "C1", {"1": "VBUS", "2": "GND"})
    b.wire(C("4.7u", 16, "0805"), "C2", {"1": "CELL_P", "2": "GND"})
'''),
    dict(id='ok_logic_level_fet', wrong=False,
         why='logic-level FET, 4.5 V specified RDS(on), low-side with flyback diode',
         find=['part.package_vs_library'],
         body='''    q = NMOS("IRLB8721PBF", "Package_TO_SOT_THT:TO-220-3_Vertical", vds=30, vgs=20, i_d=62, pinmap=PINMAP_TO220_FET, manufacturer="Infineon",
             datasheet="https://www.infineon.com/", source={"pinmap": "DS: 1 G, 2 D, 3 S", "ratings": "DS abs max"})
    v12 = net("+12V", 0, 13.2, "power", 5, external=True)
    ctl = net("CTL", 0, 5.0, external=True)
    g = net("GATE", 0, 5.0)
    b.wire(Conn(2, SCREW, i_max=10, v_max=250), "J1", {"1": "+12V", "2": "GND"})
    b.wire(hdr(2), "J2", {"1": "CTL", "2": "GND"}, notes="5.0 V GPIO from the controller")
    b.wire(R("100"), "R1", {"1": "CTL", "2": "GATE"}, p_diss=0.001, notes="gate resistor, no DC current")
    b.wire(R("100k"), "R2", {"1": "GATE", "2": "GND"})

    m = net("MOTOR_N", -0.3, 14, "switching", 5)
    b.wire(q, "Q1", {"G": "GATE", "D": "MOTOR_N", "S": "GND"})
    b.wire(Conn(2, SCREW, i_max=10, v_max=250), "J3", {"1": "+12V", "2": "MOTOR_N"}, notes="12 V 4 A pump")
    b.wire(D("SS54", "Diode_SMD:D_SMC", v_rrm=40, i_f=5, kind="D_Schottky", datasheet="https://www.lcsc.com/", source={"ratings": "SS54 DS"}), "D1", {"K": "+12V", "A": "MOTOR_N"}, i_through=2)
'''),
    dict(id='ok_mosfet_level_shifter', wrong=False,
         why='the standard bidirectional translator: gate on the low rail, source on the low side, no gate pull-down and no source ground',
         find=[],
         body='''    q = NMOS("BSS138", "Package_TO_SOT_SMD:SOT-23", vds=50, vgs=20, i_d=0.22, pinmap=PINMAP_SOT23_FET, manufacturer="onsemi", datasheet="https://www.onsemi.com/pdf/datasheet/bss138-d.pdf",
             source={"pinmap": "DS: 1 G, 2 S, 3 D", "ratings": "DS abs max"})
    net("+3V3", 0, 3.4, "power", 0.05, external=True), net("+5V", 0, 5.25, "power", 0.05, external=True)
    for n in ("SDA", "SCL"):
        net(n + "_3V3", 0, 3.4, external=True), net(n + "_5V", 0, 5.25, external=True)
    b.wire(hdr(4), "J1", {"1": "+3V3", "2": "SDA_3V3", "3": "SCL_3V3", "4": "GND"})
    b.wire(hdr(4), "J2", {"1": "+5V", "2": "SDA_5V", "3": "SCL_5V", "4": "GND"})
    for i, n in enumerate(("SDA", "SCL")):
        b.wire(q, f"Q{i + 1}", {"G": "+3V3", "S": n + "_3V3", "D": n + "_5V"})
        b.wire(R("4.7k"), f"R{2 * i + 1}", {"1": "+3V3", "2": n + "_3V3"})
        b.wire(R("4.7k"), f"R{2 * i + 2}", {"1": "+5V", "2": n + "_5V"})
'''),
    dict(id='ok_pmos_high_side_with_npn', wrong=False,
         why='gate swings 12 V to 1.1 V through the NPN; -12 V on a 20 V gate',
         find=[],
         body='''    q = PMOS("AO3407A", "Package_TO_SOT_SMD:SOT-23", vds=30, vgs=20, i_d=4.2, pinmap=PINMAP_SOT23_FET, manufacturer="Alpha & Omega",
             datasheet="https://www.aosmd.com/res/datasheets/AO3407A.pdf", source={"pinmap": "DS: 1 G, 2 S, 3 D", "ratings": "DS abs max"})
    v12 = net("+12V", 0, 13.2, "power", 1, external=True)
    out = net("OUT_12V", 0, 13.2, "power", 1)
    ctl = net("CTL", 0, 3.4, external=True)
    b.wire(hdr(2), "J1", {"1": "+12V", "2": "GND"})
    b.wire(hdr(2), "J2", {"1": "CTL", "2": "GND"}, notes="3.3 V GPIO")
    b.wire(hdr(2), "J3", {"1": "OUT_12V", "2": "GND"}, notes="12 V 1 A load")

    g = net("GATE", 0, 13.2)
    cn, bn = net("PULL", 0, 13.2), net("BASE", 0, 0.9)
    b.wire(R("10k"), "R1", {"1": "+12V", "2": "GATE"}, notes="off by default")
    b.wire(R("1k"), "R2", {"1": "GATE", "2": "PULL"}, p_diss=0.0015)
    b.wire(NPN("MMBT3904LT1G", "Package_TO_SOT_SMD:SOT-23", vce=40, i_c=0.2, pinmap=PINMAP_SOT23_BJT, manufacturer="onsemi", datasheet="https://www.onsemi.com/pdf/datasheet/mmbt3904lt1-d.pdf",
               source={"pinmap": "DS: 1 B, 2 E, 3 C", "ratings": "DS"}), "Q2", {"B": "BASE", "C": "PULL", "E": "GND"})
    b.wire(R("10k"), "R3", {"1": "CTL", "2": "BASE"})
    b.wire(R("100k"), "R4", {"1": "BASE", "2": "GND"})
    b.wire(q, "Q1", {"G": "GATE", "S": "+12V", "D": "OUT_12V"})
'''),
    dict(id='ok_relay_driver', wrong=False,
         why='2.4 mA base for 80 mA collector (hFE min 120), flyback diode the right way round',
         find=[],
         body='''    rly = PartDef(mpn="G5LE-1 DC5", manufacturer="Omron", symbol="Relay:G5LE-1", footprint="Relay_THT:Relay_SPDT_Omron-G5LE-1", category="relay",
                  value="G5LE-1 DC5", pin_names={"1": "COM", "2": "COIL_B", "3": "NO", "4": "NC", "5": "COIL_A"}, datasheet="https://omronfs.omron.com/en_US/ecb/products/pdf/en-g5le.pdf",
                  description="SPDT relay, 5 V 80 mA coil", ratings=Ratings(limits=[VLimit(("COIL_A",), ("COIL_B",), 6.5)], pin_i_max={"COM": 10, "NO": 10, "NC": 10}),
                  source={"pin_names": "G5LE DS terminal arrangement", "ratings": "G5LE DS coil and contact ratings"})
    npn = NPN("S8050", "Package_TO_SOT_SMD:SOT-23", vce=25, i_c=0.5, pinmap=PINMAP_SOT23_BJT, manufacturer="JSCJ", datasheet="https://www.lcsc.com/",
              source={"pinmap": "DS: 1 B, 2 E, 3 C", "ratings": "DS abs max"})
    v5 = net("+5V", 0, 5.25, "power", 0.2, external=True)
    coil = net("COIL_N", 0, 6.0, "switching", 0.08)
    ctl = net("CTL", 0, 3.4, external=True)
    com, no, ncc = (net(n, 0, 30, "power", 5, external=True) for n in ("COM", "NO", "NC"))
    b.wire(hdr(3), "J1", {"1": "+5V", "2": "CTL", "3": "GND"}, notes="3.3 V GPIO on pin 2")
    b.wire(Conn(3, "TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-3-5.08_1x03_P5.08mm_Horizontal", i_max=10, v_max=250), "J2", {"1": "COM", "2": "NO", "3": "NC"})
    b.wire(rly, "K1", {"COM": "COM", "NO": "NO", "NC": "NC", "COIL_A": "+5V", "COIL_B": "COIL_N"})
    base = net("BASE", 0, 0.95)
    b.wire(R("1k"), "R1", {"1": "CTL", "2": "BASE"})
    b.wire(R("10k"), "R2", {"1": "BASE", "2": "GND"})
    b.wire(npn, "Q1", {"B": "BASE", "C": "COIL_N", "E": "GND"})
    b.wire(D("1N4148W-E3-08", "Diode_SMD:D_SOD-123", v_rrm=75, i_f=0.15, manufacturer="Vishay", datasheet="https://www.vishay.com/docs/85748/1n4148w.pdf", source={"ratings": "DS"}), "D1", {"K": "+5V", "A": "COIL_N"})
'''),
    dict(id='ok_reverse_polarity_pmos', wrong=False,
         why='drain to the supply and source to the load is right here: the body diode starts it, Vgs = -5 V enhances it, a reversed input is blocked',
         find=[],
         body='''    q = PMOS("AO3401A", "Package_TO_SOT_SMD:SOT-23", vds=30, vgs=12, i_d=4, pinmap=PINMAP_SOT23_FET, manufacturer="Alpha & Omega",
             datasheet="https://www.aosmd.com/res/datasheets/AO3401A.pdf", source={"pinmap": "DS: 1 G, 2 S, 3 D", "ratings": "DS abs max"})
    d.domain("RAWD", ref="GND", kind="selv")
    raw = d.net("RAW_5V", domain="RAWD", v=(-5.5, 5.5), kind="power", i_max=1, external=True)
    v5 = net("+5V", 0, 5.5, "power", 1)
    d.v_rel(raw, v5, -5.5, 0.7, why="reverse-polarity PMOS")
    b.wire(hdr(2), "J1", {"1": "RAW_5V", "2": "GND"})
    b.wire(q, "Q1", {"D": "RAW_5V", "S": "+5V", "G": "GND"}, notes="drain on the input on purpose")
    b.wire(C("10u", 16, "0805", dielectric="X5R"), "C1", {"1": "+5V", "2": "GND"})
    b.wire(hdr(2), "J2", {"1": "+5V", "2": "GND"})
'''),
    dict(id='ok_ttl_input_threshold', wrong=False,
         why='AHCT inputs have TTL thresholds (VIH 2.0 V) at 5 V, made for this job',
         find=[],
         body='''    buf = PartDef(symbol="74xGxx:74AHCT1G125", footprint="Package_TO_SOT_SMD:SOT-23-5", mpn="SN74AHCT1G125DBVR", manufacturer="Texas Instruments", category="ic", value="74AHCT1G125",
                  pin_names={"1": "~{OE}", "2": "A", "4": "Y"}, datasheet="https://www.ti.com/", ratings=Ratings(limits=[VLimit(("VCC", "A", "~{OE}"), ("GND",), 7, v_rec=5.5)]),
                  source={"pins": "DBV pinout", "pin_names": "DS pin functions: 1 OE, 2 A, 4 Y", "ratings": "DS abs max"}, description="single bus buffer")
    v5 = net("+5V", 0, 5.25, "power", 2, external=True)
    di = net("DATA_3V3", 0, 3.3, external=True)
    do, dout = net("DATA_5V", 0, 5.25), net("DATA_OUT", 0, 5.25, external=True)
    b.wire(hdr(3), "J1", {"1": "+5V", "2": "DATA_3V3", "3": "GND"}, notes="data from an ESP32 (VOH about 3.0-3.3 V)")
    b.wire(buf, "U1", {"~{OE}": "GND", "A": "DATA_3V3", "GND": "GND", "Y": "DATA_5V", "VCC": "+5V"}, notes="level shifter for WS2812 data")
    b.wire(C("100n", 16), "C1", {"1": "+5V", "2": "GND"})
    b.wire(R("330"), "R1", {"1": "DATA_5V", "2": "DATA_OUT"}, p_diss=0.01)
    b.wire(hdr(3), "J2", {"1": "+5V", "2": "DATA_OUT", "3": "GND"})
'''),
    dict(id='ok_usbc_sink', wrong=False,
         why='separate 5.1 k Rd on each CC pin',
         find=[],
         body='''    j = PartDef(symbol="Connector:USB_C_Receptacle_PowerOnly_6P", footprint="Connector_USB:USB_C_Receptacle_GCT_USB4125-xx-x_6P_TopMnt_Horizontal", mpn="USB4125-GF-A",
                manufacturer="GCT", category="connector", value="USB-C", datasheet="https://gct.co/files/drawings/usb4125.pdf", ratings=Ratings(v_max=48, i_max=3), source={"ratings": "GCT USB4125"})
    ldo = IC("AP2112K-3.3TRG1", manufacturer="Diodes Inc.", footprint="Package_TO_SOT_SMD:SOT-23-5", datasheet="https://www.diodes.com/assets/Datasheets/AP2112.pdf",
             pins=[PinDef(1, "VIN", "power_in"), PinDef(2, "GND", "power_in"), PinDef(3, "EN", "input"), PinDef(4, "NC", "no_connect"), PinDef(5, "VOUT", "power_out")],
             ratings=Ratings(limits=[VLimit(("VIN", "EN"), ("GND",), 6.5)]), source={"pins": "AP2112 DS SOT-25", "ratings": "abs max"})
    vbus = net("VBUS", 0, 5.5, "power", 0.2, external=True)
    v33 = net("+3V3", 0, 3.4, "power", 0.2)
    cc1, cc2 = net("CC1", 0, 5.5, external=True), net("CC2", 0, 5.5, external=True)
    b.wire(j, "J1", {"VBUS": "VBUS", "GND": "GND", "SHIELD": "GND", "CC1": "CC1", "CC2": "CC2"}, notes="power sink")
    b.wire(R("5.1k"), "R1", {"1": "CC1", "2": "GND"})
    b.wire(R("5.1k"), "R2", {"1": "CC2", "2": "GND"})
    b.wire(ldo, "U1", {"VIN": "VBUS", "EN": "VBUS", "GND": "GND", "VOUT": "+3V3"}, nc=["NC"], nc_reason="NC (DS)")
    b.wire(C("1u", 16), "C1", {"1": "VBUS", "2": "GND"})
    b.wire(C("1u", 16), "C2", {"1": "+3V3", "2": "GND"})
    b.wire(hdr(2), "J2", {"1": "+3V3", "2": "GND"})
'''),
    dict(id='active_low_enable_tied_high', wrong=True,
         why='ON/OFF is active low (above 1.3 V shuts down): tied to VIN the regulator never starts',
         find=['circuit.enable_off'],
         body='''    u = IC("LM2596S-5.0/NOPB", manufacturer="Texas Instruments", footprint="Package_TO_SOT_SMD:TO-263-5_TabPin3",
           datasheet="https://www.ti.com/lit/ds/symlink/lm2596.pdf", description="3 A 150 kHz step-down, 5 V fixed",
           pins=[PinDef(1, "VIN", "power_in"), PinDef(2, "OUTPUT", "output"), PinDef(3, "GND", "power_in"),
                 PinDef(4, "FEEDBACK", "input"), PinDef(5, "ON/OFF", "input")],
           ratings=Ratings(limits=[VLimit(("VIN",), ("GND",), 45, v_rec=40), VLimit(("FEEDBACK", "ON/OFF"), ("GND",), 25)]),
           source={"pins": "LM2596 DS pin functions, KTT", "ratings": "LM2596 DS abs max"})
    vin = net("VIN", 0, 15, "power", 1.0, external=True)
    v5 = net("+5V", 0, 5.25, "power", 1.2)
    sw = net("SW", -0.6, 15, "switching", 1.2)
    b.wire(hdr(2), "J1", {"1": "VIN", "2": "GND"})
    b.wire(u, "U1", {"VIN": "VIN", "OUTPUT": "SW", "GND": "GND", "FEEDBACK": "+5V", "ON/OFF": "VIN"})
    b.wire(C_pol("470uF", 35, "Capacitor_SMD:CP_Elec_10x10", mpn="RVT1V471M1010", datasheet="https://www.lcsc.com/datasheet/C976030.pdf",
                 source={"ratings": "LCSC listing"}), "C1", {"1": "VIN", "2": "GND"})
    b.wire(D("SS34", "Diode_SMD:D_SMA", v_rrm=40, i_f=3, kind="D_Schottky", manufacturer="MDD", datasheet="https://www.lcsc.com/datasheet/C8678.pdf",
             source={"ratings": "SS34 DS"}), "D1", {"K": "SW", "A": "GND"})
    b.wire(L("33uH", "Inductor_SMD:L_Changjiang_FXL0630", i_max=1.8, mpn="FXL0630-330-M", manufacturer="cjiang", datasheet="https://www.szcjcoil.com/",
             source={"ratings": "FXL0630 table"}), "L1", {"1": "SW", "2": "+5V"})
    b.wire(C_pol("220uF", 16, "Capacitor_SMD:CP_Elec_8x10", mpn="RVT1C221M0810", datasheet="https://www.lcsc.com/",
                 source={"ratings": "LCSC listing"}), "C2", {"1": "+5V", "2": "GND"})
    b.wire(hdr(2), "J2", {"1": "+5V", "2": "GND"})
'''),
    dict(id='boost_ic_used_to_step_down', wrong=True,
         why='MT3608 is a boost: with 12 V in, L1 and D1 pass about 11.7 V straight to the 5 V output, the switch cannot lower it',
         find=['circuit.step_down_boost'],
         body='''    u = IC("MT3608", manufacturer="Aerosemi", footprint="Package_TO_SOT_SMD:SOT-23-6", datasheet="https://www.lcsc.com/datasheet/C84817.pdf",
           description="2 A DC-DC converter",
           pins=[PinDef(1, "SW", "passive"), PinDef(2, "GND", "power_in"), PinDef(3, "FB", "input"), PinDef(4, "EN", "input"),
                 PinDef(5, "IN", "power_in"), PinDef(6, "NC", "no_connect")],
           ratings=Ratings(limits=[VLimit(("IN", "EN"), ("GND",), 26, v_rec=24), VLimit(("SW",), ("GND",), 30), VLimit(("FB",), ("GND",), 6)]),
           source={"pins": "MT3608 DS p.2", "ratings": "MT3608 DS p.2"})
    vin = net("VIN", 0, 13.2, "power", 3.0, external=True)
    vout = net("VOUT", 0, 5.3, "power", 0.8)
    sw = net("SW", -0.3, 13.5, "switching", 0.8)
    fb = net("FB", 0, 0.7, "analog")
    b.wire(hdr(2), "J1", {"1": "VIN", "2": "GND"})
    b.wire(u, "U1", {"SW": "SW", "GND": "GND", "FB": "FB", "EN": "VIN", "IN": "VIN"}, nc=["NC"], nc_reason="NC (DS)")
    b.wire(C("22u", 25, "1210", dielectric="X5R"), "C1", {"1": "VIN", "2": "GND"})
    b.wire(L("10uH", "Inductor_SMD:L_Changjiang_FXL0630", i_max=3.8, i_sat=4.9, mpn="FXL0630-100-M", manufacturer="cjiang", datasheet="https://www.szcjcoil.com/", source={"ratings": "FXL0630 table"}), "L1", {"1": "VIN", "2": "SW"})
    b.wire(D("SS34", "Diode_SMD:D_SMA", v_rrm=40, i_f=3, kind="D_Schottky", manufacturer="MDD", datasheet="https://www.lcsc.com/datasheet/C8678.pdf",
             source={"ratings": "SS34 DS"}), "D1", {"A": "SW", "K": "VOUT"})
    b.wire(C("22u", 25, "1210", dielectric="X5R"), "C2", {"1": "VOUT", "2": "GND"})
    b.wire(R("73.2k"), "R1", {"1": "VOUT", "2": "FB"}, notes="FB 0.6 V")
    b.wire(R("10k"), "R2", {"1": "FB", "2": "GND"})
    b.wire(hdr(2), "J2", {"1": "VOUT", "2": "GND"})
'''),
    dict(id='boost_inductor_saturates', wrong=True,
         why='input current is 12 x 0.8 / (5 x 0.88) = 2.2 A average, twice the 1.12 A saturation rating (only the output current was compared): the inductor saturates and overheats',
         find=['circuit.inductor_current'],
         body='''    u = IC("MT3608", manufacturer="Aerosemi", footprint="Package_TO_SOT_SMD:SOT-23-6", datasheet="https://www.lcsc.com/datasheet/C84817.pdf",
           description="2 A boost converter",
           pins=[PinDef(1, "SW", "passive"), PinDef(2, "GND", "power_in"), PinDef(3, "FB", "input"), PinDef(4, "EN", "input"),
                 PinDef(5, "IN", "power_in"), PinDef(6, "NC", "no_connect")],
           ratings=Ratings(limits=[VLimit(("IN", "EN"), ("GND",), 26, v_rec=24), VLimit(("SW",), ("GND",), 30), VLimit(("FB",), ("GND",), 6)]),
           source={"pins": "MT3608 DS p.2", "ratings": "MT3608 DS p.2"})
    vin = net("VIN", 0, 5.25, "power", 3.0, external=True)
    vout = net("VOUT", 0, 12.4, "power", 0.8)
    sw = net("SW", -0.3, 13.5, "switching", 0.8)
    fb = net("FB", 0, 0.7, "analog")
    b.wire(hdr(2), "J1", {"1": "VIN", "2": "GND"})
    b.wire(u, "U1", {"SW": "SW", "GND": "GND", "FB": "FB", "EN": "VIN", "IN": "VIN"}, nc=["NC"], nc_reason="NC (DS)")
    b.wire(C("22u", 25, "1210", dielectric="X5R"), "C1", {"1": "VIN", "2": "GND"})
    b.wire(L("22uH", "Inductor_SMD:L_Changjiang_FXL0420", i_max=1.12, i_sat=1.12, mpn="FXL0420-220-M", manufacturer="cjiang", datasheet="https://www.szcjcoil.com/", source={"ratings": "FXL0420 table"}), "L1", {"1": "VIN", "2": "SW"})
    b.wire(D("SS34", "Diode_SMD:D_SMA", v_rrm=40, i_f=3, kind="D_Schottky", manufacturer="MDD", datasheet="https://www.lcsc.com/datasheet/C8678.pdf",
             source={"ratings": "SS34 DS"}), "D1", {"A": "SW", "K": "VOUT"})
    b.wire(C("22u", 25, "1210", dielectric="X5R"), "C2", {"1": "VOUT", "2": "GND"})
    b.wire(R("191k"), "R1", {"1": "VOUT", "2": "FB"}, notes="FB 0.6 V")
    b.wire(R("10k"), "R2", {"1": "FB", "2": "GND"})
    b.wire(hdr(2), "J2", {"1": "VOUT", "2": "GND"})
'''),
    dict(id='charger_voltage_for_other_chemistry', wrong=True,
         why='the -2 version charges to 4.20 V; a LiFePO4 cell must stop at 3.65 V, so it is overcharged every cycle',
         find=['circuit.output_voltage'],
         body='''    u = IC("MCP73831T-2ACI/OT", manufacturer="Microchip", footprint="Package_TO_SOT_SMD:SOT-23-5", datasheet="https://ww1.microchip.com/downloads/en/DeviceDoc/MCP73831-Family-Data-Sheet-DS20001984H.pdf",
           description="single-cell lithium charger", pins=[PinDef(1, "STAT", "tri_state"), PinDef(2, "VSS", "power_in"), PinDef(3, "VBAT", "power_out"), PinDef(4, "VDD", "power_in"), PinDef(5, "PROG", "passive")],
           ratings=Ratings(limits=[VLimit(("VDD",), ("VSS",), 7, v_rec=6), VLimit(("VBAT", "STAT", "PROG"), ("VSS",), 7)]), source={"pins": "DS20001984 SOT-23-5", "ratings": "DS abs max"})
    vbus = net("VBUS", 0, 5.25, "power", 0.6, external=True)
    cell = net("CELL_P", 2.5, 3.65, "power", 0.5, external=True, notes="1S LiFePO4 cell, 3.65 V maximum charge voltage")
    prog, st, la = net("PROG", 0, 1.1, "analog"), net("STAT", 0, 5.25), net("LED_A", 0, 5.25)
    b.wire(hdr(2), "J1", {"1": "VBUS", "2": "GND"})
    b.wire(Conn(2, "Connector_JST:JST_PH_B2B-PH-K_1x02_P2.00mm_Vertical", i_max=2, v_max=100, mpn="B2B-PH-K-S", manufacturer="JST", datasheet="https://www.jst-mfg.com/product/pdf/eng/ePH.pdf", source={"ratings": "JST PH"}),
           "J2", {"1": "CELL_P", "2": "GND"}, notes="1S LiFePO4 cell, 3.65 V maximum charge voltage")
    b.wire(u, "U1", {"STAT": "STAT", "VSS": "GND", "VBAT": "CELL_P", "VDD": "VBUS", "PROG": "PROG"})
    b.wire(R("2k"), "R1", {"1": "PROG", "2": "GND"}, notes="500 mA")
    b.wire(R("1k"), "R2", {"1": "VBUS", "2": "LED_A"}, p_diss=0.01)
    b.wire(LED("red"), "D1", {"A": "LED_A", "K": "STAT"}, v_across=2.2)
    b.wire(C("4.7u", 16, "0805"), "C1", {"1": "VBUS", "2": "GND"})
    b.wire(C("4.7u", 16, "0805"), "C2", {"1": "CELL_P", "2": "GND"})
'''),
    dict(id='cmos_input_threshold_not_met', wrong=True,
         why='an AHC input at VCC 5 V needs 0.7 x 5 = 3.5 V for a high; the 3.3 V source cannot guarantee it (the AHCT version was needed)',
         find=[],
         body='''    buf = PartDef(symbol="74xGxx:74AHC1G125", footprint="Package_TO_SOT_SMD:SOT-23-5", mpn="SN74AHC1G125DBVR", manufacturer="Texas Instruments", category="ic", value="74AHC1G125",
                  pin_names={"1": "~{OE}", "2": "A", "4": "Y"}, datasheet="https://www.ti.com/", ratings=Ratings(limits=[VLimit(("VCC", "A", "~{OE}"), ("GND",), 7, v_rec=5.5)]),
                  source={"pins": "DBV pinout", "pin_names": "DS pin functions: 1 OE, 2 A, 4 Y", "ratings": "DS abs max"}, description="single bus buffer")
    v5 = net("+5V", 0, 5.25, "power", 2, external=True)
    di = net("DATA_3V3", 0, 3.3, external=True)
    do, dout = net("DATA_5V", 0, 5.25), net("DATA_OUT", 0, 5.25, external=True)
    b.wire(hdr(3), "J1", {"1": "+5V", "2": "DATA_3V3", "3": "GND"}, notes="data from an ESP32 (VOH about 3.0-3.3 V)")
    b.wire(buf, "U1", {"~{OE}": "GND", "A": "DATA_3V3", "GND": "GND", "Y": "DATA_5V", "VCC": "+5V"}, notes="level shifter for WS2812 data")
    b.wire(C("100n", 16), "C1", {"1": "+5V", "2": "GND"})
    b.wire(R("330"), "R1", {"1": "DATA_5V", "2": "DATA_OUT"}, p_diss=0.01)
    b.wire(hdr(3), "J2", {"1": "+5V", "2": "DATA_OUT", "3": "GND"})
'''),
    dict(id='dual_diode_wrong_suffix', wrong=True,
         why='the A suffix is common anode: both supplies sit on cathodes, so nothing reaches the output',
         find=['part.pins_vs_library'],
         body='''    bat = IC("BAT54ALT1G", manufacturer="onsemi", footprint="Package_TO_SOT_SMD:SOT-23", category="diode", datasheet="https://www.onsemi.com/pdf/datasheet/bat54clt1-d.pdf",
             description="dual Schottky, common cathode", pins=[PinDef(1, "A1", "passive"), PinDef(2, "A2", "passive"), PinDef(3, "K", "passive")],
             ratings=Ratings(limits=[VLimit(("K",), ("A1", "A2"), 30)], pin_i_max={"A1": 0.2, "A2": 0.2, "K": 0.2}), source={"pins": "BAT54 DS pinout", "ratings": "BAT54 DS"})
    usb = net("USB_5V", 0, 5.25, "power", 0.1, external=True)
    aux = net("AUX_5V", 0, 5.25, "power", 0.1, external=True)
    v = net("V_OR", 0, 5.25, "power", 0.1)
    b.wire(hdr(2), "J1", {"1": "USB_5V", "2": "GND"})
    b.wire(hdr(2), "J2", {"1": "AUX_5V", "2": "GND"})
    b.wire(bat, "D1", {"A1": "USB_5V", "A2": "AUX_5V", "K": "V_OR"}, notes="diode OR of two 5 V supplies")
    b.wire(C("10u", 16, "0805", dielectric="X5R"), "C1", {"1": "V_OR", "2": "GND"})
    b.wire(hdr(2), "J3", {"1": "V_OR", "2": "GND"})
'''),
    dict(id='esd_array_supply_pins_exchanged', wrong=True,
         why='the real part has GND on 1 and VCC on 4: VBUS on pin 1 forward-biases the clamp and steering diodes to ground, shorting the port',
         find=['part.pins_vs_library'],
         body='''    usb = PartDef(symbol="Connector:USB_B_Micro", footprint="Connector_USB:USB_Micro-B_Molex-105017-0001", mpn="105017-0001", manufacturer="Molex", category="connector",
                  value="USB micro-B", datasheet="https://www.molex.com/", ratings=Ratings(v_max=30, i_max=1.8), source={"ratings": "Molex 105017"})
    esd = IC("PRTR5V0U2X,215", manufacturer="Nexperia", footprint="Package_TO_SOT_SMD:SOT-143", datasheet="https://assets.nexperia.com/documents/data-sheet/PRTR5V0U2X.pdf", category="tvs",
             pins=[PinDef(1, "VCC", "passive"), PinDef(2, "IO1", "passive"), PinDef(3, "IO2", "passive"), PinDef(4, "GND", "passive")],
             ratings=Ratings(limits=[VLimit(("VCC", "IO1", "IO2"), ("GND",), 5.5, v_rec=5.5)]), source={"pins": "PRTR5V0U2X DS pinning", "ratings": "DS"})
    ch = IC("CH340C", None, "Package_SO:SOIC-16_3.9x9.9mm_P1.27mm", manufacturer="WCH", symbol="Interface_USB:CH340C", datasheet="https://www.wch-ic.com/", source={"ratings": "CH340 DS"},
            ratings=Ratings(limits=[VLimit(("VCC",), ("GND",), 6, v_rec=5.5)]))
    vbus = net("VBUS", 0, 5.25, "power", 0.1, external=True)
    v3 = net("CH_V3", 0, 3.4, "power")
    dp, dm = net("USB_DP", 0, 3.6, external=True), net("USB_DM", 0, 3.6, external=True)
    tx, rx = net("UART_TX", 0, 5.25), net("UART_RX", 0, 5.25)
    b.wire(usb, "J1", {"VBUS": "VBUS", "D+": "USB_DP", "D-": "USB_DM", "GND": "GND", "Shield": "GND"}, nc=["ID"], nc_reason="device: ID open")
    b.wire(esd, "U2", {"GND": "GND", "VCC": "VBUS", "IO1": "USB_DP", "IO2": "USB_DM"})
    b.wire(ch, "U1", {"UD+": "USB_DP", "UD-": "USB_DM", "GND": "GND", "VCC": "VBUS", "V3": "CH_V3", "TXD": "UART_TX", "RXD": "UART_RX"},
           nc=["9", "10", "11", "12", "13", "14", "15"], nc_reason="modem signals unused (CH340 DS: may be left open)")
    b.wire(C("100n", 16), "C1", {"1": "CH_V3", "2": "GND"})
    b.wire(C("100n", 16), "C2", {"1": "VBUS", "2": "GND"})
    b.wire(C("10u", 16, "0805", dielectric="X5R"), "C3", {"1": "VBUS", "2": "GND"})
    b.wire(hdr(3), "J2", {"1": "UART_TX", "2": "UART_RX", "3": "GND"})
'''),
    dict(id='feedback_for_other_reference', wrong=True,
         why='divider computed for a 1.23 V reference (LM2596 habit); with 0.8 V the rail is 2.15 V, too low for 3.3 V logic',
         find=['circuit.feedback_divider'],
         body='''    u = IC("MP1584EN-LF-Z", manufacturer="MPS", footprint="Package_SO:SOIC-8-1EP_3.9x4.9mm_P1.27mm_EP2.29x3mm",
           datasheet="https://www.monolithicpower.com/en/mp1584.html", description="28 V 3 A buck",
           pins=[PinDef(1, "SW", "output"), PinDef(2, "EN", "input"), PinDef(3, "COMP", "passive"), PinDef(4, "FB", "input"),
                 PinDef(5, "GND", "power_in"), PinDef(6, "FREQ", "passive"), PinDef(7, "VIN", "power_in"),
                 PinDef(8, "BST", "passive"), PinDef(9, "EP", "power_in")],
           ratings=Ratings(limits=[VLimit(("VIN", "SW"), ("GND",), 30, v_rec=28), VLimit(("BST",), ("SW",), 6, derate=False)]),
           source={"pins": "MP1584 DS pin functions", "ratings": "MP1584 DS abs max"})
    vin = net("VIN", 0, 15, "power", 1.0, external=True)
    v33 = net("+3V3", 0, 3.4, "power", 1.0)
    sw = net("SW", -0.6, 15, "switching", 1.2)
    d.domain("BSTD", ref="SW", kind="elv")
    bst = d.net("BST", domain="BSTD", v=(0, 5.2), kind="signal")
    fb, comp, cz, freq = net("FB", 0, 0.9, "analog"), net("COMP", 0, 2.1, "analog"), net("COMP_Z", 0, 2.1, "analog"), net("FREQ", 0, 1.5, "analog")
    b.wire(hdr(2), "J1", {"1": "VIN", "2": "GND"})
    b.wire(u, "U1", {"SW": "SW", "COMP": "COMP", "FB": "FB", "GND": "GND", "EP": "GND", "FREQ": "FREQ", "VIN": "VIN", "BST": "BST"},
           nc=["EN"], nc_reason="EN floating = enabled (internal 1 uA pull-up, DS)")
    b.wire(C("10u", 25, "1206", dielectric="X5R"), "C1", {"1": "VIN", "2": "GND"})
    b.wire(C("100n", 50), "C2", {"1": "VIN", "2": "GND"})
    b.wire(C("100n", 25), "C3", {"1": "BST", "2": "SW"})
    b.wire(L("10uH", "Inductor_SMD:L_Changjiang_FXL0630", i_max=3.8, i_sat=4.9, mpn="FXL0630-100-M", manufacturer="cjiang", datasheet="https://www.szcjcoil.com/",
             source={"ratings": "FXL0630 table"}), "L1", {"1": "SW", "2": "+3V3"})
    b.wire(D("SS34", "Diode_SMD:D_SMA", v_rrm=40, i_f=3, kind="D_Schottky", manufacturer="MDD", datasheet="https://www.lcsc.com/datasheet/C8678.pdf",
             source={"ratings": "SS34 DS"}), "D1", {"K": "SW", "A": "GND"})
    b.wire(C("22u", 10, "1210", dielectric="X5R"), "C4", {"1": "+3V3", "2": "GND"})
    b.wire(C("22u", 10, "1210", dielectric="X5R"), "C5", {"1": "+3V3", "2": "GND"})
    b.wire(R("68k"), "R3", {"1": "COMP", "2": "COMP_Z"})
    b.wire(C("150p", 50, dielectric="C0G"), "C6", {"1": "COMP_Z", "2": "GND"})
    b.wire(R("200k"), "R4", {"1": "FREQ", "2": "GND"})
    b.wire(R("16.9k"), "R1", {"1": "+3V3", "2": "FB"}, notes="3.3 / 1.23 - 1")
    b.wire(R("10k"), "R2", {"1": "FB", "2": "GND"})
    b.wire(hdr(2), "J2", {"1": "+3V3", "2": "GND"})
'''),
    dict(id='fixed_buck_with_divider', wrong=True,
         why='AP63203 is the fixed 3.3 V version, FB regulates to 3.3 V itself: with a 31.6k/10k divider the target is 13.7 V, so the 12 V input appears on the 3.3 V rail',
         find=['circuit.feedback_divider'],
         body='''    u = IC("AP63203WU-7", manufacturer="Diodes Inc.", footprint="Package_TO_SOT_SMD:TSOT-23-6", datasheet="https://www.diodes.com/assets/Datasheets/AP63200-AP63201-AP63203-AP63205.pdf",
           description="3.8-32 V 2 A synchronous buck",
           pins=[PinDef(1, "FB", "input"), PinDef(2, "EN", "input"), PinDef(3, "VIN", "power_in"), PinDef(4, "GND", "power_in"),
                 PinDef(5, "SW", "output"), PinDef(6, "BST", "passive")],
           ratings=Ratings(limits=[VLimit(("VIN", "EN", "SW"), ("GND",), 35, v_rec=32), VLimit(("FB",), ("GND",), 6), VLimit(("BST",), ("SW",), 6, derate=False)]),
           source={"pins": "AP63203 DS pin descriptions", "ratings": "AP63203 DS abs max"})
    vin = net("VIN", 0, 15, "power", 1.0, external=True)
    v33 = net("+3V3", 0, 3.4, "power", 1.5)
    sw = net("SW", -0.6, 15, "switching", 1.5)
    d.domain("BSTD", ref="SW", kind="elv")
    bst = d.net("BST", domain="BSTD", v=(0, 5.2), kind="signal")
    fb = net("FB", 0, 0.9, "analog")
    b.wire(hdr(2), "J1", {"1": "VIN", "2": "GND"})
    b.wire(u, "U1", {"FB": "FB", "VIN": "VIN", "GND": "GND", "SW": "SW", "BST": "BST"}, nc=["EN"], nc_reason="EN open = enabled (internal pull-up, DS)")
    b.wire(C("10u", 25, "1206", dielectric="X5R"), "C1", {"1": "VIN", "2": "GND"})
    b.wire(R("31.6k"), "R1", {"1": "+3V3", "2": "FB"}, notes="3.3 V with 0.8 V reference")
    b.wire(R("10k"), "R2", {"1": "FB", "2": "GND"})
    b.wire(C("100n", 25), "C2", {"1": "BST", "2": "SW"})
    b.wire(L("4.7uH", "Inductor_SMD:L_Changjiang_FNR4030S", i_max=2.0, i_sat=2.9, mpn="FNR4030S4R7MT", manufacturer="cjiang", datasheet="https://www.szcjcoil.com/",
             source={"ratings": "FNR4030S table"}), "L1", {"1": "SW", "2": "+3V3"})
    b.wire(C("22u", 10, "1210", dielectric="X5R"), "C3", {"1": "+3V3", "2": "GND"})
    b.wire(C("22u", 10, "1210", dielectric="X5R"), "C4", {"1": "+3V3", "2": "GND"})
    b.wire(hdr(2), "J2", {"1": "+3V3", "2": "GND"})
'''),
    dict(id='ldo_1117_on_24v', wrong=True,
         why="24 V nominal (28 V max) on a regulator with a 15 V absolute maximum; the card's 35 V limit belongs to a 78xx",
         find=['circuit.input_range', 'part.rating_vs_library', 'rating.library'],
         body='''    u = IC("AMS1117-3.3", manufacturer="AMS", footprint="Package_TO_SOT_SMD:SOT-223-3_TabPin2", datasheet="https://www.lcsc.com/", description="1 A LDO 3.3 V",
           pins=[PinDef(1, "GND", "power_in"), PinDef(2, "OUT", "power_out"), PinDef(3, "IN", "power_in")],
           ratings=Ratings(limits=[VLimit(("IN",), ("GND",), 35)]), source={"pins": "datasheet pin configuration", "ratings": "datasheet abs max"})
    vin = net("VIN", 0, 28, "power", 0.05, external=True)
    vo = net("VOUT", 0, 3.4, "power", 0.05)
    b.wire(hdr(2), "J1", {"1": "VIN", "2": "GND"})
    b.wire(u, "U1", {"IN": "VIN", "OUT": "VOUT", "GND": "GND"})
    b.wire(C_pol("22uF", 35, "Capacitor_Tantalum_SMD:CP_EIA-7343-31_Kemet-D", mpn="TAJD226K035RNJ", manufacturer="AVX", datasheet="https://www.lcsc.com/", source={"ratings": "TAJ table"}), "C1", {"1": "VIN", "2": "GND"})
    b.wire(C_pol("22uF", 16, "Capacitor_Tantalum_SMD:CP_EIA-6032-28_Kemet-C", mpn="TAJC226K016RNJ", manufacturer="AVX", datasheet="https://www.lcsc.com/", source={"ratings": "TAJ table"}), "C2", {"1": "VOUT", "2": "GND"})
    b.wire(hdr(2), "J2", {"1": "VOUT", "2": "GND"})
'''),
    dict(id='ldo_1117_with_78xx_pinout', wrong=True,
         why='the 1117 is GND 1, OUT 2 (tab), IN 3: here its output is grounded, its ground pin gets 5 V and its input feeds the load',
         find=['part.pins_vs_library'],
         body='''    u = IC("AMS1117-3.3", manufacturer="AMS", footprint="Package_TO_SOT_SMD:SOT-223-3_TabPin2", datasheet="https://www.lcsc.com/", description="1 A LDO 3.3 V",
           pins=[PinDef(1, "IN", "power_in"), PinDef(2, "GND", "power_in"), PinDef(3, "OUT", "power_out")],
           ratings=Ratings(limits=[VLimit(("IN",), ("GND",), 15)]), source={"pins": "datasheet pin configuration", "ratings": "datasheet abs max"})
    vin = net("VIN", 0, 5.5, "power", 0.3, external=True)
    vo = net("VOUT", 0, 3.4, "power", 0.3)
    b.wire(hdr(2), "J1", {"1": "VIN", "2": "GND"})
    b.wire(u, "U1", {"IN": "VIN", "OUT": "VOUT", "GND": "GND"})
    b.wire(C_pol("22uF", 35, "Capacitor_Tantalum_SMD:CP_EIA-7343-31_Kemet-D", mpn="TAJD226K035RNJ", manufacturer="AVX", datasheet="https://www.lcsc.com/", source={"ratings": "TAJ table"}), "C1", {"1": "VIN", "2": "GND"})
    b.wire(C_pol("22uF", 16, "Capacitor_Tantalum_SMD:CP_EIA-6032-28_Kemet-C", mpn="TAJC226K016RNJ", manufacturer="AVX", datasheet="https://www.lcsc.com/", source={"ratings": "TAJ table"}), "C2", {"1": "VOUT", "2": "GND"})
    b.wire(hdr(2), "J2", {"1": "VOUT", "2": "GND"})
'''),
    dict(id='ldo_thermal_overload', wrong=True,
         why='(12 - 3.3) V x 0.6 A = 5.2 W in a SOT-223 at 100 K/W: thermal shutdown within seconds',
         find=[],
         body='''    u = IC("AZ1117CH-3.3TRG1", manufacturer="Diodes Inc.", footprint="Package_TO_SOT_SMD:SOT-223-3_TabPin2", datasheet="https://www.lcsc.com/", description="800 mA LDO 3.3 V",
           pins=[PinDef(1, "GND", "power_in"), PinDef(2, "OUT", "power_out"), PinDef(3, "IN", "power_in")],
           ratings=Ratings(limits=[VLimit(("IN",), ("GND",), 18)]), source={"pins": "datasheet pin configuration", "ratings": "datasheet abs max"})
    vin = net("VIN", 0, 12.6, "power", 0.6, external=True)
    vo = net("VOUT", 0, 3.4, "power", 0.6)
    b.wire(hdr(2), "J1", {"1": "VIN", "2": "GND"})
    b.wire(u, "U1", {"IN": "VIN", "OUT": "VOUT", "GND": "GND"})
    b.wire(C_pol("22uF", 35, "Capacitor_Tantalum_SMD:CP_EIA-7343-31_Kemet-D", mpn="TAJD226K035RNJ", manufacturer="AVX", datasheet="https://www.lcsc.com/", source={"ratings": "TAJ table"}), "C1", {"1": "VIN", "2": "GND"})
    b.wire(C_pol("22uF", 16, "Capacitor_Tantalum_SMD:CP_EIA-6032-28_Kemet-C", mpn="TAJC226K016RNJ", manufacturer="AVX", datasheet="https://www.lcsc.com/", source={"ratings": "TAJ table"}), "C2", {"1": "VOUT", "2": "GND"})
    b.wire(hdr(2), "J2", {"1": "VOUT", "2": "GND"})
'''),
    dict(id='ldo_wrong_voltage_suffix', wrong=True,
         why='the ordered part regulates to 1.8 V: the +3V3 rail is 1.8 V and the green LED (Vf about 2 V) stays dark',
         find=['circuit.output_voltage'],
         edits=[('IC("AP2112K-3.3TRG1"', 'IC("AP2112K-1.8TRG1"')]),
    dict(id='led_overcurrent', wrong=True,
         why='(3.3 - 2.1 V) / 15 Ohm = 80 mA through a 20 mA indicator LED and out of the LDO',
         find=['circuit.led_current'],
         edits=[('R("150", "0603")', 'R("15", "1206"), p_diss=0.1')]),
    dict(id='nmos_high_side_from_logic', wrong=True,
         why='an N-channel high side needs a gate above the 12 V rail; with 5 V it is a source follower giving the lamp about 3 V while it dissipates the rest (over 10 W)',
         find=['circuit.high_side'],
         body='''    q = NMOS("IRLB8721PBF", "Package_TO_SOT_THT:TO-220-3_Vertical", vds=30, vgs=20, i_d=62, pinmap=PINMAP_TO220_FET, manufacturer="Infineon",
             datasheet="https://www.infineon.com/", source={"pinmap": "DS: 1 G, 2 D, 3 S", "ratings": "DS abs max"})
    v12 = net("+12V", 0, 13.2, "power", 5, external=True)
    ctl = net("CTL", 0, 5.0, external=True)
    g = net("GATE", 0, 5.0)
    b.wire(Conn(2, SCREW, i_max=10, v_max=250), "J1", {"1": "+12V", "2": "GND"})
    b.wire(hdr(2), "J2", {"1": "CTL", "2": "GND"}, notes="5.0 V GPIO from the controller")
    b.wire(R("100"), "R1", {"1": "CTL", "2": "GATE"}, p_diss=0.001, notes="gate resistor, no DC current")
    b.wire(R("100k"), "R2", {"1": "GATE", "2": "GND"})

    lamp = net("LAMP", 0, 13.2, "power", 5)
    b.wire(q, "Q1", {"G": "GATE", "D": "+12V", "S": "LAMP"})
    b.wire(Conn(2, SCREW, i_max=10, v_max=250), "J3", {"1": "LAMP", "2": "GND"}, notes="12 V 4 A lamp")
'''),
    dict(id='nonsync_buck_without_diode', wrong=True,
         why='LM2596 has only a high-side switch: without the catch diode the inductor current has no path at turn-off, the switch pin is driven far below ground and the part fails',
         find=['circuit.switch_node'],
         body='''    u = IC("LM2596S-5.0/NOPB", manufacturer="Texas Instruments", footprint="Package_TO_SOT_SMD:TO-263-5_TabPin3",
           datasheet="https://www.ti.com/lit/ds/symlink/lm2596.pdf", description="3 A 150 kHz step-down, 5 V fixed",
           pins=[PinDef(1, "VIN", "power_in"), PinDef(2, "OUTPUT", "output"), PinDef(3, "GND", "power_in"),
                 PinDef(4, "FEEDBACK", "input"), PinDef(5, "ON/OFF", "input")],
           ratings=Ratings(limits=[VLimit(("VIN",), ("GND",), 45, v_rec=40), VLimit(("FEEDBACK", "ON/OFF"), ("GND",), 25)]),
           source={"pins": "LM2596 DS pin functions, KTT", "ratings": "LM2596 DS abs max"})
    vin = net("VIN", 0, 15, "power", 1.0, external=True)
    v5 = net("+5V", 0, 5.25, "power", 1.2)
    sw = net("SW", -0.6, 15, "switching", 1.2)
    b.wire(hdr(2), "J1", {"1": "VIN", "2": "GND"})
    b.wire(u, "U1", {"VIN": "VIN", "OUTPUT": "SW", "GND": "GND", "FEEDBACK": "+5V", "ON/OFF": "GND"})
    b.wire(C_pol("470uF", 35, "Capacitor_SMD:CP_Elec_10x10", mpn="RVT1V471M1010", datasheet="https://www.lcsc.com/datasheet/C976030.pdf",
                 source={"ratings": "LCSC listing"}), "C1", {"1": "VIN", "2": "GND"})
    b.wire(L("33uH", "Inductor_SMD:L_Changjiang_FXL0630", i_max=1.8, mpn="FXL0630-330-M", manufacturer="cjiang", datasheet="https://www.szcjcoil.com/",
             source={"ratings": "FXL0630 table"}), "L1", {"1": "SW", "2": "+5V"})
    b.wire(C_pol("220uF", 16, "Capacitor_SMD:CP_Elec_8x10", mpn="RVT1C221M0810", datasheet="https://www.lcsc.com/",
                 source={"ratings": "LCSC listing"}), "C2", {"1": "+5V", "2": "GND"})
    b.wire(hdr(2), "J2", {"1": "+5V", "2": "GND"})
'''),
    dict(id='npn_base_without_resistor', wrong=True,
         why="the GPIO drives the base-emitter diode directly: 3.3 V clamped to 0.8 V, limited only by the pin's output stage",
         find=['circuit.base_no_resistor'],
         body='''    rly = PartDef(mpn="G5LE-1 DC5", manufacturer="Omron", symbol="Relay:G5LE-1", footprint="Relay_THT:Relay_SPDT_Omron-G5LE-1", category="relay",
                  value="G5LE-1 DC5", pin_names={"1": "COM", "2": "COIL_B", "3": "NO", "4": "NC", "5": "COIL_A"}, datasheet="https://omronfs.omron.com/en_US/ecb/products/pdf/en-g5le.pdf",
                  description="SPDT relay, 5 V 80 mA coil", ratings=Ratings(limits=[VLimit(("COIL_A",), ("COIL_B",), 6.5)], pin_i_max={"COM": 10, "NO": 10, "NC": 10}),
                  source={"pin_names": "G5LE DS terminal arrangement", "ratings": "G5LE DS coil and contact ratings"})
    npn = NPN("S8050", "Package_TO_SOT_SMD:SOT-23", vce=25, i_c=0.5, pinmap=PINMAP_SOT23_BJT, manufacturer="JSCJ", datasheet="https://www.lcsc.com/",
              source={"pinmap": "DS: 1 B, 2 E, 3 C", "ratings": "DS abs max"})
    v5 = net("+5V", 0, 5.25, "power", 0.2, external=True)
    coil = net("COIL_N", 0, 6.0, "switching", 0.08)
    ctl = net("CTL", 0, 3.4, external=True)
    com, no, ncc = (net(n, 0, 30, "power", 5, external=True) for n in ("COM", "NO", "NC"))
    b.wire(hdr(3), "J1", {"1": "+5V", "2": "CTL", "3": "GND"}, notes="3.3 V GPIO on pin 2")
    b.wire(Conn(3, "TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-3-5.08_1x03_P5.08mm_Horizontal", i_max=10, v_max=250), "J2", {"1": "COM", "2": "NO", "3": "NC"})
    b.wire(rly, "K1", {"COM": "COM", "NO": "NO", "NC": "NC", "COIL_A": "+5V", "COIL_B": "COIL_N"})
    b.wire(R("10k"), "R2", {"1": "CTL", "2": "GND"})
    b.wire(npn, "Q1", {"B": "CTL", "C": "COIL_N", "E": "GND"})
    b.wire(D("1N4148W-E3-08", "Diode_SMD:D_SOD-123", v_rrm=75, i_f=0.15, manufacturer="Vishay", datasheet="https://www.vishay.com/docs/85748/1n4148w.pdf", source={"ratings": "DS"}), "D1", {"K": "+5V", "A": "COIL_N"})
'''),
    dict(id='opamp_inputs_swapped', wrong=True,
         why='feedback goes to the non-inverting input: positive feedback latches the output at a rail',
         find=['circuit.positive_feedback'],
         body='''    op = PartDef(symbol="Amplifier_Operational:MCP6001-OT", footprint="Package_TO_SOT_SMD:SOT-23-5", mpn="MCP6001T-I/OT", manufacturer="Microchip", category="ic", value="MCP6001",
                 datasheet="https://ww1.microchip.com/downloads/en/DeviceDoc/MCP6001-1R-1U-2-4-1-MHz-Low-Power-Op-Amp-DS20001733L.pdf", pin_names={"1": "OUT", "3": "IN+", "4": "IN-"},
                 ratings=Ratings(limits=[VLimit(("V+",), ("V-",), 7, v_rec=6)]), source={"pin_names": "MCP6001 SOT-23-5 pinout", "ratings": "DS abs max"})
    v33 = net("+3V3", 0, 3.4, "power", 0.05, external=True)
    i, fb, o = net("SENSE", 0, 0.3, "analog", external=True), net("FB", 0, 0.3, "analog"), net("AMP_OUT", 0, 3.4, "analog", external=True)
    b.wire(hdr(4), "J1", {"1": "+3V3", "2": "SENSE", "3": "AMP_OUT", "4": "GND"}, notes="0-300 mV sensor in, 0-3 V to an ADC")
    b.wire(op, "U1", {"V+": "+3V3", "V-": "GND", "OUT": "AMP_OUT", "IN-": "SENSE", "IN+": "FB"}, notes="gain 10")
    b.wire(R("90.9k"), "R1", {"1": "AMP_OUT", "2": "FB"})
    b.wire(R("10k"), "R2", {"1": "FB", "2": "GND"})
    b.wire(C("100n", 16), "C1", {"1": "+3V3", "2": "GND"})
'''),
    dict(id='pmos_high_side_driven_by_gpio', wrong=True,
         why='GPIO high still leaves Vgs = 3.3 - 12 = -8.7 V: the load can never be switched off',
         find=['circuit.floating_gate', 'circuit.high_side'],
         body='''    q = PMOS("AO3407A", "Package_TO_SOT_SMD:SOT-23", vds=30, vgs=20, i_d=4.2, pinmap=PINMAP_SOT23_FET, manufacturer="Alpha & Omega",
             datasheet="https://www.aosmd.com/res/datasheets/AO3407A.pdf", source={"pinmap": "DS: 1 G, 2 S, 3 D", "ratings": "DS abs max"})
    v12 = net("+12V", 0, 13.2, "power", 1, external=True)
    out = net("OUT_12V", 0, 13.2, "power", 1)
    ctl = net("CTL", 0, 3.4, external=True)
    b.wire(hdr(2), "J1", {"1": "+12V", "2": "GND"})
    b.wire(hdr(2), "J2", {"1": "CTL", "2": "GND"}, notes="3.3 V GPIO")
    b.wire(hdr(2), "J3", {"1": "OUT_12V", "2": "GND"}, notes="12 V 1 A load")

    g = net("GATE", 0, 3.4)
    b.wire(R("1k"), "R1", {"1": "CTL", "2": "GATE"})
    b.wire(q, "Q1", {"G": "GATE", "S": "+12V", "D": "OUT_12V"}, notes="GPIO low = on")
'''),
    dict(id='regulator_without_headroom', wrong=True,
         why='the 7805 needs about 7 V in; four cells give 6.4 V fresh and 4 V flat, so the output is about 4.4 V falling to 2 V: never 5 V',
         find=['circuit.input_range'],
         body='''    u = IC("L7805CDT-TR", manufacturer="STMicroelectronics", footprint="Package_TO_SOT_SMD:TO-252-3_TabPin2", datasheet="https://www.lcsc.com/", description="5 V regulator",
           pins=[PinDef(1, "IN", "power_in"), PinDef(2, "GND", "power_in"), PinDef(3, "OUT", "power_out")],
           ratings=Ratings(limits=[VLimit(("IN",), ("GND",), 35)]), source={"pins": "datasheet pin configuration", "ratings": "datasheet abs max"})
    vin = net("VIN", 0, 6.4, "power", 0.3, external=True)
    vo = net("VOUT", 0, 5.25, "power", 0.3)
    b.wire(hdr(2), "J1", {"1": "VIN", "2": "GND"})
    b.wire(u, "U1", {"IN": "VIN", "OUT": "VOUT", "GND": "GND"})
    b.wire(C_pol("22uF", 35, "Capacitor_Tantalum_SMD:CP_EIA-7343-31_Kemet-D", mpn="TAJD226K035RNJ", manufacturer="AVX", datasheet="https://www.lcsc.com/", source={"ratings": "TAJ table"}), "C1", {"1": "VIN", "2": "GND"})
    b.wire(C_pol("22uF", 16, "Capacitor_Tantalum_SMD:CP_EIA-6032-28_Kemet-C", mpn="TAJC226K016RNJ", manufacturer="AVX", datasheet="https://www.lcsc.com/", source={"ratings": "TAJ table"}), "C2", {"1": "VOUT", "2": "GND"})
    b.wire(hdr(2), "J2", {"1": "VOUT", "2": "GND"})
'''),
    dict(id='relay_coil_without_flyback', wrong=True,
         why='80 mA in the coil has no path at turn-off: the collector flies up until the 25 V transistor breaks down, every cycle',
         find=['circuit.coil_no_diode'],
         body='''    rly = PartDef(mpn="G5LE-1 DC5", manufacturer="Omron", symbol="Relay:G5LE-1", footprint="Relay_THT:Relay_SPDT_Omron-G5LE-1", category="relay",
                  value="G5LE-1 DC5", pin_names={"1": "COM", "2": "COIL_B", "3": "NO", "4": "NC", "5": "COIL_A"}, datasheet="https://omronfs.omron.com/en_US/ecb/products/pdf/en-g5le.pdf",
                  description="SPDT relay, 5 V 80 mA coil", ratings=Ratings(limits=[VLimit(("COIL_A",), ("COIL_B",), 6.5)], pin_i_max={"COM": 10, "NO": 10, "NC": 10}),
                  source={"pin_names": "G5LE DS terminal arrangement", "ratings": "G5LE DS coil and contact ratings"})
    npn = NPN("S8050", "Package_TO_SOT_SMD:SOT-23", vce=25, i_c=0.5, pinmap=PINMAP_SOT23_BJT, manufacturer="JSCJ", datasheet="https://www.lcsc.com/",
              source={"pinmap": "DS: 1 B, 2 E, 3 C", "ratings": "DS abs max"})
    v5 = net("+5V", 0, 5.25, "power", 0.2, external=True)
    coil = net("COIL_N", 0, 6.0, "switching", 0.08)
    ctl = net("CTL", 0, 3.4, external=True)
    com, no, ncc = (net(n, 0, 30, "power", 5, external=True) for n in ("COM", "NO", "NC"))
    b.wire(hdr(3), "J1", {"1": "+5V", "2": "CTL", "3": "GND"}, notes="3.3 V GPIO on pin 2")
    b.wire(Conn(3, "TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-3-5.08_1x03_P5.08mm_Horizontal", i_max=10, v_max=250), "J2", {"1": "COM", "2": "NO", "3": "NC"})
    b.wire(rly, "K1", {"COM": "COM", "NO": "NO", "NC": "NC", "COIL_A": "+5V", "COIL_B": "COIL_N"})
    base = net("BASE", 0, 0.95)
    b.wire(R("1k"), "R1", {"1": "CTL", "2": "BASE"})
    b.wire(R("10k"), "R2", {"1": "BASE", "2": "GND"})
    b.wire(npn, "Q1", {"B": "BASE", "C": "COIL_N", "E": "GND"})
'''),
    dict(id='standard_level_fet_on_3v3_gate', wrong=True,
         why='threshold is 2-4 V and RDS(on) is specified at 10 V only: with 3.3 V the FET is off or in its linear region and burns, the pump does not run',
         find=['circuit.gate_drive'],
         body='''    q = NMOS("IRF540NPBF", "Package_TO_SOT_THT:TO-220-3_Vertical", vds=100, vgs=20, i_d=33, pinmap=PINMAP_TO220_FET, manufacturer="Infineon",
             datasheet="https://www.infineon.com/", source={"pinmap": "DS: 1 G, 2 D, 3 S", "ratings": "DS abs max"})
    v12 = net("+12V", 0, 13.2, "power", 5, external=True)
    ctl = net("CTL", 0, 3.3, external=True)
    g = net("GATE", 0, 3.3)
    b.wire(Conn(2, SCREW, i_max=10, v_max=250), "J1", {"1": "+12V", "2": "GND"})
    b.wire(hdr(2), "J2", {"1": "CTL", "2": "GND"}, notes="3.3 V GPIO from the controller")
    b.wire(R("100"), "R1", {"1": "CTL", "2": "GATE"}, p_diss=0.001, notes="gate resistor, no DC current")
    b.wire(R("100k"), "R2", {"1": "GATE", "2": "GND"})

    m = net("MOTOR_N", -0.3, 14, "switching", 5)
    b.wire(q, "Q1", {"G": "GATE", "D": "MOTOR_N", "S": "GND"})
    b.wire(Conn(2, SCREW, i_max=10, v_max=250), "J3", {"1": "+12V", "2": "MOTOR_N"}, notes="12 V 4 A pump")
    b.wire(D("SS54", "Diode_SMD:D_SMC", v_rrm=40, i_f=5, kind="D_Schottky", datasheet="https://www.lcsc.com/", source={"ratings": "SS54 DS"}), "D1", {"K": "+12V", "A": "MOTOR_N"}, i_through=2)
'''),
    dict(id='usb_data_pair_crossed', wrong=True,
         why='D+ and D- are crossed between connector and CH340: the host sees the pull-up on the wrong line and does not enumerate it',
         find=['circuit.crossed_pair'],
         body='''    usb = PartDef(symbol="Connector:USB_B_Micro", footprint="Connector_USB:USB_Micro-B_Molex-105017-0001", mpn="105017-0001", manufacturer="Molex", category="connector",
                  value="USB micro-B", datasheet="https://www.molex.com/", ratings=Ratings(v_max=30, i_max=1.8), source={"ratings": "Molex 105017"})
    esd = IC("PRTR5V0U2X,215", manufacturer="Nexperia", footprint="Package_TO_SOT_SMD:SOT-143", datasheet="https://assets.nexperia.com/documents/data-sheet/PRTR5V0U2X.pdf", category="tvs",
             pins=[PinDef(1, "GND", "passive"), PinDef(2, "IO1", "passive"), PinDef(3, "IO2", "passive"), PinDef(4, "VCC", "passive")],
             ratings=Ratings(limits=[VLimit(("VCC", "IO1", "IO2"), ("GND",), 5.5, v_rec=5.5)]), source={"pins": "PRTR5V0U2X DS pinning", "ratings": "DS"})
    ch = IC("CH340C", None, "Package_SO:SOIC-16_3.9x9.9mm_P1.27mm", manufacturer="WCH", symbol="Interface_USB:CH340C", datasheet="https://www.wch-ic.com/", source={"ratings": "CH340 DS"},
            ratings=Ratings(limits=[VLimit(("VCC",), ("GND",), 6, v_rec=5.5)]))
    vbus = net("VBUS", 0, 5.25, "power", 0.1, external=True)
    v3 = net("CH_V3", 0, 3.4, "power")
    dp, dm = net("USB_DP", 0, 3.6, external=True), net("USB_DM", 0, 3.6, external=True)
    tx, rx = net("UART_TX", 0, 5.25), net("UART_RX", 0, 5.25)
    b.wire(usb, "J1", {"VBUS": "VBUS", "D+": "USB_DP", "D-": "USB_DM", "GND": "GND", "Shield": "GND"}, nc=["ID"], nc_reason="device: ID open")
    b.wire(esd, "U2", {"GND": "GND", "VCC": "VBUS", "IO1": "USB_DP", "IO2": "USB_DM"})
    b.wire(ch, "U1", {"UD+": "USB_DM", "UD-": "USB_DP", "GND": "GND", "VCC": "VBUS", "V3": "CH_V3", "TXD": "UART_TX", "RXD": "UART_RX"},
           nc=["9", "10", "11", "12", "13", "14", "15"], nc_reason="modem signals unused (CH340 DS: may be left open)")
    b.wire(C("100n", 16), "C1", {"1": "CH_V3", "2": "GND"})
    b.wire(C("100n", 16), "C2", {"1": "VBUS", "2": "GND"})
    b.wire(C("10u", 16, "0805", dielectric="X5R"), "C3", {"1": "VBUS", "2": "GND"})
    b.wire(hdr(3), "J2", {"1": "UART_TX", "2": "UART_RX", "3": "GND"})
'''),
    dict(id='usbc_sink_cc_pulled_up', wrong=True,
         why='a sink must show 5.1 k to ground on CC; pulled to VBUS (itself off) no compliant C source detects a sink, so VBUS is never switched on',
         find=['circuit.usb_cc'],
         body='''    j = PartDef(symbol="Connector:USB_C_Receptacle_PowerOnly_6P", footprint="Connector_USB:USB_C_Receptacle_GCT_USB4125-xx-x_6P_TopMnt_Horizontal", mpn="USB4125-GF-A",
                manufacturer="GCT", category="connector", value="USB-C", datasheet="https://gct.co/files/drawings/usb4125.pdf", ratings=Ratings(v_max=48, i_max=3), source={"ratings": "GCT USB4125"})
    ldo = IC("AP2112K-3.3TRG1", manufacturer="Diodes Inc.", footprint="Package_TO_SOT_SMD:SOT-23-5", datasheet="https://www.diodes.com/assets/Datasheets/AP2112.pdf",
             pins=[PinDef(1, "VIN", "power_in"), PinDef(2, "GND", "power_in"), PinDef(3, "EN", "input"), PinDef(4, "NC", "no_connect"), PinDef(5, "VOUT", "power_out")],
             ratings=Ratings(limits=[VLimit(("VIN", "EN"), ("GND",), 6.5)]), source={"pins": "AP2112 DS SOT-25", "ratings": "abs max"})
    vbus = net("VBUS", 0, 5.5, "power", 0.2, external=True)
    v33 = net("+3V3", 0, 3.4, "power", 0.2)
    cc1, cc2 = net("CC1", 0, 5.5, external=True), net("CC2", 0, 5.5, external=True)
    b.wire(j, "J1", {"VBUS": "VBUS", "GND": "GND", "SHIELD": "GND", "CC1": "CC1", "CC2": "CC2"}, notes="power sink")
    b.wire(R("5.1k"), "R1", {"1": "CC1", "2": "VBUS"})
    b.wire(R("5.1k"), "R2", {"1": "CC2", "2": "VBUS"})
    b.wire(ldo, "U1", {"VIN": "VBUS", "EN": "VBUS", "GND": "GND", "VOUT": "+3V3"}, nc=["NC"], nc_reason="NC (DS)")
    b.wire(C("1u", 16), "C1", {"1": "VBUS", "2": "GND"})
    b.wire(C("1u", 16), "C2", {"1": "+3V3", "2": "GND"})
    b.wire(hdr(2), "J2", {"1": "+3V3", "2": "GND"})
'''),
    dict(id='zener_clamp_reversed', wrong=True,
         why='forward biased, the zener holds the ADC node at about 0.6 V: every battery voltage above 3 V reads the same',
         find=['circuit.diode_forward'],
         body='''    bat = net("VBAT", 0, 15, "power", 0.01, external=True)
    adc = net("ADC_IN", 0, 3.3, "analog", external=True)
    b.wire(hdr(3), "J1", {"1": "VBAT", "2": "ADC_IN", "3": "GND"}, notes="12 V battery sense in, divided signal out")
    b.wire(R("36k"), "R1", {"1": "VBAT", "2": "ADC_IN"})
    b.wire(R("10k"), "R2", {"1": "ADC_IN", "2": "GND"})
    b.wire(C("100n", 16), "C1", {"1": "ADC_IN", "2": "GND"})
    b.wire(Zener("MMSZ5227BT1G", "Diode_SMD:D_SOD-123", vz=(3.42, 3.6, 3.78), p_max=0.5, manufacturer="onsemi", datasheet="https://www.onsemi.com/pdf/datasheet/mmsz5221bt1-d.pdf", source={"ratings": "DS"}),
           "D1", {"A": "ADC_IN", "K": "GND"}, i_through=0.0005, notes="clamps the ADC input at 3.6 V")
'''),
]
