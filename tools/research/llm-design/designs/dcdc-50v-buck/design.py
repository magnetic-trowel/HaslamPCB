# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""dcdc-50v-buck: an industrial 8-50 V input buck module, 5 V / 1.5 A out (12 V an assembly variant), 50 x 35 mm.

Architecture (DESIGN.md has the numbers):
  J1 (terminal) / J2 (DC jack) -> F1 2 A fuse -> D1 SS310B series Schottky (reverse polarity) -> VIN
  -> D2 SMBJ54A TVS, C1 47 uF/100 V electrolytic (input damping), C2/C3 4.7 uF/100 V, C4 100 nF/100 V
  -> U1 LMR38020SDDAR 80 V synchronous buck, 388 kHz (RT 68 k), EN UVLO 6.9 V, L1 15 uH
  -> +5V: C6-C8 3 x 22 uF, C9 100 nF, LED1 -> J3 (terminal) / J4 (2.54 mm header).
The brief's reference used a non-synchronous TX4138 (62 V abs max) with a catch diode; the LMR38020 (85 V abs max,
synchronous) leaves room above the 58 V suppressed load dump and removes the catch diode's ~1 W (priority 2, heat).
"""
import importlib.util
from pathlib import Path

from haslamsynth import Design, Hole, Wiring

_spec = importlib.util.spec_from_file_location("dcdc_50v_buck_parts", Path(__file__).with_name("parts.py"))
P = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(P)

BRIEF = (
    "Olimex DCDC-50-5-12 style module: powers OLinuXino boards from industrial 24 V or 12/24 V vehicle batteries. "
    "8-50 V DC in, 5 V or 12 V (assembly option) at up to 1.5 A out, -40..85 C. Two input connectors (terminal and "
    "jack), two output connectors. Stable output across input and temperature; survives automotive input conditions. "
    "Priorities: buck hot loop and SW node (EMI), heat (IC ~1 W, exposed pad copper), FB node away from SW, current "
    "paths for 1.5 A out / ~1 A in, spacing for 50-60 V nets. Module 50 x 35 x 15 mm. Industrial temperature parts.")

# Operating point (5 V build). Input after the fuse and D1: 8 V - 0.6 V .. 50 V; 60 V transients.
V_IN = (7.4, 24.0, 50.0)          # VIN (after D1), V: min, typ, max steady state
V_IN_TRANSIENT = 60.0             # brief s.5 item 5: automotive transients up to ~60 V
V_OUT = (4.90, 5.0, 5.10)         # 1.0 V +/-1.5 % x (1 + 120 k / 30 k), resistors 1 %
I_OUT = (0.05, 0.8, 1.5)          # A: OLinuXino idle .. REQ-2 maximum
R_T = 68e3                        # JLC basic E24 value; 64.9 k (400 kHz, DS Table 8-1) is extended
F_SW = round((30970 / (R_T / 1e3)) ** (1 / 1.027)) * 1e3   # DS eq. 2: RT[k] = 30970 fSW[kHz]^-1.027 -> 388 kHz
L_H = 15e-6
RFBT, RFBB = 120e3, 30e3          # 5 V build (basic E24 pair, 5.00 V); 12 V variant RFBB 11 k (11.9 V)
RENT, RENB = 100e3, 22e3          # EN UVLO
BOARD_W, BOARD_H = 50.0, 35.0


def g(d, name, v, kind, i=None, **kw):
    return d.net(name, domain="PWR", v=v, kind=kind, i_max=i, **kw)


def nets(d):
    g(d, "GND", 0, "ground", 1.5)
    d.domain("PWR", ref="GND", kind="selv", description="everything after the input lead; <= 60 V")
    # the connector side swings negative when the supply is reversed: own domain, so only it gets the wide spacing
    d.domain("INRAW", ref="GND", kind="selv", description="input lead before D1: -50..60 V")
    d.net("VIN_RAW", domain="INRAW", v=(-50, V_IN_TRANSIENT), kind="power", i_max=1.2, external=True,
          threats=("reverse_polarity", "overcurrent", "surge", "esd"))
    d.net("VIN_F", domain="INRAW", v=(-50, V_IN_TRANSIENT), kind="power", i_max=1.2)
    g(d, "VIN", (0, V_IN_TRANSIENT), "power", 1.2, v_typ=V_IN)
    # V(VIN_RAW) - V(VIN_F) is the fuse's drop, or with F1 open at most the supply (VIN_F then floats between
    # the supply and VIN through D1): within +/-60 V, the 60 V transient bound (REQ-1)
    d.v_rel("VIN_RAW", "VIN_F", -60, 60, why="fuse drop; open fuse sees at most the 60 V supply transient")
    # D1 reverse: a reversed supply (-50 V) against VIN, which U1's load and the EN UVLO discharge below 10 V before
    # a person can swap a lead; forward 0.85 V max at 3 A (DS)
    d.v_rel("VIN_F", "VIN", -60, 1.0, why="reversed supply -50 V vs VIN < 10 V after a lead swap; VF <= 0.85 V")
    g(d, "+5V", (0, 5.5), "power", 1.5, v_typ=V_OUT, external=True, threats=("overcurrent", "esd"))


def intent(d):
    R = d.require
    R("REQ-1", "Input voltage", value="8-50 V DC; transients to ~60 V", source="brief s.4, s.5", verify="bench sweep")
    R("REQ-2", "Output", value="5.0 V / 1.5 A (this build); 12 V / 1.5 A assembly variant", source="brief s.4",
      verify="calc fb_vout, bench load step")
    R("REQ-3", "Ambient temperature", value="-40..85 C, industrial-range parts", source="brief s.4, s.6",
      verify="calc tj_u1_max, tj_d1_max; part ratings")
    R("REQ-4", "Module size", value="50 x 35 mm, 15 mm tall", source="brief s.4, s.6", verify="board outline, BOM heights")
    R("REQ-5", "Two input connectors (terminal and jack), two output connectors", source="brief s.2", verify="BOM")
    d.assume("A-1", "Automotive input = ISO 16750-2 load dump with central suppression (24 V system, Us* <= 58 V): "
             "D2 (VBR >= 60 V) does not conduct on it; ISO 7637-2 fast pulses are clamped by D2 (600 W, VC 87 V "
             "at 6.9 A) and blocked when negative by D1 (100 V). Unsuppressed load dump (Us up to 202 V) is out of scope")
    d.assume("A-2", "Switching frequency ~390 kHz (brief s.8 open): the LMR38020's 400 kHz reference design point at 48 V "
             "(DS Table 9-1), set by the basic RT 68 k; 60 V / 5 V gives a 215 ns on-time, above the 131 ns minimum")
    d.assume("A-3", "Mounting: four M3 holes in the corners (the brief gives no mounting); connectors on the short "
             "edges, inputs west, outputs east")
    d.question("Q-1", "12 V output variant: change RFBB R5 to 11 k (11.9 V), L1 to 33 uH (DS Table 9-1) and the EN divider "
               "R2 to 9.1 k (UVLO ~15 V; a buck needs VIN >= ~14 V for 12 V out). Build a second BOM?",
               blocking=False, default="5 V build only; 12 V variant documented in DESIGN.md")
    d.question("Q-2", "The DC jack (DC-005-A200, the stocked 2.0 mm jack) is rated 30 V / -30..70 C, below the "
               "brief's 50 V / -40 C. Keep it fitted for <= 30 V supplies, or fit a terminal only?", blocking=False,
               default="fit it; silkscreen/label 'jack <= 30 V', 50 V only through J1")
    d.question("Q-3", "Second output connector type (brief: 'two output connectors'): a 2.54 mm 2-pin header is used; "
               "OLinuXino boards take power through a barrel jack or a UEXT/header?", blocking=False,
               default="2-pin 2.54 mm header J4 beside the terminal J3")
    d.question("Q-4", "Input protection level (brief s.8 open): 2 A fuse + series Schottky + 600 W TVS (A-1). "
               "Need ISO 7637-2 pulse 1 (-600 V) or unsuppressed load dump?", blocking=False,
               default="A-1 level")
    d.hazard("HZ-1", "Supply connected reversed", mitigation="D1 (100 V Schottky) blocks; nothing downstream sees "
             "the reversed voltage", parts=["D1"], single_fault_safe=True)
    d.hazard("HZ-2", "Input surge / load dump above 60 V", mitigation="D2 SMBJ54A clamps (VC 87 V at 6.9 A, "
             "U1 abs max 85 V: holds for pulses below ~6 A); F1 opens if D2 fails short", parts=["D2", "F1"],
             single_fault_safe=False)
    d.hazard("HZ-3", "Output short", mitigation="U1 hiccup current limit (ISC 2.6-3.8 A, DS s.7.4); L1 sat 3.4 A [S]",
             parts=["U1", "L1"], single_fault_safe=True)
    d.hazard("HZ-4", "Above 30 V on the DC jack J2 (Q-2)", mitigation="label; 50 V supplies use J1",
             parts=["J2"], single_fault_safe=False)


def input_stage(d):
    w = Wiring(d, "IN", "Input: terminal + jack, fuse, reverse-polarity Schottky, TVS, bulk",
               "D1 in series blocks reversal (0.6-0.7 V at 1.1 A); D2 after D1 clamps positive surges; C1 damps the "
               "input LC of the supply lead and C2-C4", domain="PWR")
    w.add(P.TERM_5_08, "J1", {"1": "VIN_RAW", "2": "GND"}, notes="input 8-50 V: pin 1 = +")
    w.add(P.JACK_DC005, "J2", {"PIN": "VIN_RAW", "SLEEVE": "GND", "SW": "GND"},
          notes="input jack, centre +; rated 30 V (Q-2)")
    w.add(P.FUSE_2A, "F1", {"1": "VIN_RAW", "2": "VIN_F"}, notes="2 A: 1.1 A max input at 8 V")
    w.add(P.SS310B, "D1", {"2": "VIN_F", "1": "VIN"}, p_diss=0.8,
          notes="series reverse-polarity Schottky (pin 1 K on VIN); 0.7 V x 1.1 A at 8 V in, full load")
    w.add(P.SMBJ54A, "D2", {"1": "VIN", "2": "GND"}, notes="TVS after D1 (a reversed supply cannot drive it)")
    w.add(P.C_BULK, "C1", {"1": "VIN", "2": "GND"}, notes="input damping, 47 uF 100 V electrolytic")


def buck(d):
    w = Wiring(d, "BUCK", "LMR38020 synchronous buck, 388 kHz, 5 V / 1.5 A",
               "FB: 1.0 V x (1 + 120 k / 30 k) = 5.00 V. EN: 1.25 V x (1 + 100 k / 22 k) = 6.9 V on, 6.1 V off. "
               "RT 68 k: 388 kHz (DS eq. 2). PG unused.", domain="PWR",
               nets=[("SW", (-3.5, V_IN_TRANSIENT + 0.5), "switching", {"i_max": 1.5, "i_peak": 2.0}),
                     ("EN", (0, 11), "signal"), ("RT", (0, 1.0), "analog"), ("FB", (0, 1.1), "analog")])
    d.domain("BOOT", ref="BUCK/SW", kind="selv", description="LMR38020 BOOT rides on SW")
    w.b.net("BOOT", v=(0, 5.5), kind="signal", domain="BOOT")
    w.add(P.LMR38020, "U1", {"GND": "GND", "EP": "GND", "EN": "EN", "VIN": "VIN", "RT": "RT", "FB": "FB",
                             "BOOT": "BOOT", "SW": "SW"},
          nc=["PG"], nc_reason="PG unused; DS Table 6-1: can be left open when not used")
    w.C("C2", "4.7uF", 100, "VIN", "GND", pkg="1210", note="CIN >= 4.7 uF, rated 2 x VIN (DS s.9.2.2.6)")
    w.C("C3", "4.7uF", 100, "VIN", "GND", pkg="1210", note="CIN, second: ~2 uF each left at 50 V")
    w.C("C4", "100nF", 100, "VIN", "GND", note="CHF 100 nF 100 V X7R at VIN/GND (DS s.9.2.2.6)")
    w.C("C5", "100nF", 50, "BOOT", "SW", note="CBOOT 100 nF >= 16 V (DS s.9.2.2.7)")
    w.add(P.L_15U, "L1", {"1": "SW", "2": "+5V"}, notes="15 uH (DS eq. 10, K = 0.4 of 2 A at 50 V in)")
    w.R("R1", RENT, "VIN", "EN", note="EN UVLO top (RENT)", p_diss=V_IN_TRANSIENT ** 2 / (RENT + RENB) * RENT / (RENT + RENB))
    w.R("R2", RENB, "EN", "GND", note="EN UVLO bottom (RENB, 10-100 k, DS s.9.2.2.8)")
    w.R("R3", R_T, "RT", "GND", note="RT 68 k: 388 kHz (DS eq. 2; basic value)")
    w.R("R4", RFBT, "+5V", "FB", note="RFBT 120 k (DS s.9.2.2.3: 100 k recommended, 1 M max)")
    w.R("R5", RFBB, "FB", "GND", note="RFBB 30 k: 5.00 V (12 V variant: 11 k, Q-1)")


def output(d):
    w = Wiring(d, "OUT", "Output: capacitors, power LED, terminal and header", "COUT 3 x 22 uF (DS Table 9-1: 5 V, "
               "400 kHz, 48 V)", domain="PWR", nets=[("LED_A", (0, 5.5), "signal")])
    for ref in ("C6", "C7", "C8"):
        w.C(ref, "22uF", 25, "+5V", "GND", pkg="1206", diel="X5R", note="COUT 22 uF 25 V (also fits the 12 V variant)")
    w.C("C9", "100nF", 50, "+5V", "GND", note="HF output capacitor (DS s.9.2.2.5: 1-100 nF)")
    w.R("R6", 2.2e3, "+5V", "LED_A", note="LED 1.3 mA at 5 V (12 V variant: 4.7 k)")
    # forward biased only (anode through R6 from +5V, cathode on GND): at most its ~2.2 V forward drop across it
    w.add(P.LED_G, "LED1", {"1": "GND", "2": "LED_A"}, v_across=2.2, notes="output-on indicator (pin 1 K)")
    w.add(P.TERM_5_08, "J3", {"1": "+5V", "2": "GND"}, notes="output: pin 1 = +")
    w.add(P.HDR_1x2, "J4", {"1": "+5V", "2": "GND"}, notes="output header: pin 1 = +")


def calcs(d):
    c = d.calc
    c("fb_vout", 1.0 * (1 + RFBT / RFBB), "V", "VREF (1 + RFBT/RFBB), DS eq. 1", limit=5.10)
    c("fb_vout_12v_variant", 1.0 * (1 + RFBT / 11e3), "V", "RFBB 11 k (Q-1)")
    c("en_von", 1.25 * (1 + RENT / RENB), "V", "VEN-H (1 + RENT/RENB), DS eq. 13", limit=V_IN[0], note="UVLO on below the 7.4 V minimum VIN")
    c("en_voff", 1.10 * (1 + RENT / RENB), "V", "VEN-L (1 + RENT/RENB)")
    c("en_max", V_IN_TRANSIENT * RENB / (RENT + RENB), "V", "EN at 60 V; EN abs max VIN + 0.3 V", limit=V_IN_TRANSIENT)
    d_min = V_OUT[1] / V_IN_TRANSIENT
    c("t_on_min", d_min / F_SW * 1e9, "ns", "D/fSW at 60 V in (DS tON-min 131 ns max)", limit=131 * 1.3, op=">=")
    d_max = 1 - 300e-9 * F_SW
    c("vin_dropout", (V_OUT[1] + I_OUT[2] * (0.303 + 0.047)) / d_max, "V", "(VOUT + I (RDS-HS + DCR)) / (1 - tOFF-min fSW)",
      limit=V_IN[0], note="5 V holds down to the 7.4 V minimum VIN")
    ripple = (V_IN[2] - V_OUT[1]) * V_OUT[1] / V_IN[2] / (F_SW * L_H)
    c("l_ripple_pp", ripple, "A", "(VIN - VOUT) VOUT / (VIN fSW L) at 50 V", limit=0.4 * 2.0)
    c("l_min_subharmonic", 0.25 * V_OUT[1] / F_SW * 1e6, "uH", "M VOUT / fSW, M 0.25 (DS eq. 11)", limit=L_H * 1e6)
    c("l_peak", I_OUT[2] + ripple / 2, "A", "IOUT + ripple/2", limit=3.4 * 0.8, note="SWPA8040S150MT Isat 3.4 A [S]")
    i_in_max = V_OUT[1] * I_OUT[2] / 0.85 / V_IN[0]
    c("i_in_max", i_in_max, "A", "POUT / (eta 0.85 x 7.4 V)", limit=1.2)
    c("fuse_margin", i_in_max / 2.0, "", "input max / F1 rating (466: derate to ~0.8 at 85 C)", limit=0.75)
    c("cin_irms", I_OUT[2] / 2, "A", "IOUT/2 (DS eq. 12): shared by C2/C3")
    p_d1 = 0.7 * i_in_max
    c("p_d1", p_d1, "W", "VF ~0.7 V (DS 0.85 V at 3 A) x input max at 8 V in")
    c("tj_d1_max", 85 + p_d1 * 60, "C", "85 C + P x RthJA 60 K/W (DS, 5 x 5 cm copper)", limit=150)
    # U1 loss at 50 V in, 1.5 A: conduction D*I^2*RHS + (1-D)*I^2*RLS + switching 0.5 V I (tr+tf) fSW (tr+tf ~ 20 ns
    # assumed) + IQ x VIN
    dd = V_OUT[1] / V_IN[2]
    p_u1 = dd * I_OUT[2] ** 2 * 0.303 + (1 - dd) * I_OUT[2] ** 2 * 0.133 + 0.5 * V_IN[2] * I_OUT[2] * 20e-9 * F_SW + 0.01
    c("p_u1", p_u1, "W", "D I^2 RHS + (1-D) I^2 RLS + 0.5 V I 20 ns fSW at 50 V, 1.5 A")
    c("tj_u1_max", 85 + p_u1 * 35, "C", "85 C + P x 35 K/W (DS RthJA 42.9 JEDEC, 29 on TI EVM; 35 assumed for 50 x 35 mm)",
      limit=150)
    c("p_l1", (I_OUT[2] ** 2 + ripple ** 2 / 12) * 0.047, "W", "Irms^2 x DCR 47 mOhm [S]")


def waivers(d):
    w = d.waive
    w("protect.threat", r"VIN_RAW declares threat '(surge|esd)'", "D2 (SMBJ54A) sits one series element in, after "
      "F1 and the reverse-polarity Schottky D1, so a reversed supply cannot forward-bias it; D1 carries a positive "
      "surge or ESD to D2 and blocks a negative one (100 V)")
    w("rating.voltage", r"J2 .*VIN_RAW and GND", "Q-2 / HZ-4: the stocked DC jacks are rated 30 V; the jack is "
      "for <= 30 V supplies (labelled), 50 V supplies use the terminal J1. Waived on the record, not hidden")
    w("rating.voltage", r"D2 .*VIN and GND", "VIN's 60 V is the transient D2 exists to clamp (REQ-1); the steady "
      "maximum is 50 V - 0.6 V < VRWM 54 V, and VBR >= 60 V keeps it off on a 58 V suppressed load dump (A-1)")
    w("protect.threat", r"\+5V declares threat 'overcurrent'", "U1's hiccup current limit (ISC 2.6-3.8 A) protects "
      "the output; an output fuse would only add loss")
    w("protect.entry_fuse", r"\+5V", "as the +5V overcurrent waiver: the output is a converter's current-limited rail")
    w("protect.threat", r"\+5V declares threat 'esd'", "short in-enclosure lead to the OLinuXino; 66 uF of output "
      "capacitance absorbs an 8 kV / 150 pF contact discharge (< 20 mV)")


def operating(d):
    """Operating facts and priced terms for haslam (written as dcdc-50v-buck.haslam_intent.json)."""
    # the cell's switched bus is the steady range 7.4-50 V: the 60 V transient is a short event (its ring margin is
    # reviewed by hand against 24.5 V), not an operating corner. Round 3 put 60 V / 1.5 A in the thermal corners (0.97 W in U1)
    u = d.converter("U1", "buck", vin="VIN", vout="+5V", v_in=V_IN, v_out=V_OUT,
                    i_out=I_OUT, eta=(0.84, 0.89), f_sw_Hz=F_SW, fb="BUCK/FB", v_ref=1.0, abs_max_V=85,
                    tj_max_C=150, theta_jb_C_W=13.6,
                    why="LMR38020 synchronous buck, 388 kHz, 7.4-60 V in (8-50 V after D1, 60 V transients), "
                        "5 V / 0.05-1.5 A; efficiency 84-89 % at 0.3-1.5 A (DS front page, VOUT 5 V 400 kHz: ~89 % at 24 V, "
                        "~85 % at 48 V, 1.5 A; my RDS(on) estimate, 0.64 W, was low)",
                    source="LMR38020 DS ZHCSOE3C s.7.1 (85 V), s.7.3 (RthJB 13.6 K/W), s.7.4 (VREF 1.0 V), Table 8-1")
    k = d.haslam
    # d.converter keeps f_sw_Hz for calcs but does not write it into the intent (FRICTION.md F22): without this haslam
    # took a 1 MHz class value for every corner
    k.part("U1", f_sw_Hz=F_SW, why="RT 68 k: 388 kHz (LMR38020 DS eq. 2; PFM below ~0.5 A peak, DS s.7.4)")
    # a second hard overshoot term for the 60 V transient (85 - 60 - 0.5 = 24.5 V) is refused by haslam.intent (two
    # hard terms of equal specificity on one cell, FRICTION.md F23); the converter's 34.5 V bound stays, and the
    # review compares the evaluated ring with 24.5 V by hand
    k.part("J3", I_A=list(I_OUT), I_sustained_A=I_OUT[1],
           why="the module's load (OLinuXino) on the output terminal: up to REQ-2's 1.5 A, typically 0.8 A")
    k.part("J4", I_A=[0.0, 0.0, 1.5], I_sustained_A=0.0, why="second output: either connector may carry the load")
    k.cable("J1", 2.0, why="supply lead from the battery/24 V bus, ~2 m assumed")
    k.cable("J3", 0.5, why="output lead to the OLinuXino, ~0.5 m assumed")
    return u


def board(d):
    h = 3.2
    d.board("main", width_mm=BOARD_W, height_mm=BOARD_H, layers=2, thickness_mm=1.6, copper_oz=1.0, quantity=5,
            holes=[Hole(h, h, 3.2), Hole(BOARD_W - h, h, 3.2), Hole(h, BOARD_H - h, 3.2),
                   Hole(BOARD_W - h, BOARD_H - h, 3.2)],
            max_component_height_mm=15, board_json=True,
            outline_required="REQ-4: module size 50 x 35 mm",
            # every net at >= 0.55 mm: haslam's router necks whole power nets to the board minimum (obd-solar
            # FRICTION #47/#59); 0.2 mm left 1.5 A nets (+5V, SW) failing the width gate on 3 of 3 seeds. 0.55 mm is
            # the IPC-2221 width for 1.5 A at 10 C rise (width_check) and still enters the 1.27 mm-pitch U1 pins
            min_track_mm=0.55,
            # GND pours on both layers: the U1 exposed pad's heat spreader and the return plane under the hot loop
            # and FB. Without them (round 2) haslam.excite put U1 at 195-209 C (hard limit 150 C) and FB pickup at
            # 89-1327 mV (limit 10 mV) on all three seeds: GND was routed as tracks
            zones=[{"net": "GND", "layer": "B.Cu", "name": "GND_B", "rect": [0, 0, BOARD_W, BOARD_H]},
                   {"net": "GND", "layer": "F.Cu", "name": "GND_F", "rect": [0, 0, BOARD_W, BOARD_H]}],
            notes="REQ-4 module 50 x 35 x 15 mm. Inputs on the west edge, outputs on the east edge (A-3); "
                  "2-layer, bottom mostly GND for the U1 exposed pad's heat")
    # connectors fixed by the mechanics: wire entries / plug opening on the board edge (A-3)
    d.place.fixed("J1", 5.2, 9.8, rotation=270, source="input terminal on the west edge, wire entry west (A-3)")
    d.place.fixed("J2", 10.67, 25.4, rotation=0, source="DC jack on the west edge, opening flush with the edge (A-3)")
    d.place.fixed("J3", 44.8, 17.0, rotation=90, source="output terminal on the east edge, wire entry east (A-3)")
    d.place.fixed("J4", 46.0, 23.5, rotation=0, source="output header on the east edge below J3 (A-3)")


def placement(d):
    # Facts, not distances (layout-intent-from-datasheets): the hot loop, SW node and FB pickup are priced by the
    # converter's cell and terms (d.converter above); decoupling by the build's inferred relations. Only the FB
    # divider's high-impedance node gets a short-copper relation the physics does not cover for a resistor.
    pl = d.place
    f = d.find_part
    for r in ("R4", "R5"):
        pl.near(f(r), "U1.5", "close", note="FB divider at FB (U1.5): short high-impedance node (DS s.11.1)")


def build():
    d = Design("dcdc-50v-buck", title="8-50 V input buck module, 5 V / 1.5 A",
               description="LMR38020 80 V synchronous buck, reverse-polarity Schottky, TVS, 50 x 35 mm",
               revision="A", author="haslamsynth design agent", brief=BRIEF, ambient_c=(-40, 85))
    nets(d)
    intent(d)
    input_stage(d)
    buck(d)
    output(d)
    calcs(d)
    waivers(d)
    operating(d)
    board(d)
    placement(d)
    return d
