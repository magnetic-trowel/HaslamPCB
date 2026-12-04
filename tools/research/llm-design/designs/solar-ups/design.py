# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""solar-ups: solar MPPT charger + 4S LiFePO4 battery + regulated 12 V load bus with seamless wall-wart fallback,
run on a time-of-use schedule by an ESP32-C6 (DESIGN.md has the trade study and the numbers).

Power paths:
  panel -> LM74700 ideal diode (reverse/night block) -> BQ24650 synchronous buck (MPP input regulation, CC/CV)
        -> 10 mOhm charge sense (INA226 #1, 0x40) -> VBAT
  battery -> 10 A fuse -> 10 mOhm shunt (INA226 #2, 0x41) -> VBAT
  VBAT -> LM5175 4-switch buck-boost (12.24 V, DCM at light load, hardware UVLO, ESP enable) -> VLOAD
  wall wart -> LM74700 ideal diode (ESP may disable it) -> VLOAD
  max(VBAT, wall) -> 2 x B5819W -> TPS62933 -> +3V3 -> FireBeetle 2 ESP32-C6
The ESP32 trims the charger's MPP set point and charge voltage by filtered PWM (both default to safe values when it
is absent), switches the battery output on in expensive hours (NTP time), and turns the wall path's ideal diode off
while the battery supplies the load, so the 12.24 V bus never draws from a wall wart up to ~12.8 V.
"""
import importlib.util
from pathlib import Path

from haslamsynth import Design, Hole
from haslamsynth.wiring import Wiring

_spec = importlib.util.spec_from_file_location("solar_ups_parts", Path(__file__).with_name("parts.py"))
P = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(P)

BRIEF = (
    "Power some 12-volt stuff (a router and other 12 V devices, today on a wall wart that outputs just over 12 V and "
    "2 A) from a solar panel and battery as well as the wall wart. The lithium-ion battery is nominally 13 and some "
    "volts and hooked up to a solar panel. MPPT from the solar panel into the battery, correct charge control for the "
    "battery, and output to the load of regulated maybe 12.1 V. If the battery charge is below some chosen amount, "
    "drop back to the wall wart: either through an ideal diode with everything else set a little higher, or actually "
    "switched. Everything as efficient as possible. Choose to draw from the battery at certain times of day when "
    "power is most expensive, so it needs a clock: a DFRobot ESP32-C6 module that gets the time over Wi-Fi. "
    "A board that could be sent to JLC.")

# Values used by both the circuit and the calcs (one place)
R_VFB_TOP, R_VFB_BOT, R_VFB_INJ = 280e3, 49.9e3, 1.07e6      # BQ24650 charge voltage (VREG 2.1 V)
R_MPP_TOP, R_MPP_BOT, R_MPP_INJ = 133e3, 10e3, 40.2e3        # BQ24650 MPPSET (1.2 V)
R_FB_TOP, R_FB_BOT = 143e3, 10e3                             # LM5175 FB (0.8 V)
R_UV_TOP, R_UV_BOT = 220e3, 24e3                             # LM5175 EN/UVLO (1.23 V, 3.5 uA hysteresis)
R_SNS = 0.010                                                # every 10 mOhm sense resistor
F_BB = 300e3                                                 # LM5175 RT = 84.5 k (DS 9.2.2.2)


class Blk(Wiring):
    def __init__(self, d, name, title, description, nets=()):
        super().__init__(d, name, title=title, description=description, domain="LV", nets=nets)


def g(d, name, v, kind, i=None, **kw):
    return d.net(name, domain="LV", v=v, kind=kind, i_max=i, **kw)


# =============================================================================================

def intent(d):
    R = d.require
    R("REQ-1", "Solar input with maximum power point tracking", value="12 V-class panel (36 cells, Vmp ~18 V, Voc <= 25 V "
      "cold); BQ24650 input-voltage regulation at a set point the ESP32 trims 10.2-21.1 V (perturb and observe on the "
      "INA226 #1 power reading); 17.2 V with the ESP32 absent", source="user", verify="bench: panel emulator sweep")
    R("REQ-2", "Battery charge control", value="4S LiFePO4 with its own BMS: CC 4.0 A (40 mV / 10 mOhm), CV 13.88 V "
      "default, ESP32-trimmable 13.57-14.43 V (never above 14.45 V whatever the PWM does), termination at C/10, "
      "charging only at 0-45 C (battery NTC)", source="user (correct charge control)", verify="calc vfb_*, bench")
    R("REQ-3", "Regulated load bus from the battery", value="12.24 V +/-1.5 %, 3 A max, 2 A typical (router + 12 V "
      "devices), from a 11.3-14.6 V battery (buck-boost)", source="user (regulated ~12.1 V)", verify="calc vout")
    R("REQ-4", "Wall-wart fallback without interruption", value="wall wart -> ideal diode -> load bus; the battery "
      "path regulates above it; while the battery supplies the load the ESP32 turns the wall ideal diode off so the "
      "wall wart supplies nothing below 12.24 V + its body diode (~0.6 V)", source="user", verify="bench")
    R("REQ-5", "Fall back to the wall below a chosen battery charge", value="firmware: SOC from INA226 #2 coulomb "
      "count (and voltage) below a user threshold turns the battery output off; hardware backstop: LM5175 UVLO off "
      "at 11.3 V, on at 12.1 V", source="user", verify="calc uvlo_*")
    R("REQ-6", "Time-of-use: draw from the battery in expensive hours", value="ESP32-C6 (FireBeetle 2 DFR1075), time "
      "from NTP over Wi-Fi, schedule in firmware", source="user", verify="firmware")
    R("REQ-7", "Efficiency", value="battery -> load >= 95 % at 1-2 A; panel -> battery >= 95 % at 2-4 A; ideal "
      "diodes instead of Schottkys on every power path; board overhead (excluding the ESP32) < 0.2 W",
      source="user (as efficient as possible)", verify="calc loss_*")
    R("REQ-8", "Fail-safe with the ESP32 absent, crashed or in reset", value="battery output off (load on the wall "
      "wart), charging on at 13.88 V and a 17.2 V panel set point", source="design", verify="bench with the module "
      "removed")
    R("REQ-9", "JLC assembly, 2-layer board", source="user", verify="BOM, fab outputs")
    d.assume("A-1", "The battery is a 4S LiFePO4 pack (12.8-13.2 V nominal) with its own BMS that balances cells and "
             "cuts off at its own limits (over/under-voltage, short circuit)")
    d.assume("A-2", "Panel lead <= 5 m, battery lead <= 1 m, load and wall leads <= 2 m; indoor or enclosed board")
    d.question("Q-1", "Battery chemistry: 'lithium-ion, nominally 13 and some volts' read as 4S LiFePO4 (13.2 V "
               "nominal). A 3S/4S NMC pack would need other VFB resistors", blocking=False,
               default="4S LiFePO4 with BMS")
    d.question("Q-2", "Panel: assumed one 12 V-class panel, Voc <= 25 V at the coldest morning, any wattage (the "
               "charger takes at most 4 A, ~58 W into the battery)", blocking=False, default="Voc <= 25 V")
    d.question("Q-3", "Wall wart: 12.0-12.6 V (<= 13 V, also when plugged in reversed), >= 2 A, 5.5 x 2.1 mm centre-positive plug (the PJ-102AH has a 2.0 mm "
               "pin, which takes 2.1 mm plugs)", blocking=False, default="5.5 x 2.1 mm, centre +")
    d.question("Q-4", "PJ-102AH pin mapping taken from KiCad's symbol and footprint (pad 1 = centre pin); confirm "
               "against CUI's drawing before ordering", blocking=False, default="pad 1 = centre = +")
    d.question("Q-5", "The BQ24650 does not charge without a thermistor in its 0-45 C window: fit a 10 k 103AT NTC "
               "on the battery (J6). OK?", blocking=False, default="10 k B3435 (103AT-2) NTC on the battery")
    d.question("Q-6", "FireBeetle 2 ESP32-C6 antenna position: assumed at the non-USB end (as solar-small); pours are "
               "kept off that end", blocking=False)
    d.hazard("HZ-1", "Panel connected reversed", mitigation="U1 (LM74700, ANODE rated -65 V) holds Q1 off; its body "
             "diode is reverse biased", parts=["U1", "Q1"], single_fault_safe=True)
    d.hazard("HZ-2", "Battery connected reversed", mitigation="D3 (SMAJ16A) forward-biases and F1 (10 A) opens; the "
             "pack's BMS short-circuit protection also trips", parts=["D3", "F1"], single_fault_safe=True)
    d.hazard("HZ-3", "Wall wart reversed or above 16 V", mitigation="U5 (LM74700) blocks reverse; D6 (SMAJ16A) clamps "
             "surges on the load bus", parts=["U5", "D6"], single_fault_safe=False)
    d.hazard("HZ-4", "ESP32 drives the charge-voltage PWM to 0 V (bug)", mitigation="the injection resistor is sized "
             "so 0 V gives 14.43 V, inside LiFePO4 absorb; the BMS is the backstop", parts=["R16"],
             single_fault_safe=True)
    d.hazard("HZ-5", "Short on the load output", mitigation="LM5175 cycle-by-cycle limit and hiccup mode (MODE = "
             "49.9 k); the wall wart's own limit; fuse F1 on the battery", parts=["U3", "F1"], single_fault_safe=True)


def nets(d):
    g(d, "GND", 0, "ground", 8)
    d.domain("LV", ref="GND", kind="selv", description="everything; panel <= 25 V, battery and loads <= 15 V")
    # connector-side nets that a reversed cable drives negative: own domains, so only they get wide spacing
    d.domain("PVRAW", ref="GND", kind="selv", description="panel lead before the ideal diode; -25..25 V")
    d.domain("BATRAW", ref="GND", kind="selv", description="battery lead before the fuse; -16..16 V")
    d.domain("WALLRAW", ref="GND", kind="selv", description="wall-wart lead before the ideal diode; -13..16 V")
    d.net("PV_RAW", domain="PVRAW", v=(-25, 25), kind="power", i_max=4.0, external=True,
          threats=("reverse_polarity", "esd", "surge"))
    d.net("BAT_RAW", domain="BATRAW", v=(-16, 16), kind="high_current", i_max=5.0, external=True,
          threats=("reverse_polarity", "overcurrent", "esd"))
    # reversed: at most the wall wart's own voltage (Q-3: <= 12.6 V, 13 V with tolerance); forward: D6's clamp onset
    d.net("WALL_RAW", domain="WALLRAW", v=(-13, 16), kind="power", i_max=3.0, external=True,
          threats=("reverse_polarity", "esd"))
    # the panel at its MPP (~18 V); the dark panel's input node sits at VBAT - 0.7 V (Q2's body diode), which the
    # interval (0, 25) covers
    g(d, "PV_IN", (0, 25), "power", 4.0, v_typ=(10.0, 18.0, 25.0))
    g(d, "CHG_OUT", (0, 15), "power", 4.5)
    g(d, "VBAT", (0, 15), "power", 5.0, v_typ=(11.3, 13.2, 14.45))
    g(d, "BAT_F", (-1, 15), "high_current", 5.0)
    g(d, "VLOAD", (0, 15), "power", 3.0, v_typ=(12.0, 12.24, 12.6), external=True,
      threats=("overcurrent", "esd"))
    g(d, "VAUX", (0, 15), "power", 0.2)
    g(d, "+3V3", (0, 3.4), "power", 0.5)
    for nm, kind in (("I2C_SDA", "signal"), ("I2C_SCL", "signal"), ("INA_ALERT", "signal"), ("STAT1", "signal"),
                     ("STAT2", "signal"), ("BB_PGOOD", "signal"), ("BB_OFF", "signal"), ("WALL_OFF", "signal"),
                     ("CHG_OFF", "signal"), ("MPP_PWM", "signal"), ("VFB_PWM", "signal")):
        g(d, nm, (0, 3.4), kind)
    g(d, "TS", (0, 3.4), "analog", external=True, threats=("esd",))
    # PV_IN - PV_RAW: forward the channel/body-diode drop; dark panel PV_IN at VBAT - 0.7 V over a 0 V panel; reversed
    # panel -25 V under a PV_IN of up to 14.5 V
    d.v_rel("PV_IN", "PV_RAW", -0.7, 40, why="ideal diode U1/Q1: forward drop only; reverse is blocked (dark or "
            "reversed panel under the battery-held PV_IN)")
    d.v_rel("CHG_OUT", "VBAT", -0.1, 0.1, why="R2 (10 mOhm) joins them: 4.5 A charge, inrush into C9 limited by "
            "the battery lead; BQ24650 SRP-SRN abs max +/-0.5 V")
    d.v_rel("VLOAD", "WALL_RAW", -0.7, 28, why="ideal diode U5/Q8: forward drop only; reverse is blocked (VLOAD 15 V "
            "over a reversed 13 V wall wart)")


def panel(d):
    b = Blk(d, "PV", "Panel input: LM74700 ideal diode (reverse and night block), TVS, reservoir",
            "U1 drives Q1 as an ideal diode: 20 mV forward regulation, reverse current blocked within 0.75 us (DS "
            "p.1). EN tied to ANODE: always on with the panel up, 0 A from the battery side at night.")
    d.domain("PVIDG", ref="PV_RAW", kind="selv", description="U1 gate and charge pump, relative to ANODE (PV_RAW)")
    # charge pump: V(VCAP) - V(ANODE) turns off at 13.9 V max (DS 6.5); GATE <= VCAP
    b.b.net("PVID_G", v=(0, 13.9), kind="signal", domain="PVIDG")
    b.b.net("PVID_CAP", v=(0, 13.9), kind="power", domain="PVIDG")
    b.add(P.TERM_5_08, "J1", {"1": "PV_RAW", "2": "GND"}, notes="panel: pin 1 = +, label '<= 25 V Voc'")
    b.add(P.LM74700, "U1", {"ANODE": "PV_RAW", "CATHODE": "PV_IN", "GATE": "PVID_G", "VCAP": "PVID_CAP",
                            "EN": "PV_RAW", "GND": "GND"}, notes="EN = ANODE: always on (DS Table 5-1)")
    b.add(P.CSD18543, "Q1", {"S": "PV_RAW", "D": "PV_IN", "G": "PVID_G"}, i_through=4.0,
          p_diss=4.0 ** 2 * 0.0099 * 1.4, notes="ideal-diode FET: 4 A x 13.9 mOhm (10 V gate, 100 C) = 0.22 W")
    b.C("C1", "100nF", 25, "PVID_CAP", "PV_RAW", note="VCAP >= 0.1 uF to ANODE (DS 6.3)", v_across=13.9)
    b.add(P.SMAJ26A, "D1", {"1": "PV_IN", "2": "GND"}, notes="TVS after Q1 (a reversed panel cannot drive it)")
    b.add(P.C_BULK, "C2", {"1": "PV_IN", "2": "GND"}, notes="hot-plug damping (BQ24650 DS 9.2.2.5: high-ESR bulk)")


def charger(d):
    b = Blk(d, "CHG", "BQ24650 synchronous MPPT buck charger, 4 A, PWM-trimmed MPP and charge voltage",
            f"MPPSET: VPV = 1.2(1 + {R_MPP_TOP/1e3:g}k/{R_MPP_BOT/1e3:g}k) + (1.2 - Vpwm) x {R_MPP_TOP/1e3:g}k/"
            f"{R_MPP_INJ/1e3:g}k. VFB: VBAT = 2.1(1 + {R_VFB_TOP/1e3:g}k/{R_VFB_BOT/1e3:g}k) + (2.1 - Vpwm) x "
            f"{R_VFB_TOP/1e3:g}k/{R_VFB_INJ/1e3:g}k. Both PWM nodes float with the ESP32 absent (defaults). "
            "Q5 pulls MPPSET below 75 mV: charge off. TS: 103AT NTC on J6 with the DS's 5.23 k/30.1 k divider "
            "(0-45 C).",
            nets=[("CHG_VCC", (0, 25), "power"), ("REGN", (0, 6.3), "power"), ("VREF", (0, 3.4), "power"),
                  ("CHG_SW", (-2, 25.7), "switching", {"i_max": 4.0, "i_peak": 4.6}),
                  ("CHG_LG", (0, 6.3), "signal"), ("MPPSET", (0, 3.4), "analog"), ("VFB", (0, 2.6), "analog"),
                  ("MPP_F1", (0, 3.4), "analog"), ("MPP_F2", (0, 3.4), "analog"),
                  ("VFB_F1", (0, 3.4), "analog"), ("VFB_F2", (0, 3.4), "analog")])
    d.domain("CHGBST", ref="CHG/CHG_SW", kind="selv", description="BQ24650 BTST and HIDRV ride on PH")
    b.b.net("CHG_BST", v=(0, 6.3), kind="signal", domain="CHGBST")
    b.b.net("CHG_HG", v=(0, 6.3), kind="signal", domain="CHGBST")
    b.add(P.BQ24650, "U2", {"VCC": "CHG_VCC", "MPPSET": "MPPSET", "STAT1": "STAT1", "TS": "TS", "STAT2": "STAT2",
                            "VREF": "VREF", "TERM_EN": "VREF", "VFB": "VFB", "SRN": "VBAT", "SRP": "CHG_OUT",
                            "GND": "GND", "REGN": "REGN", "LODRV": "CHG_LG", "PH": "CHG_SW", "HIDRV": "CHG_HG",
                            "BTST": "CHG_BST"},
          notes="TERM_EN = VREF: termination on (DS Table: must not float)")
    b.R("R1", 10, "PV_IN", "CHG_VCC", pkg="1206", note="VCC filter 10 Ohm (DS pin 1)", v_across=0.1,
        p_diss=0.01 ** 2 * 10)
    b.C("C3", "1uF", 50, "CHG_VCC", "GND", pkg="0805", note="VCC 1 uF (DS pin 1)")
    b.C("C4", "1uF", 16, "REGN", "GND", note="REGN 1 uF (DS pin 12)")
    b.C("C5", "1uF", 16, "VREF", "GND", note="VREF 1 uF (DS pin 6)")
    b.add(P.B5819W, "D2", {"1": "CHG_BST", "2": "REGN"}, i_through=0.05,
          notes="bootstrap Schottky REGN -> BTST: 40 V (the DS part is a 30 V dual: 1 V over a 25 V panel + REGN)")
    b.C("C6", "100nF", 50, "CHG_BST", "CHG_SW", note="bootstrap 0.1 uF (DS pin 14/16)", v_across=6.3)
    # power stage
    b.add(P.CSD18543, "Q2", {"D": "PV_IN", "S": "CHG_SW", "G": "CHG_HG"}, i_through=4.0,
          p_diss=0.8 * 4.0 ** 2 * 0.0156 * 1.4 + 0.5 * 18 * 4.0 * 10e-9 * 600e3,
          notes="high side: D 0.8 x 4 A^2 x 21.8 mOhm (4.5-6 V gate, hot) + switching 0.22 W = 0.50 W")
    b.add(P.CSD18543, "Q3", {"D": "CHG_SW", "S": "GND", "G": "CHG_LG"}, i_through=4.0,
          p_diss=0.2 * 4.0 ** 2 * 0.0156 * 1.4, notes="low side: (1-D) x 4 A^2 x 21.8 mOhm = 0.07 W")
    b.add(P.L_10U, "L1", {"1": "CHG_SW", "2": "CHG_OUT"}, i_through=4.0,
          notes="10 uH, 15.5 A sat: ripple 0.5 A p-p at 18 -> 14.2 V, 600 kHz (DS eq. 13)")
    b.add(P.R_10M, "R2", {"1": "CHG_OUT", "2": "VBAT"}, v_across=0.05, p_diss=4.0 ** 2 * R_SNS,
          notes="charge sense: 40 mV / 10 mOhm = 4.0 A (DS 7.5); also INA226 #1's shunt")
    b.C("C7", "10uF", 35, "PV_IN", "GND", pkg="1210", note="CIN 2 x 10 uF X7R 35 V (DS 9.2.2.2: ~20 uF at 3-4 A)",
        fields={"Ceff": "~5 uF at 18 V (X7R 1210 35 V) [S]"})
    b.C("C8", "10uF", 35, "PV_IN", "GND", pkg="1210", note="CIN", fields={"Ceff": "~5 uF at 18 V [S]"})
    b.C("C9", "10uF", 35, "CHG_OUT", "GND", pkg="1210", note="COUT at SRP (DS Table 3 C8)",
        fields={"Ceff": "~6 uF at 14 V [S]"})
    b.C("C10", "10uF", 35, "VBAT", "GND", pkg="1210", note="COUT at SRN (DS Table 3 C9): LC 14.5 kHz",
        fields={"Ceff": "~6 uF at 14 V [S]"})
    b.C("C11", "100nF", 50, "CHG_OUT", "VBAT", note="SRP-SRN differential filter 0.1 uF (DS pin 9)", v_across=0.05)
    b.C("C12", "100nF", 50, "CHG_OUT", "GND", note="SRP common-mode 0.1 uF (DS pin 10)")
    # MPPSET: divider from the panel node, PWM injection, charge-off FET
    b.R("R3", R_MPP_TOP, "PV_IN", "MPPSET", note="MPPSET top")
    b.R("R4", R_MPP_BOT, "MPPSET", "GND", note="MPPSET bottom: 17.16 V with the PWM floating")
    b.R("R5", R_MPP_INJ, "MPP_F2", "MPPSET", note="ESP32 trim: 10.2 V (PWM 3.3 V) to 21.1 V (PWM 0 V)")
    b.R("R6", 10e3, "MPP_PWM", "MPP_F1", note="PWM filter stage 1 (16 Hz)")
    b.C("C13", "1uF", 16, "MPP_F1", "GND")
    b.R("R7", 10e3, "MPP_F1", "MPP_F2", note="PWM filter stage 2 (16 Hz)")
    b.C("C14", "1uF", 16, "MPP_F2", "GND")
    b.add(P.N2N7002, "Q4", {"D": "MPPSET", "S": "GND", "G": "CHG_OFF"}, i_through=0.001,
          notes="charge off: MPPSET < 75 mV (DS pin 2)")
    b.R("R8", 100e3, "CHG_OFF", "GND", note="charging on with the ESP32 absent (REQ-8)")
    # VFB: divider from VBAT, PWM injection, feed-forward cap (DS Table 3 C10 22 pF)
    b.R("R9", R_VFB_TOP, "VBAT", "VFB", note="VFB top")
    b.R("R10", R_VFB_BOT, "VFB", "GND", note="VFB bottom: 13.88 V with the PWM floating")
    b.R("R16", R_VFB_INJ, "VFB_F2", "VFB", note="ESP32 trim: 13.57 V (PWM 3.3 V) to 14.43 V (PWM 0 V)")
    b.C("C15", "22pF", 50, "VBAT", "VFB", diel="C0G", note="feed-forward 22 pF (DS Table 3 C10)")
    b.R("R11", 10e3, "VFB_PWM", "VFB_F1", note="PWM filter stage 1")
    b.C("C16", "1uF", 16, "VFB_F1", "GND")
    b.R("R12", 10e3, "VFB_F1", "VFB_F2", note="PWM filter stage 2")
    b.C("C17", "1uF", 16, "VFB_F2", "GND")
    # TS: VREF - 5.23 k - TS - 30.1 k - GND, NTC TS-GND (DS Table 3 R9, R10: 0-45 C with a 103AT-2)
    b.R("R13", 5.23e3, "VREF", "TS", note="TS top (DS Table 3 R9)")
    b.R("R14", 30.1e3, "TS", "GND", note="TS bottom (DS Table 3 R10)")
    b.C("C18", "100nF", 16, "TS", "GND", note="NTC lead filter")
    b.add(P.JST_PH2, "J6", {"1": "TS", "2": "GND"}, notes="battery NTC 10 k 103AT-2 (Q-5)")
    # charge monitor
    b.add(P.INA226, "U6", {"Vin+": "CHG_OUT", "Vin-": "VBAT", "Vbus": "PV_IN", "VS": "+3V3", "GND": "GND",
                           "SDA": "I2C_SDA", "SCL": "I2C_SCL", "~{Alert}": "INA_ALERT", "A0": "GND", "A1": "GND"},
          notes="0x40: charge current on R2 (shared with U2's sense, zero extra loss) and the panel voltage on VBUS")
    b.C("C19", "100nF", 16, "+3V3", "GND", note="U6 VS bypass")


def battery(d):
    b = Blk(d, "BAT", "Battery: 10 A fuse, reverse crowbar TVS, 10 mOhm shunt (INA226 #2)",
            "INA226 #2 IN+ on the battery side: positive = discharge. VBUS = VBAT.")
    b.add(P.TERM_5_08, "J2", {"1": "BAT_RAW", "2": "GND"}, notes="battery: pin 1 = +")
    b.add(P.FUSE_10A, "F1", {"1": "BAT_RAW", "2": "BAT_F"}, notes="10 A: 4 A charge, 3.5 A discharge max")
    b.add(P.SMAJ16A, "D3", {"1": "BAT_F", "2": "GND"}, notes="surge clamp; reversed battery -> forward -> F1 opens")
    b.add(P.R_10M, "R15", {"1": "BAT_F", "2": "VBAT"}, v_across=0.05, p_diss=4.0 ** 2 * R_SNS,
          notes="battery shunt: 4 A -> 40 mV (INA226 81.92 mV full scale), 0.16 W")
    b.add(P.INA226, "U7", {"Vin+": "BAT_F", "Vin-": "VBAT", "Vbus": "VBAT", "VS": "+3V3", "GND": "GND",
                           "SDA": "I2C_SDA", "SCL": "I2C_SCL", "~{Alert}": "INA_ALERT", "A0": "+3V3", "A1": "GND"},
          notes="0x41: battery current for coulomb counting (SOC, REQ-5)")
    b.C("C20", "100nF", 16, "+3V3", "GND", note="U7 VS bypass")


def boost(d):
    b = Blk(d, "BB", "LM5175 4-switch buck-boost VBAT -> VLOAD 12.24 V, 300 kHz, DCM + hiccup",
            "FB 0.8 x (1 + 143 k / 10 k) = 12.24 V. EN/UVLO divider from VBAT: on at 12.1 V, off at 11.3 V; Q9 holds "
            "EN low (shutdown, 1.4 uA) unless the ESP32 pulls BB_OFF low (R27 pulls it up: off by default). "
            "ISNS+/- shorted to VLOAD (average current loop unused). BIAS from VLOAD (> 8 V: VCC from the output).",
            nets=[("BB_SW1", (-1, 15.5), "switching", {"i_max": 3.6, "i_peak": 4.2}),
                  ("BB_SW2", (-1, 15.5), "switching", {"i_max": 3.6, "i_peak": 4.2}),
                  ("BB_CS", (-0.1, 0.1), "sense", {"i_max": 3.6}),
                  ("BB_CSF", (-0.3, 0.3), "sense"), ("BB_CSGF", (-0.3, 0.3), "sense"),
                  ("BB_VCC", (0, 7.9), "power"), ("BB_LD1", (0, 7.9), "signal"), ("BB_LD2", (0, 7.9), "signal"),
                  ("BB_EN", (0, 3.6), "analog"), ("BB_MODE", (0, 2.0), "analog"), ("BB_RT", (0, 2.0), "analog"),
                  ("BB_SLOPE", (0, 3.6), "analog"), ("BB_SS", (0, 1.3), "analog"), ("BB_COMP", (0, 3.6), "analog"),
                  ("BB_COMPR", (0, 3.6), "analog"), ("FB", (0, 1.0), "analog")])
    d.domain("BBBST1", ref="BB/BB_SW1", kind="selv", description="LM5175 BOOT1/HDRV1 ride on SW1")
    d.domain("BBBST2", ref="BB/BB_SW2", kind="selv", description="LM5175 BOOT2/HDRV2 ride on SW2")
    b.b.net("BB_BOOT1", v=(0, 7.9), kind="signal", domain="BBBST1")
    b.b.net("BB_HD1", v=(0, 7.9), kind="signal", domain="BBBST1")
    b.b.net("BB_BOOT2", v=(0, 7.9), kind="signal", domain="BBBST2")
    b.b.net("BB_HD2", v=(0, 7.9), kind="signal", domain="BBBST2")
    b.add(P.LM5175, "U3", {"EN/UVLO": "BB_EN", "VIN": "VBAT", "VISNS": "VBAT", "MODE": "BB_MODE", "DITH": "GND",
                           "RT/SYNC": "BB_RT", "SLOPE": "BB_SLOPE", "SS": "BB_SS", "COMP": "BB_COMP", "AGND": "GND",
                           "FB": "FB", "VOSNS": "VLOAD", "ISNS(-)": "VLOAD", "ISNS(+)": "VLOAD", "CSG": "BB_CSGF",
                           "CS": "BB_CSF", "PGOOD": "BB_PGOOD", "SW2": "BB_SW2", "HDRV2": "BB_HD2",
                           "BOOT2": "BB_BOOT2", "LDRV2": "BB_LD2", "PGND": "GND", "VCC": "BB_VCC", "BIAS": "VLOAD",
                           "LDRV1": "BB_LD1", "BOOT1": "BB_BOOT1", "HDRV1": "BB_HD1", "SW1": "BB_SW1",
                           "PowerPAD": "GND"},
          notes="DITH = AGND: dithering off (DS pin 5)")
    # power stage: QH1 Q10, QL1 Q11, QL2 Q12, QH2 Q13 (DS Fig. 24)
    b.add(P.CSD18543, "Q10", {"D": "VBAT", "S": "BB_SW1", "G": "BB_HD1"}, i_through=3.6,
          p_diss=0.95 * 3.0 ** 2 * 0.0099 * 1.4 + 0.5 * 14.6 * 3.0 * 8e-9 * F_BB,
          notes="buck high side: 0.12 W conduction + 0.05 W switching at 3 A")
    b.add(P.CSD18543, "Q11", {"D": "BB_SW1", "S": "BB_CS", "G": "BB_LD1"}, i_through=3.6,
          p_diss=0.2 * 3.0 ** 2 * 0.0099 * 1.4, notes="buck low side")
    b.add(P.CSD18543, "Q12", {"D": "BB_SW2", "S": "BB_CS", "G": "BB_LD2"}, i_through=3.6,
          p_diss=0.11 * 3.6 ** 2 * 0.0099 * 1.4 + 0.5 * 12.4 * 3.6 * 8e-9 * F_BB,
          notes="boost low side at 11.3 V in")
    b.add(P.CSD18543, "Q13", {"D": "VLOAD", "S": "BB_SW2", "G": "BB_HD2"}, i_through=3.6,
          p_diss=3.6 ** 2 * 0.0099 * 1.4, notes="boost high side (on through the whole buck mode)")
    b.add(P.L_10U, "L2", {"1": "BB_SW1", "2": "BB_SW2"}, i_through=3.6,
          notes="10 uH: ripple 0.65 A p-p at 14.6 V in (buck), 0.33 A at 11.3 V (boost); same part as L1")
    b.add(P.R_10M, "R17", {"1": "BB_CS", "2": "GND"}, v_across=0.1, p_diss=0.3 * 3.6 ** 2 * R_SNS,
          notes="RSENSE 10 mOhm: buck valley limit >= 5.3 A, boost peak >= 11.9 A (DS 7.5)")
    b.R("R18", 100, "BB_CS", "BB_CSF", note="CS filter 100 Ohm (DS Fig. 24)")
    b.R("R19", 100, "GND", "BB_CSGF", note="CSG filter 100 Ohm (DS Fig. 24)")
    b.C("C21", "47pF", 50, "BB_CSF", "BB_CSGF", diel="C0G", note="CS filter 47 pF (DS Fig. 24)", v_across=0.6)
    b.C("C22", "100nF", 25, "BB_BOOT1", "BB_SW1", note="CBOOT1 0.1 uF (DS Fig. 24)", v_across=7.9)
    b.C("C23", "100nF", 25, "BB_BOOT2", "BB_SW2", note="CBOOT2 0.1 uF", v_across=7.9)
    b.C("C24", "1uF", 16, "BB_VCC", "GND", note="CVCC 1 uF (DS Fig. 24)")
    b.C("C25", "100nF", 25, "VLOAD", "GND", note="CBIAS 0.1 uF (DS Fig. 24)")
    b.C("C26", "100nF", 25, "VBAT", "GND", note="VIN/VISNS bypass")
    for i, ref in enumerate(("C27", "C28", "C29")):
        b.C(ref, "10uF", 25, "VBAT", "GND", pkg="1210", note="CIN (buck input ripple, DS eq. 21: 1.5 A rms)",
            fields={"Ceff": "~6 uF at 14 V (X7R 1210 25 V) [S]"})
    for ref in ("C30", "C31", "C32"):
        b.C(ref, "10uF", 25, "VLOAD", "GND", pkg="1210", note="COUT (boost output ripple)",
            fields={"Ceff": "~6 uF at 12 V [S]"})
    b.add(P.C_BULK, "C33", {"1": "VLOAD", "2": "GND"}, notes="COUT bulk 470 uF (DS eq. 20: 9 mV ripple at 3 A)")
    b.add(P.C_BULK, "C34", {"1": "VBAT", "2": "GND"}, notes="CIN bulk: the battery lead's inductance")
    # control pins
    b.R("R20", 49.9e3, "BB_MODE", "GND", note="RMODE 49.9 k: DCM, hiccup on (DS pin 4)")
    b.R("R21", 84.5e3, "BB_RT", "GND", note="RT 84.5 k: 300 kHz (DS 9.2.2.2)")
    b.C("C35", "180pF", 50, "BB_SLOPE", "GND", diel="C0G", note="CSLOPE: 0.45 x dead-beat 400 pF (DS eq. 25)")
    b.C("C36", "100nF", 16, "BB_SS", "GND", note="CSS 0.1 uF: 14 ms soft start (DS eq. 27)")
    b.R("R22", 10e3, "BB_COMP", "BB_COMPR", note="Rc1 10 k (DS Fig. 24)")
    b.C("C37", "22nF", 16, "BB_COMPR", "GND", note="Cc1 22 nF (DS Fig. 24)")
    b.C("C38", "100pF", 50, "BB_COMP", "GND", diel="C0G", note="Cc2 100 pF (DS Fig. 24)")
    b.R("R23", R_FB_TOP, "VLOAD", "FB", note="FB top")
    b.R("R24", R_FB_BOT, "FB", "GND", note="FB bottom: 12.24 V")
    b.R("R25", R_UV_TOP, "VBAT", "BB_EN", note="UVLO top")
    b.R("R26", R_UV_BOT, "BB_EN", "GND", note="UVLO bottom")
    b.add(P.N2N7002, "Q9", {"D": "BB_EN", "S": "GND", "G": "BB_OFF"}, i_through=0.001,
          notes="holds EN/UVLO < 0.4 V: shutdown")
    b.R("R27", 100e3, "+3V3", "BB_OFF", note="battery output off with the ESP32 absent or in reset (REQ-8)")


def wall(d):
    b = Blk(d, "WALL", "Wall-wart input: LM74700 ideal diode onto the load bus, ESP32 disable; load outputs, TVS",
            "U5 drives Q8 as an ideal diode from the wall wart to VLOAD. With the battery output on, the ESP32 sets "
            "WALL_OFF high: Q14 pulls EN low, Q8 turns off and the wall wart supplies the load only through Q8's body "
            "diode, i.e. never while VLOAD is regulated at 12.24 V and the wall wart is below ~12.8 V.")
    d.domain("WALLIDG", ref="WALL_RAW", kind="selv", description="U5 gate and charge pump, relative to ANODE")
    b.b.net("WID_G", v=(0, 13.9), kind="signal", domain="WALLIDG")
    b.b.net("WID_CAP", v=(0, 13.9), kind="power", domain="WALLIDG")
    # pulled up from WALL_RAW through R28, down to GND by Q14 (its body diode clamps a reversed wall wart at -0.7 V)
    b.b.net("WALL_EN", v=(-0.7, 16), kind="signal", domain="LV")
    b.add(P.BARREL, "J4", {"TIP": "WALL_RAW", "SLEEVE": "GND"}, nc=["SW"],
          nc_reason="plug-detect switch unused (the ideal diode handles an absent wall wart)",
          notes="wall-wart input, 5.5 x 2.1 mm centre + (Q-3)")
    b.add(P.LM74700, "U5", {"ANODE": "WALL_RAW", "CATHODE": "VLOAD", "GATE": "WID_G", "VCAP": "WID_CAP",
                            "EN": "WALL_EN", "GND": "GND"})
    b.add(P.CSD18543, "Q8", {"S": "WALL_RAW", "D": "VLOAD", "G": "WID_G"}, i_through=3.0,
          p_diss=2.0 ** 2 * 0.0099 * 1.4, notes="ideal-diode FET: 2 A x 13.9 mOhm = 0.06 W")
    b.C("C39", "100nF", 25, "WID_CAP", "WALL_RAW", note="VCAP >= 0.1 uF (DS 6.3)", v_across=13.9)
    b.R("R28", 100e3, "WALL_RAW", "WALL_EN", note="EN high with a wall wart present (EN sink 3 uA at 12 V)")
    b.add(P.N2N7002, "Q14", {"D": "WALL_EN", "S": "GND", "G": "WALL_OFF"}, i_through=0.001,
          notes="ESP32 turns the wall path off while the battery supplies the load")
    b.R("R29", 100e3, "WALL_OFF", "GND", note="wall path on with the ESP32 absent (REQ-8)")
    b.add(P.SMAJ16A, "D6", {"1": "VLOAD", "2": "GND"}, notes="load-bus surge clamp")
    b.add(P.TERM_5_08, "J3", {"1": "VLOAD", "2": "GND"}, notes="12 V load output: pin 1 = +")
    b.add(P.BARREL, "J5", {"TIP": "VLOAD", "SLEEVE": "GND"}, nc=["SW"], nc_reason="plug-detect switch unused",
          notes="12 V load output for the router's lead (a male-male 5.5 x 2.1 mm cable)")


def supply(d):
    b = Blk(d, "PWR", "+3V3: Schottky OR of battery and wall wart, TPS62933 buck (12 uA Iq, PFM)",
            "The ESP32 runs from whichever of the battery and the wall wart is present, so neither a flat battery nor "
            "a wall outage stops the controller. FB: 0.8 x (1 + 1 M / 316 k) = 3.33 V.",
            nets=[("SW3", (-0.7, 15.5), "switching", {"i_max": 0.5}), ("SS3", (0, 1.5), "analog"),
                  ("FB3", (0, 1.0), "analog"), ("FF3", (0, 3.4), "analog")])
    d.domain("BST3", ref="PWR/SW3", kind="selv", description="TPS62933 BST rides on SW3")
    b.b.net("BST3", v=(0, 5.5), kind="signal", domain="BST3")
    b.add(P.B5819W, "D4", {"1": "VAUX", "2": "VBAT"}, i_through=0.1, notes="OR: battery")
    b.add(P.B5819W, "D5", {"1": "VAUX", "2": "WALL_RAW"}, i_through=0.1,
          notes="OR: wall wart (a reversed wall wart puts 16 V + VAUX across it: 40 V part)")
    b.add(P.TPS62933, "U4", {"VIN": "VAUX", "GND": "GND", "SW": "SW3", "BST": "BST3", "SS": "SS3", "FB": "FB3"},
          nc=["RT", "EN"], nc_reason="RT floating: 500 kHz; EN floating: enabled (DS Table 7-1)")
    b.C("C40", "10uF", 35, "VAUX", "GND", pkg="1206", diel="X5R", note="CIN 10 uF (DS 10.2.2.9)")
    b.C("C41", "100nF", 50, "VAUX", "GND", note="CIN HF")
    b.C("C42", "100nF", 25, "BST3", "SW3", note="BST 100 nF (DS 10.2.2.5)", v_across=5.5)
    b.C("C43", "33nF", 16, "SS3", "GND", note="SS 33 nF: ~5 ms (DS 10.2.2.4)")
    b.add(P.L_3V3, "L3", {"1": "SW3", "2": "+3V3"}, notes="4.7 uH at 500 kHz (DS Table 10-2)")
    b.C("C44", "22uF", 10, "+3V3", "GND", pkg="0805", diel="X5R", note="COUT (Table 10-2)")
    b.C("C45", "22uF", 10, "+3V3", "GND", pkg="0805", diel="X5R")
    b.R("R30", 1e6, "+3V3", "FB3", note="FB top")
    b.R("R31", 316e3, "FB3", "GND", note="FB bottom: 3.33 V")
    b.R("R32", 100e3, "+3V3", "FF3", note="series R of the feed-forward branch (solar-small RESULTS-fb)")
    b.C("C46", "22pF", 50, "FF3", "FB3", diel="C0G", note="feed-forward across R30")


def control(d):
    b = Blk(d, "CTL", "FireBeetle 2 ESP32-C6: I2C to both INA226, charger status, enables, PWM trims",
            "I2C on IO6/IO7 (the C6 low-power I2C pins). LEDC PWM at ~20 kHz on IO21 (MPP) and IO22 (VFB).")
    fb = b.add(P.FIREBEETLE, "M1", {
        "3V3_1": "+3V3", "3V3_2": "+3V3", "GND1": "GND", "GND2": "GND",
        "IO6": "I2C_SDA", "IO7": "I2C_SCL", "IO1": "STAT1", "IO2": "STAT2", "IO3": "TS", "IO4": "INA_ALERT",
        "IO5": "BB_PGOOD", "IO18": "BB_OFF", "IO19": "WALL_OFF", "IO19B": "WALL_OFF", "IO20": "CHG_OFF",
        "IO20B": "CHG_OFF", "IO21": "MPP_PWM", "IO22": "VFB_PWM"},
        notes="our +3V3 back-feeds the module's TPS62A02 output (solar-small DESIGN.md 4.4); IO3 reads the battery "
              "NTC (TS) while the charger's VREF is up")
    fb.nc_pins("VIN", reason="module VIN feeds its own 5 V-max regulator and CN3165 charger: never connect")
    fb.nc_pins("RST", "IO8", "IO9", "IO15", reason="RST and the strapping pins IO8/IO9 stay on the module's own "
               "buttons; IO15 drives the module LED")
    fb.nc_pins("IO14", "IO16", "IO17", "IO23", reason="spare GPIO")
    fb.nc_pins("NC1", "NC2", "NC3", "NC4", "NC5", reason="NC on the module (V1.1 schematic)")
    b.R("R33", 4.7e3, "+3V3", "I2C_SDA", note="I2C pull-up (2 x INA226, 400 kHz)")
    b.R("R34", 4.7e3, "+3V3", "I2C_SCL", note="I2C pull-up")
    b.R("R35", 10e3, "+3V3", "INA_ALERT", note="open-drain alert pull-up (both INA226)")
    b.R("R36", 100e3, "+3V3", "STAT1", note="BQ24650 STAT1 open drain (low = charging)")
    b.R("R37", 100e3, "+3V3", "STAT2", note="BQ24650 STAT2 open drain (low = done)")
    b.R("R38", 100e3, "+3V3", "BB_PGOOD", note="LM5175 PGOOD open drain")


def waivers(d):
    w = d.waive
    w("rules.pin_escape", r"U1\.[1245] ", "IPC-2221B B2 asks 0.6 mm for 31-50 V; U1's own SOT-23 pins sit 0.35 mm "
      "apart at those voltages (VCAP to GND: 25 V panel + 13.9 V charge pump; GATE to CATHODE: reversed panel), "
      "which TI rates (ANODE -65 V, VCAP 15 V over ANODE). The escape must leave on the side away from the high-"
      "voltage neighbour; see FRICTION.md")
    w("protect.threat", r"PV_RAW declares threat '(esd|surge)'", "D1 sits one series element in, after the ideal diode "
      "Q1, so a reversed panel cannot forward-bias it; Q1's body diode carries a positive surge to D1")
    w("protect.entry_fuse", r"PV_RAW", "a panel is current-limited by itself (Isc); a fuse would only add loss")
    w("protect.threat", r"WALL_RAW declares threat 'esd'", "D6 on VLOAD behind Q8's body diode clamps positive "
      "surges; a negative one is blocked by U5/Q8 (ANODE -65 V)")
    w("protect.entry_fuse", r"WALL_RAW", "the wall wart is current-limited (2 A class adapter)")
    w("protect.threat", r"VLOAD declares threat 'overcurrent'", "LM5175 cycle-by-cycle limit with hiccup (MODE "
      "49.9 k) and the wall wart's own limit; a fuse in the 3 A load path would cost efficiency (HZ-5)")
    w("protect.entry_fuse", r"VLOAD", "as the VLOAD overcurrent waiver")


def calcs(d):
    c = d.calc
    vb = lambda vp: 2.1 * (1 + R_VFB_TOP / R_VFB_BOT) + (2.1 - vp) * R_VFB_TOP / R_VFB_INJ
    c("vfb_default", 2.1 * (1 + R_VFB_TOP / R_VFB_BOT), "V", "2.1(1 + Rt/Rb), PWM node floating", limit=14.0,
      note="LiFePO4 ~95 % SOC float-safe (REQ-2, REQ-8)")
    c("vfb_max", vb(0.0), "V", "PWM 0 V", limit=14.45, note="HZ-4: a stuck-low PWM stays inside LiFePO4 absorb")
    c("vfb_min", vb(3.3), "V", "PWM 3.3 V", limit=13.6, note="~90 % SOC ceiling for long life")
    c("vfb_leak_err", 100e-9 * 1 / (1 / R_VFB_TOP + 1 / R_VFB_BOT + 1 / R_VFB_INJ) * (1 + R_VFB_TOP / R_VFB_BOT) * 1e3,
      "mV", "IVFB 100 nA x (Rt||Rb||Rinj) x gain", limit=40)
    vm = lambda vp: 1.2 * (1 + R_MPP_TOP / R_MPP_BOT) + (1.2 - vp) * R_MPP_TOP / R_MPP_INJ
    c("mpp_default", 1.2 * (1 + R_MPP_TOP / R_MPP_BOT), "V", "PWM floating: ~0.8 x Voc of a 36-cell panel")
    c("mpp_max", vm(0.0), "V", "PWM 0 V", limit=21.0, op=">=")
    c("mpp_min", vm(3.3), "V", "PWM 3.3 V (below VBAT: charger sleeps)", limit=14.5)
    c("mpp_step_mV", 3.3 / 1024 * R_MPP_TOP / R_MPP_INJ * 1e3, "mV", "10-bit PWM step at the panel")
    c("i_charge", 0.040 / R_SNS, "A", "VIREG_CHG 40 mV / Rsr (DS 7.5)", limit=4.2)
    c("lc_resonance_kHz", 1 / (2 * 3.1416 * (10e-6 * 12e-6) ** 0.5) / 1e3, "kHz", "L1 10 uH, ~12 uF effective",
      limit=17, note="DS 9.2.2.3: 12-17 kHz")
    c("i_ripple_chg", 18 * (14.2 / 18) * (1 - 14.2 / 18) / (600e3 * 10e-6), "A", "DS eq. 13 at 18 -> 14.2 V", limit=1.6)
    vout = 0.8 * (1 + R_FB_TOP / R_FB_BOT)
    c("vout", vout, "V", "0.8(1 + Rt/Rb)", limit=12.5, note="REQ-3; above the wall wart's ~12.0-12.3 V")
    c("vout_min", 0.788 * (1 + R_FB_TOP / R_FB_BOT) * 0.99, "V", "VREF 0.788 V min, 1 % resistors", limit=11.9,
      op=">=")
    on = (1.23 - 2e-6 * R_UV_TOP * R_UV_BOT / (R_UV_TOP + R_UV_BOT)) * (R_UV_TOP + R_UV_BOT) / R_UV_BOT
    c("uvlo_on", on, "V", "(1.23 - 2 uA x Rt||Rb)(Rt + Rb)/Rb", note="standby source current raises EN (DS 7.5)")
    c("uvlo_off", on - 3.5e-6 * R_UV_TOP, "V", "on - 3.5 uA x Rt (DS 7.5 hysteresis)", limit=11.0, op=">=")
    c("uvlo_divider_uA", 14.0 / (R_UV_TOP + R_UV_BOT) * 1e6, "uA", "standing drain at 14 V", limit=80)
    il_boost = 12.24 * 3.0 / (11.3 * 0.95)
    c("il_boost_peak", il_boost + 11.3 ** 2 * (12.24 - 11.3) / (2 * 10e-6 * F_BB * 12.24 ** 2), "A",
      "DS eq. 15-16 at 11.3 V in, 3 A out", limit=0.119 / R_SNS * 0.7)
    c("buck_valley_limit", 0.0532 / R_SNS, "A", "VCS(BUCK) min 53.2 mV / Rsense", limit=3.6, op=">=")
    c("cslope_deadbeat_pF", 2e-6 * 10e-6 / (R_SNS * 5) * 1e12, "pF", "gm 2 uS x L / (Rs x 5) (DS eq. 25)")
    # losses at the typical operating point: battery -> 2 A load at 12.24 V from 13.2 V (buck mode)
    io, vi = 2.0, 13.2
    d_buck = 12.24 / vi
    p_cond = d_buck * io ** 2 * 0.0099 * 1.2 + (1 - d_buck) * io ** 2 * 0.0099 * 1.2 + io ** 2 * 0.0099 * 1.2
    p_sw = 0.5 * vi * io * 8e-9 * F_BB
    p_l = io ** 2 * 0.0132
    p_rs = (1 - d_buck) * io ** 2 * R_SNS + (io * 12.24 / vi) ** 2 * R_SNS
    p_gate = 4 * 11.1e-9 * 7.35 * F_BB * vi / 7.35 * 0.5
    p_bb = p_cond + p_sw + p_l + p_rs + p_gate + 1.65e-3 * vi
    c("loss_bb_W", p_bb, "W", "FETs 1.2 x 9.9 mOhm, switching, L 13.2 mOhm, sense and battery shunt, gate drive",
      note=f"efficiency {24.48 / (24.48 + p_bb) * 100:.1f} % at 2 A (REQ-7)")
    c("eff_bb_pct", 24.48 / (24.48 + p_bb) * 100, "%", "2 A at 12.24 V from 13.2 V", limit=95, op=">=")
    ic, vpv, vbat = 3.0, 18.0, 13.6
    dc = vbat / vpv
    p_chg = (dc * ic ** 2 * 0.0156 * 1.2 + 0.5 * vpv * ic * 10e-9 * 600e3 + (1 - dc) * ic ** 2 * 0.0156 * 1.2
             + ic ** 2 * (0.0132 + R_SNS) + vpv * 2 * 5.6e-9 * 600e3 + (vbat * ic / vpv) ** 2 * 0.0099 * 1.2)
    c("eff_chg_pct", vbat * ic / (vbat * ic + p_chg) * 100, "%", "3 A at 13.6 V from an 18 V panel, incl. Q1",
      limit=95, op=">=")
    idle = 0.080e-3 * 18 + 0.080e-3 * 12.3 + 2 * 330e-6 * 3.3 + 14 * (14 / (R_UV_TOP + R_UV_BOT)) \
        + 14 * 14 / (R_VFB_TOP + R_VFB_BOT) + 12e-6 * 13.2
    c("overhead_mW", idle * 1e3, "mW", "2 x LM74700 80 uA, 2 x INA226 330 uA, UVLO and VFB dividers, TPS62933 Iq",
      limit=200, note="REQ-7, excluding the ESP32 and the converters' own switching losses")
    c("fuse_margin", 4.0 / 10.0, "", "max battery current / F1 rating", limit=0.75)
    c("shunt_v_max", 4.0 * R_SNS * 1e3, "mV", "4 A x 10 mOhm (INA226 81.92 mV full scale)", limit=81.9)


def operating(d):
    k, f = d.haslam, d.find_part
    u2, u3 = f("U2"), f("U3")
    d.converter("U2", "buck", vin="PV_IN", vout="CHG_OUT", v_in=(14.5, 18.0, 25.0), v_out=(11.3, 13.6, 14.45),
                i_out=(0.05, 2.5, 4.0), eta=(0.93, 0.97), f_sw_Hz=600e3, fb="CHG/VFB", v_ref=2.1, fb_pickup_pct=0.5,
                abs_max_V=36, tj_max_C=125, theta_jb_C_W=(16.0, 16.0, 20.0),
                hot_loops=[[f("Q2")["D"], f("C7")["1"], f("C7")["2"], f("Q3")["S"]]],
                why="BQ24650 synchronous buck: 4 A charge from a 12 V-class panel at its MPP into a 4S LiFePO4",
                source="BQ24650 DS SLUSA75B p.5 (PH abs max 36 V, TJ 125 C), p.6 (VREG 2.1 V), p.23 (600 kHz), "
                       "7.4 (RθJB 16 C/W)")
    d.converter("U3", "buck_boost", vin="VBAT", vout="VLOAD", v_in=(11.3, 13.2, 14.6), v_out=(12.05, 12.24, 12.43),
                i_out=(0.1, 1.2, 3.0), i_L=(0.1, 1.2, 3.6), eta=(0.93, 0.97), f_sw_Hz=F_BB, fb="BB/FB", v_ref=0.8,
                abs_max_V=60, tj_max_C=125, theta_jb_C_W=(14.9, 14.9, 18.0),
                hot_loops=[[f("Q10")["D"], f("C27")["1"], f("C27")["2"], f("R17")["2"]],
                           [f("Q13")["D"], f("C30")["1"], f("C30")["2"], f("R17")["2"]]],
                why="LM5175 4-switch buck-boost: 12.24 V load bus from a 11.3-14.6 V LiFePO4, router + 12 V devices",
                source="LM5175 DS SNVSA37A p.5 (SW 60 V, TJ 150/125 C), p.6 (VREF 0.8 V), 7.4 (RθJB 14.9 C/W); "
                       "CSD18543Q3A VDS 60 V")
    d.converter("U4", "buck", vin="VAUX", vout="+3V3", v_in=(11.0, 13.0, 14.6), v_out=(3.25, 3.33, 3.4),
                i_out=(0.002, 0.03, 0.35), eta=(0.80, 0.92), f_sw_Hz=500e3, fb="PWR/FB3", v_ref=0.8,
                fb_pickup_pct=2.0, abs_max_V=32, tj_max_C=125, theta_jb_C_W=(19.3, 19.3, 24.0),
                why="TPS62933 PFM buck for the ESP32-C6 (Wi-Fi peaks 350 mA)",
                source="TPS62933 DS SLUSEA4D 6.1 (SW 32 V), Table 9-1 (RT open: 500 kHz), 6.4 (RθJB 19.3 C/W)")
    k.net("PV_IN", 18.0, range_V=(10.0, 25.0), source="U1", from_="PV_RAW", kind="linear", eta=(0.995, 0.999),
          why="ideal diode U1/Q1: 20 mV regulation, 4 A x 10 mOhm")
    k.net("VAUX", 12.9, range_V=(10.6, 14.3), source="D4", from_="VBAT", kind="linear", eta=(0.95, 0.98),
          why="B5819W OR: ~0.3 V at 30 mA")
    # loads haslam cannot infer from copper
    k.part("J3", I_A=(0.0, 1.2, 3.0), why="12 V load: router + devices, 2 A typical on the wall wart today (brief)")
    k.part("J2", I_A=(-4.0, 1.0, 3.5), why="battery: charge up to 4 A in, discharge to 3.5 A at 11.3 V")
    k.cable("J1", 5.0, why="panel lead <= 5 m (A-2)")
    k.cable("J2", 1.0, why="battery lead <= 1 m (A-2)")
    k.cable("J3", 2.0, why="load lead <= 2 m (A-2)")
    k.cable("J4", 1.8, why="wall-wart lead")
    k.cable("J5", 2.0, why="load lead <= 2 m (A-2)")
    k.cable("J6", 1.0, why="battery NTC lead")
    k.term("T-MPP", "limit", "pickup.peak", where={"net": "CHG/MPPSET"}, max="7 mV", rate="1 mW_eq/mV",
           why="MPPSET 1.2 V +/-0.6 % (DS 7.5): pickup within the IC's own accuracy", source="BQ24650 DS p.7")
    k.term("T-CS", "limit", "pickup.peak", where={"net": "BB/BB_CSF"}, max="5 mV", rate="2 mW_eq/mV",
           why="LM5175 current-sense input: 5 mV is 0.5 A of false inductor current at 10 mOhm (DS 9.2.2.7: filter "
               "and Kelvin routing)", source="LM5175 DS p.31 layout")
    k.term("T-HEAT", "limit", "heat.track", max="20 K", rate="5 mW_eq/K",
           why="IPC-2221 conductor rise: net classes are sized for 10 C, 20 K is the ceiling", source="IPC-2221")
    k.term("T-DROP", "limit", "drop.rail", where={"rail": "VLOAD"}, max="100 mV", rate="1 mW_eq/mV",
           why="VLOAD from U3 to J3/J5: 100 mV keeps the bus above a 12.3 V wall wart's ideal diode threshold "
               "margin", source="REQ-4")


def board(d):
    # every position is anchored to an edge (FRICTION.md F18), so a size search moves it with the outline
    W, H = 130, 100
    d.board("main", width_mm=W, height_mm=H, layers=2, thickness_mm=1.6, copper_oz=1.0, quantity=5,
            holes=[Hole(None, None, 3.2, edge=e, along_mm=a, inset=3.5)
                   for e, a in (("north", 3.5), ("north", -3.5), ("south", 3.5), ("south", -66))],
            min_track_mm=0.127, min_clearance_mm=0.15, max_component_height_mm=15,
            zones=[{"net": "GND", "layer": "B.Cu", "name": "GND_B"}, {"net": "GND", "layer": "F.Cu", "name": "GND_F"}],
            keepouts=[{"edge": "south", "depth": 26.9, "from_mm": -60, "to_mm": -56, "layers": ["F.Cu", "B.Cu"],
                       "no": ["pours"], "name": "FireBeetle antenna end (Q-6, assumed): no pour under it"}],
            notes="2-layer, both layers poured with GND. Panel and battery on the west edge, wall wart and loads on "
                  "the east edge, FireBeetle along the south edge with its USB-C at the east edge.")
    fx = d.place.fixed
    fx("J1", edge="west", along_mm=20.0, inset=5.2, rotation=90, source="panel terminal, wire entry facing the west edge")
    fx("J2", edge="west", along=0.5, inset=5.2, rotation=90, source="battery terminal, wire entry facing the west edge")
    fx("J4", edge="east", along_mm=12.0, inset=14.0, rotation=90, source="wall-wart barrel jack, opening at the east edge")
    fx("J3", edge="east", along_mm=34.0, inset=5.2, rotation=270, source="load terminal, wire entry facing the east edge")
    fx("J5", edge="east", along_mm=50.0, inset=14.0, rotation=90, source="load barrel jack, opening at the east edge")
    fx("M1", edge="south", along_mm=-60 + 5.21, inset=26.9 - 1.27, rotation=0,
       source="FireBeetle socket along the south edge (1.5 mm in), USB-C at the east edge (solar-small geometry)")


def placement(d):
    pl, f = d.place, d.find_part
    pl.edge(f("J6"), "west", note="battery NTC lead leaves at the battery side")
    # feedback and set-point nodes are high-impedance: their dividers at the pin (assumed 5 mm, not a datasheet
    # figure; solar-small found 14-31 mm without them, RESULTS-fb.md)
    for r in ("R9", "R10", "R16", "C15"):
        pl.near(f(r), "U2.8", within_mm=5.0, note="BQ24650 VFB (U2.8): short high-impedance node (assumed 5 mm)")
    for r in ("R3", "R4", "R5"):
        pl.near(f(r), "U2.2", within_mm=5.0, note="BQ24650 MPPSET (U2.2) (assumed 5 mm)")
    for r in ("R23", "R24"):
        pl.near(f(r), "U3.11", within_mm=5.0, note="LM5175 FB (U3.11) (assumed 5 mm)")
    for r in ("R30", "R31", "C46"):
        pl.near(f(r), "U4.8", within_mm=5.0, note="TPS62933 FB (U4.8) (assumed 5 mm)")
    pl.near(f("R32"), f("C46"), "tight", note="RFF at its CFF: the FF3 node stays short")


def build():
    d = Design("solar-ups", title="Solar UPS: MPPT LiFePO4 charger and 12 V load bus with wall-wart fallback",
               description="BQ24650 MPPT charger, LM5175 buck-boost load bus, LM74700 ideal diodes, 2 x INA226, "
                           "FireBeetle 2 ESP32-C6 time-of-use control",
               revision="A", author="haslamsynth design agent", brief=BRIEF, ambient_c=(0, 45))
    nets(d)
    intent(d)
    panel(d)
    charger(d)
    battery(d)
    boost(d)
    wall(d)
    supply(d)
    control(d)
    calcs(d)
    waivers(d)
    operating(d)
    board(d)
    placement(d)
    return d
