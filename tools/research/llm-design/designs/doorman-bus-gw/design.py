# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""doorman-bus-gw: ESP32-S3 gateway between a 2-wire TCS/Koch (TC:BUS) intercom bus and home automation.

Architecture (DESIGN.md has the reasoning and numbers):
  J1 (9-pole 3.5 mm pluggable) BUS_A -> D2 (SS34, reverse block) -> BUS_P
     BUS_P -> receiver: fast divider BUS_DIV (ADC IO1 + comparator IN+) vs slow-average divider BUS_REF (IN-),
              U3 TLV7031 -> BUS_RX (IO9): a threshold 16 % below the bus's own average, so any 14-24 V bus works
     BUS_P -> transmitter: Q2 BCP56 constant-current sink (~0.18 A, set by R_E) driven from IO10 (BUS_TX)
     BUS_P -> Q3/Q4 PNP current limiter (~33 mA) -> D3 -> VIN; USB VBUS -> D4 -> VIN; EXT_PWR -> D5 -> VIN
  VIN (220 uF reservoir) -> U1 TPS62933 buck (500 kHz) -> +3V3; EN UVLO 12.2 V on / 7.1 V off on VIN, or VBUS present
  U2 ESP32-S3-WROOM-1 (antenna at the north edge), USB-C with USBLC6 ESD, U6 GAQY252G3S photo-MOSFET relay on J1,
  ADC_IN divider, IO40/IO41 on J1 through U5 ESD + 100 Ohm, red status LED, RGB LED, RESET and BOOT buttons.
"""
import importlib.util
from pathlib import Path

from haslamsynth import Design

_spec = importlib.util.spec_from_file_location("doorman_parts", Path(__file__).with_name("parts.py"))
P = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(P)

BRIEF = (
    "Doorman S3: connect a TCS or Koch 2-wire intercom (TC:BUS, 14-24 V DC, current-modulated, power + data on two "
    "wires) to Home Assistant over Wi-Fi with an ESP32-S3-WROOM-1 (ESPHome). Listen to and send bus telegrams "
    "without disturbing the intercom, monitor the voltage of older analog intercoms on an analog input (up to ~24 V), "
    "and switch a door opener or light with a solid-state relay (up to 40 V, 2.5 A). Powered from the bus or USB-C "
    "(diode-ORed), optional external supply; buck to 3.3 V. USB-C for power, flashing, logs (USB 2.0 FS, ESD). Reset "
    "and flash buttons, red LED, RGB LED. Small square board behind the intercom; all field wiring (bus, relay, "
    "ADC, external power, IO40/IO41) on one pluggable terminal strip; module antenna at an edge with copper keep-out. "
    "Priorities: 1 bus interface (clean receive threshold; transmitter must not short the bus), 2 buck hot loop and "
    "switch node away from the receiver and antenna, 3 relay isolation and 2.5 A contact traces, 4 antenna at an edge, "
    "5 USB pair with ESD.")


def g(d, name, v, kind, i=None, **kw):
    return d.net(name, domain="LV", v=v, kind=kind, i_max=i, **kw)


def intent(d):
    R = d.require
    R("REQ-1", "Bus: 2-wire TCS/Koch TC:BUS, 14-24 V DC; receive and transmit telegrams", value="14-24 V",
      source="brief 2, 4", verify="bench on a TCS bus / controller")
    R("REQ-2", "Relay output: isolated solid-state contact, up to 40 V, 2.5 A; contact traces sized for 2.5 A",
      value="40 V, 2.5 A", source="brief 2, 4, 5.3", verify="width_check on RELAY_A/RELAY_B; bench")
    R("REQ-3", "Analog input for older intercoms", value="0-24 V", source="brief 2, 4", verify="calc")
    R("REQ-4", "MCU ESP32-S3-WROOM-1, ESPHome / Home Assistant", source="brief 4", verify="firmware")
    R("REQ-5", "Power from the bus or USB 5 V, diode-ORed; optional external supply", source="brief 2, 3",
      verify="bench")
    R("REQ-6", "Buck hot loop and switch node away from the bus receiver and the module antenna", source="brief 5.2",
      verify="placement report; physics pickup on BUS_DIV/BUS_REF")
    R("REQ-7", "USB FS pair with ESD protection at the connector", source="brief 5.5", verify="review")
    R("REQ-8", "Small square board, all field wiring on one pluggable terminal strip, antenna at a board edge",
      source="brief 6, 5.4", verify="board outline, board.json")
    d.question("Q-1", "Maximum current the board may draw from the intercom bus (brief 8)", blocking=False,
               default="<= 40 mA: the PNP limiter is set to 33 mA (30-35 mA over Vbe); raise R4 to lower it",
               answer="assumed 40 mA for this test (no customer answer); the limiter value is one resistor")
    d.question("Q-2", "Bus transmitter strength: what sink current pulls a TCS bus low enough for every station, and "
               "is the bus supply current-limited (TCS controllers drive the bus through a current-limited supply)?",
               blocking=False, default="0.18 A constant-current sink (R_E 12 Ohm); bus supply assumed current-limited",
               answer="assumed (public TC:BUS descriptions: stations signal by sinking current from a current-limited "
                      "24 V supply); verify on a real bus before ordering many")
    d.question("Q-3", "External power input (J1.7): which voltage?", blocking=False,
               default="12-24 V DC (the buck's 12 V UVLO is on VIN; a 5 V external supply would not start it)",
               answer="assumed 12-24 V DC")
    d.question("Q-4", "Enclosure: mounting holes, height limit, which edge faces the antenna window?", blocking=False,
               default="no holes (board held by enclosure slots), <= 10 mm parts, antenna on the edge opposite the "
                       "terminal", answer="assumed; no enclosure drawing in the brief")
    d.assume("A-1", "TC:BUS: b-wire is 0 V, a-wire +14..24 V idle; telegrams are 2/4/6 ms pulses in which a station "
             "pulls the a-wire down by sinking current (public descriptions of the TCS bus); our own supply draw "
             "is limited to 33 mA so Wi-Fi bursts cannot look like telegrams")
    d.assume("A-2", "ADC input from older intercoms is a DC/audio-band voltage up to 24 V, ground-"
             "referenced to the bus b-wire")
    d.assume("A-4", "Working voltages (spacing rules): bus and external supply <= 24 V, so BUS_P <= 24.1 V and VIN <= "
             "23.6 V after the SS210 drops; the 28 V TVS standoff and the 45 V clamp cover transients, which IPC-2221B "
             "working-voltage spacing does not. (At 24.5 V on VIN the TPS62933's BST pin would exceed 30 V and need "
             "0.6 mm from its 0.5 mm-pitch SS neighbour.)")
    d.assume("A-3", "Relay contacts switch a door opener/light circuit of <= 40 V (DC or AC peak), possibly tied to "
             "the intercom's own wiring: working voltage to our ground <= 50 V (functional insulation)")
    d.hazard("HZ-1", "Bus wires reversed", mitigation="D2 blocks every bus-side circuit; D1 is bidirectional so it does "
             "not conduct at -24 V", parts=["D1", "D2"], single_fault_safe=True)
    d.hazard("HZ-2", "Transmitter stuck on (firmware crash with BUS_TX high) holds the bus low",
             mitigation="Q2 is a 0.18 A constant-current sink, not a short; R8 pulls BUS_TX low at reset. A stuck "
             "transmitter still blocks bus traffic until reset (watchdog in firmware)", parts=["Q2", "R8"],
             single_fault_safe=False)
    d.hazard("HZ-3", "Relay overloaded above 1.3 A at 80 C ambient (GAQY252G3S derating, DS p.4)",
             mitigation="door openers are pulsed (~1 s); document the 2.5 A rating as 25 C only", parts=["U6"],
             single_fault_safe=False)
    d.hazard("HZ-4", "USB host ground joined to the intercom b-wire while flashing", mitigation="the TCS bus is "
             "floating from earth in normal installations; flash with a laptop on battery if in doubt",
             parts=["J2"], single_fault_safe=False)


def nets(d):
    g(d, "GND", 0, "ground", 0.5)
    d.domain("LV", ref="GND", kind="selv", description="bus side, USB, logic: <= 23.6 V working")
    # field nets that a reversed or wrong wire drives negative: own domains (on GND), so their spacing rule applies
    # only between them and the rest
    d.domain("BUSRAW", ref="GND", kind="selv", description="bus a-wire before D2: -24.5..24.5 V (working; surges are D1/D6's)")
    d.net("BUS_A", domain="BUSRAW", v=(-24.5, 24.5), kind="power", i_max=0.25, external=True,
          threats=("reverse_polarity", "surge", "esd"), v_typ=(14, 22, 24))
    d.domain("EXTRAW", ref="GND", kind="selv", description="external supply before D5: -24.5..24.5 V (working; surges are D1/D6's)")
    d.net("EXT_PWR", domain="EXTRAW", v=(-24.5, 24.5), kind="power", i_max=0.5, external=True,
          threats=("reverse_polarity", "esd"))
    d.domain("ADCRAW", ref="GND", kind="selv", description="analog input from older intercoms: -24.5..24.5 V (working; surges are D1/D6's)")
    d.net("ADC_IN", domain="ADCRAW", v=(-24.5, 24.5), kind="analog", external=True, threats=("esd",))
    g(d, "BUS_P", (0, 24.1), "power", 0.25, v_typ=(13.6, 21.6, 23.6))
    g(d, "VIN", (0, 23.6), "power", 0.5, v_typ=(4.5, 21, 23))
    g(d, "VBUS", (0, 5.5), "power", 0.5, external=True, threats=("esd",))
    g(d, "+3V3", (0, 3.4), "power", 0.5, v_typ=3.33)
    for nm in ("USB_DP", "USB_DN"):
        g(d, nm, (0, 3.6), "diff", external=True, threats=("esd",))
    for nm in ("BUS_DIV", "BUS_REF"):
        g(d, nm, (0, 3.6), "analog")
    # a reversed ADC_IN (-24 V) drives 0.16 mA through R32 into the IO2 protection diode, which holds ADC_SNS above
    # -0.7 V; without that clamp the divider would give -2.1 V
    g(d, "ADC_SNS", (-0.7, 2.3), "analog")
    for nm in ("EXT_IO1", "EXT_IO2"):
        g(d, nm, (-0.5, 3.6), "signal", external=True, threats=("esd",))
    for nm in ("BUS_RX", "BUS_TX", "RELAY_EN", "LED_STAT", "LED_R", "LED_G", "LED_B", "IO40", "IO41",
               "EN", "BOOT"):
        g(d, nm, (0, 3.4), "signal")
    # isolated relay contacts: their own root, REQ-2 / A-3
    d.net("RELAY_B", domain="RLY", v=0, kind="high_current", i_max=2.5, external=True)
    d.domain("RLY", ref="RELAY_B", kind="selv", description="photo-MOSFET relay contacts, isolated (<= 40 V)")
    d.net("RELAY_A", domain="RLY", v=(-40, 40), kind="high_current", i_max=2.5, external=True)


def bus_in(d):
    b = d.block("IN", title="Field terminal, bus protection, bus-power current limiter, supply OR",
                description="D2 blocks a reversed bus for every bus-side circuit; D1 (bidirectional, 28 V) clamps "
                            "surges without conducting on a reversed bus. Q3 passes the bus supply current, Q4 limits "
                            "it to 0.65 V / 20 Ohm = 33 mA so the board's draw cannot modulate the bus like a "
                            "telegram; D3/D4/D5 OR bus, USB and external supply into VIN.", domain="LV")
    for nm, v, kind in (("LIM_E", (0, 24.1), "power"), ("LIM_B", (0, 24.1), "signal"), ("BUS_LIM", (0, 24.1), "power")):
        b.net(nm, v=v, kind=kind, i_max=0.04 if kind == "power" else None)
    b.wire(P.TERM9, "J1", {"1": "BUS_A", "2": "GND", "3": "RELAY_A", "4": "RELAY_B", "5": "ADC_IN", "6": "GND",
                           "7": "EXT_PWR", "8": "EXT_IO1", "9": "EXT_IO2"},
           notes="1 BUS a, 2 BUS b (0 V), 3/4 relay contacts, 5 ADC in, 6 GND, 7 ext supply 12-24 V, 8 IO40, 9 IO41")
    b.wire(P.SMAJ28CA, "D1", {"1": "BUS_A", "2": "GND"}, notes="bus surge clamp, bidirectional: idle at a reversed bus")
    b.wire(P.SS210, "D2", {"1": "BUS_P", "2": "BUS_A"}, notes="reverse block for every bus circuit (K = pin 1)")
    b.wire(P.res(20), "R4", {"1": "BUS_P", "2": "LIM_E"}, notes="limit sense: 0.65 V / 20 Ohm = 33 mA (Q-1)",
           p_diss=0.03)
    b.wire(P.BCP53, "Q3", {"E": "LIM_E", "B": "LIM_B", "C": "BUS_LIM"}, p_diss=0.78,
           notes="pass PNP; 0.78 W for 0.16 s while C3 charges from 0 at 24 V (calc q3_start_energy_s); ~10 mW in steady state")
    b.wire(P.MMBT3906, "Q4", {"E": "BUS_P", "B": "LIM_E", "C": "LIM_B"}, i_through=0.005, notes="limiter: steals Q3's base drive (mA)")
    b.wire(P.res(22e3), "R5", {"1": "LIM_B", "2": "GND"}, notes="Q3 base drive: >= 0.6 mA at 14 V")
    b.wire(P.SS210, "D3", {"1": "VIN", "2": "BUS_LIM"}, notes="OR diode: bus")
    b.wire(P.SS210, "D4", {"1": "VIN", "2": "VBUS"}, notes="OR diode: USB")
    b.wire(P.SS210, "D5", {"1": "VIN", "2": "EXT_PWR"}, notes="OR diode and reverse block: external supply")
    b.wire(P.SMAJ28A, "D6", {"1": "VIN", "2": "GND"}, notes="VIN clamp (external supply surges)")
    b.wire(P.C_BULK, "C3", {"1": "VIN", "2": "GND"}, notes="reservoir: Wi-Fi bursts above the 33 mA bus limit")
    return b


def bus_phy(d):
    b = d.block("BUS", title="TC:BUS receiver (adaptive threshold comparator) and transmitter (current sink)",
                description="BUS_DIV = BUS_P x 12/162 (fast, 11 us); BUS_REF = BUS_P x 10/160 averaged over 94 ms. "
                            "Idle: BUS_DIV / BUS_REF = 1.185, so U3's output is high; a telegram pulse that pulls the "
                            "bus more than 16 % below its own average drives BUS_RX low. R9 adds ~40 mV hysteresis. "
                            "Q2 sinks (3.3 V - 0.44 V - 0.75 V) / 12 Ohm = 0.18 A from BUS_P while BUS_TX is high.",
                domain="LV")
    b.net("TX_B", v=(0, 3.4), kind="signal")
    b.net("TX_E", v=(0, 3.0), kind="power", i_max=0.2)
    b.wire(P.res(150e3), "R10", {"1": "BUS_P", "2": "BUS_DIV"}, notes="fast divider top")
    b.wire(P.res(12e3), "R11", {"1": "BUS_DIV", "2": "GND"}, notes="fast divider bottom: 24 V -> 1.75 V")
    b.wire(P.cap("1nF", 16), "C10", {"1": "BUS_DIV", "2": "GND"}, notes="11 us filter (pulses are ms)")
    b.wire(P.res(150e3), "R12", {"1": "BUS_P", "2": "BUS_REF"}, notes="average divider top")
    b.wire(P.res(10e3), "R13", {"1": "BUS_REF", "2": "GND"}, notes="average divider bottom: 0.844 x BUS_DIV idle")
    b.wire(P.cap("10uF", 10, diel="X5R"), "C11", {"1": "BUS_REF", "2": "GND"}, notes="tau 94 ms average")
    b.wire(P.TLV7031, "U3", {"V+": "+3V3", "V-": "GND", "IN+": "BUS_DIV", "IN-": "BUS_REF", "OUT": "BUS_RX"},
           notes="bus data slicer")
    b.wire(P.cap("100nF", 16), "C12", {"1": "+3V3", "2": "GND"}, notes="U3 supply")
    b.wire(P.res(1e6), "R9", {"1": "BUS_RX", "2": "BUS_DIV"}, notes="hysteresis: 3.3 V x 11.1k / 1M = 37 mV")
    b.wire(P.BCP56, "Q2", {"C": "BUS_P", "B": "TX_B", "E": "TX_E"}, p_diss=0.9,
           notes="TX sink; 0.9 W at a 14 V current-limited bus during a pulse; 4.9 W only on a stiff 24 V bus (Q-2)")
    b.wire(P.res(220), "R7", {"1": "BUS_TX", "2": "TX_B"}, p_diss=0.001, notes="base: 1.8 mA")
    b.wire(P.res(100e3), "R8", {"1": "BUS_TX", "2": "GND"}, notes="TX off while IO10 floats at reset")
    b.wire(P.res(12, pkg="2512"), "R6", {"1": "TX_E", "2": "GND"}, p_diss=0.39,
           notes="sets the sink current: 2.15 V / 12 Ohm = 0.18 A; 0.39 W during a pulse")


def power(d):
    b = d.block("PWR", title="+3V3: TPS62933 buck from VIN, 500 kHz, UVLO 12.2 V on / 7.1 V off or USB present",
                description="EN: R1 3.3 M (VIN) / R2 300 k gives 12.2 V on, 7.1 V off with the 0.7/1.4 uA EN "
                            "currents (DS Eq. 3-4); R3 100 k from VBUS lifts EN to 3.3 V on USB alone. The UVLO "
                            "keeps the converter off while the bus charges C3 through the 33 mA limiter, so the "
                            "ESP32's boot draw cannot latch VIN at the buck's own 3.8 V UVLO.", domain="LV")
    b.net("SW", v=(-0.7, 24.3), kind="switching", i_max=0.6, i_peak=1.2)
    b.net("SS", v=(0, 1.5), kind="analog")
    b.net("FB", v=(0, 1.0), kind="analog")
    b.net("EN_UV", v=(0, 4.6), kind="analog")
    d.domain("BST", ref="PWR/SW", kind="elv", description="TPS62933 BST rides on SW")
    b.net("BST", v=(0, 5.5), kind="signal", domain="BST")
    b.wire(P.TPS62933, "U1", {"VIN": "VIN", "GND": "GND", "SW": "SW", "BST": "BST", "SS": "SS", "FB": "FB",
                              "EN": "EN_UV"}, nc=["RT"], nc_reason="RT floating: 500 kHz (DS Table 7-1)")
    b.wire(P.cap("10uF", 50, pkg="1206", diel="X5R"), "C1", {"1": "VIN", "2": "GND"}, notes="CIN 10 uF (DS 10.2.2.9)")
    b.wire(P.cap("100nF", 50), "C2", {"1": "VIN", "2": "GND"}, notes="CIN HF 100 nF (DS 10.2.2.9)")
    b.wire(P.cap("100nF", 25), "C4", {"1": "BST", "2": "SW"}, notes="BST 100 nF >= 16 V (DS 10.2.2.5)")
    b.wire(P.cap("33nF", 16), "C5", {"1": "SS", "2": "GND"}, notes="SS 33 nF: 5 ms (DS 10.2.2.4)")
    b.wire(P.L_3V3, "L1", {"1": "SW", "2": "+3V3"}, notes="4.7 uH (DS Table 10-2)")
    b.wire(P.cap("22uF", 10, pkg="0805", diel="X5R"), "C6", {"1": "+3V3", "2": "GND"}, notes="COUT (Table 10-2)")
    b.wire(P.cap("22uF", 10, pkg="0805", diel="X5R"), "C7", {"1": "+3V3", "2": "GND"})
    b.wire(P.res(75e3), "R14", {"1": "+3V3", "2": "FB"}, notes="FB top: 75 k / 24 k = Table 10-2's 31.3 k / 10 k ratio in JLC basic values")
    b.wire(P.res(24e3), "R15", {"1": "FB", "2": "GND"}, notes="FB bottom: 0.8 x 4.125 = 3.30 V")
    b.wire(P.res(3.3e6), "R1", {"1": "VIN", "2": "EN_UV"}, notes="UVLO top")
    b.wire(P.res(300e3), "R2", {"1": "EN_UV", "2": "GND"}, notes="UVLO bottom")
    b.wire(P.res(100e3), "R3", {"1": "VBUS", "2": "EN_UV"}, notes="USB present: EN 3.3 V")


def mcu(d):
    b = d.block("MCU", title="ESP32-S3-WROOM-1, reset/boot, LEDs, USB-C", domain="LV",
                description="USB D+/D- on GPIO19/20 (native USB-Serial-JTAG: flashing and logs); ADC1 on IO1/IO2.")
    b.net("CC1", v=(0, 5.5), kind="signal")
    b.net("CC2", v=(0, 5.5), kind="signal")
    b.net("LED_RA", v=(0, 3.4), kind="signal")
    b.net("LED_GA", v=(0, 3.4), kind="signal")
    b.net("LED_BA", v=(0, 3.4), kind="signal")
    b.net("STAT_A", v=(0, 3.4), kind="signal")
    u = b.wire(P.ESP32S3, "U2", {
        "3V3": "+3V3", "GND": "GND", "EN": "EN", "IO0": "BOOT", "USB_D-": "USB_DN", "USB_D+": "USB_DP",
        "IO1": "BUS_DIV", "IO2": "ADC_SNS", "IO9": "BUS_RX", "IO10": "BUS_TX", "IO11": "RELAY_EN",
        "IO4": "LED_R", "IO5": "LED_G", "IO6": "LED_B", "IO7": "LED_STAT", "IO40": "IO40", "IO41": "IO41"})
    u.nc_pins("IO3", "IO45", "IO46", reason="strapping pins left at their internal defaults (DS v1.8 Table 4-1)")
    u.nc_pins("IO8", "IO12", "IO13", "IO14", "IO15", "IO16", "IO17", "IO18", "IO21", "IO35", "IO36", "IO37", "IO38",
              "IO39", "IO42", "IO47", "IO48", "RXD0", "TXD0", reason=P._S3_NC_OK + "; logs go over native USB")
    b.wire(P.cap("10uF", 10, diel="X5R"), "C20", {"1": "+3V3", "2": "GND"}, notes="module 3V3 bulk (DS p.41)")
    b.wire(P.cap("100nF", 16), "C21", {"1": "+3V3", "2": "GND"}, notes="module 3V3 HF (DS p.41)")
    b.wire(P.res(10e3), "R20", {"1": "+3V3", "2": "EN"}, notes="EN RC 10 k / 1 uF (DS p.41)")
    b.wire(P.cap("1uF", 25, diel="X5R"), "C22", {"1": "EN", "2": "GND"}, notes="EN delay")
    b.wire(P.BTN, "SW1", {"1": "EN", "2": "GND"}, notes="RESET")
    b.wire(P.res(10e3), "R21", {"1": "+3V3", "2": "BOOT"}, notes="IO0 high: SPI boot")
    b.wire(P.BTN, "SW2", {"1": "BOOT", "2": "GND"}, notes="BOOT/FLASH (hold during reset)")
    # LEDs: red status driven high by IO7; RGB common anode at +3V3, cathodes sunk by IO4-6
    b.wire(P.res(330), "R22", {"1": "LED_STAT", "2": "STAT_A"}, notes="red ~4 mA")
    b.wire(P.LED_RED, "D20", {"A": "STAT_A", "K": "GND"})
    b.wire(P.LED_RGB, "D21", {"A": "+3V3", "R": "LED_RA", "G": "LED_GA", "B": "LED_BA"},
           i_through={"R": 0.007, "G": 0.012, "B": 0.012, "A": 0.031}, notes="G/B VF 2.6-3.4 V: dim or off from 3.3 V at the top of their VF spread")
    b.wire(P.res(150), "R23", {"1": "LED_R", "2": "LED_RA"}, p_diss=0.008, notes="red ~7 mA")
    b.wire(P.res(33), "R24", {"1": "LED_G", "2": "LED_GA"}, p_diss=0.005, notes="green ~10 mA at VF 2.9 V")
    b.wire(P.res(33), "R25", {"1": "LED_B", "2": "LED_BA"}, p_diss=0.005, notes="blue ~10 mA at VF 2.9 V")
    # USB-C, device (UFP): 5.1 k on CC1/CC2
    b.wire(P.USB_C, "J2", {"A4": "VBUS", "A9": "VBUS", "B4": "VBUS", "B9": "VBUS", "A1": "GND", "A12": "GND",
                           "B1": "GND", "B12": "GND", "SH": "GND", "A5": "CC1", "B5": "CC2", "A6": "USB_DP",
                           "B6": "USB_DP", "A7": "USB_DN", "B7": "USB_DN"},
           nc=["A8", "B8"], nc_reason="SBU unused (USB 2.0)")
    b.wire(P.res(5.1e3), "R26", {"1": "CC1", "2": "GND"}, notes="UFP Rd")
    b.wire(P.res(5.1e3), "R27", {"1": "CC2", "2": "GND"}, notes="UFP Rd")
    b.wire(P.USBLC6, "U4", {"1": "USB_DP", "6": "USB_DP", "3": "USB_DN", "4": "USB_DN", "2": "GND", "5": "VBUS"},
           notes="USB ESD at the connector (REQ-7)")
    b.wire(P.cap("100nF", 16), "C23", {"1": "VBUS", "2": "GND"}, notes="VBUS / U4 bypass")


def relay_io(d):
    b = d.block("IO", title="Relay, analog input, expansion IO", domain="LV",
                description="U6 LED from IO11 through 330 Ohm (6.4 mA, DS 5-30 mA). ADC_IN: 150 k / 12 k, 30 V -> "
                            "2.2 V. IO40/IO41 reach J1 through U5 (ESD) and 100 Ohm.")
    b.net("RLY_LED", v=(0, 3.4), kind="signal")
    b.wire(P.res(330), "R30", {"1": "RELAY_EN", "2": "RLY_LED"}, notes="SSR LED 6.4 mA")
    b.wire(P.res(100e3), "R31", {"1": "RELAY_EN", "2": "GND"}, notes="relay off while IO11 floats at reset")
    b.wire(P.GAQY252, "U6", {"LED_A": "RLY_LED", "LED_K": "GND", "OUT_A": "RELAY_A", "OUT_B": "RELAY_B"},
           notes="isolated contact (REQ-2)")
    b.wire(P.res(150e3), "R32", {"1": "ADC_IN", "2": "ADC_SNS"}, notes="ADC divider top; limits a reversed or surged "
           "input to 0.2 mA into the ESP32's clamp diodes")
    b.wire(P.res(12e3), "R33", {"1": "ADC_SNS", "2": "GND"}, notes="ADC divider bottom: 24 V -> 1.78 V")
    b.wire(P.cap("100nF", 16), "C30", {"1": "ADC_SNS", "2": "GND"}, notes="1.1 ms filter")
    b.wire(P.USBLC6, "U5", {"1": "EXT_IO1", "6": "EXT_IO1", "3": "EXT_IO2", "4": "EXT_IO2", "2": "GND",
                            "5": "+3V3"}, notes="ESD on IO40/IO41 at the terminal")
    b.wire(P.res(100), "R34", {"1": "EXT_IO1", "2": "IO40"}, p_diss=0.001, notes="series R to IO40")
    b.wire(P.res(100), "R35", {"1": "EXT_IO2", "2": "IO41"}, p_diss=0.001, notes="series R to IO41")


def barriers(d):
    d.barrier("LV", "RLY", grade="functional", v_work=50, creepage_mm=0.6, clearance_mm=0.6,
              standard="IPC-2221B Table 6-1 B2 (31-50 V, external, uncoated)",
              source="A-3: relay contact circuit <= 50 V to our ground")


def calcs(d):
    c = d.calc
    vbe = (0.6, 0.65, 0.7)
    c("i_limit", 0.65 / 20 * 1e3, "mA", "Vbe / R4 = 0.65 V / 20 Ohm", note="30-35 mA over Vbe 0.6-0.7 V",
      limit=40)
    c("i_limit_max", vbe[2] / 20 * 1e3, "mA", "0.7 V / 20 Ohm", limit=40)
    c("bus_power_min", (14 - 0.45 - 0.6 - 0.3 - 0.45) * vbe[0] / 20, "W",
      "(14 V - D2 - R4 - Q3 sat - D3) x 30 mA at the lowest bus", note="vs ESP32 average below", limit=0.36,
      op=">=", severity="warning")
    c("esp32_avg_input_power", 0.09 * 3.3 / 0.85, "W", "90 mA x 3.3 V / 85 %",
      note="Wi-Fi connected, RX-dominated; TX bursts come from C3")
    c("q3_start_energy_s", 220e-6 * 24 / (0.65 / 20), "s", "C3 x 24 V / 33 mA: Q3 at 0.78 W for this long",
      limit=0.5)
    c("c3_burst_droop", (0.355 * 3.3 / 0.85 / 12 - 0.0325) * 0.01 / 220e-6, "V",
      "(TX peak at VIN 12 V - 33 mA) x 10 ms / 220 uF", limit=5.0, note="VIN stays above the 7.1 V UVLO off")
    c("tx_sink", (3.3 - 220 * 0.018 / 1.0 * 0.1 - 0.75) / 12 * 1e3, "mA",
      "(3.3 V - Ib x 220 Ohm - Vbe) / 12 Ohm, hFE >= 100", note="Q-2")
    c("tx_re_power", 0.18 ** 2 * 12, "W", "0.18^2 x 12 Ohm during a pulse (2512: 1 W)", limit=0.5)
    c("rx_div_24v", (24 - 0.45) * 12 / 162, "V", "fast divider at 24 V")
    c("rx_div_clamp", 45.4 * 12 / 162, "V", "fast divider at the D1 clamp (45.4 V)", limit=3.6)
    c("rx_threshold", (10 / 160) / (12 / 162), "", "BUS_REF / BUS_DIV idle: a pulse must pull the bus below this",
      limit=0.9)
    c("own_draw_ripple_pct", 0.035 * 10 / 14 * 100, "%", "35 mA x 10 Ohm source R (assumed) / 14 V bus",
      note="our worst draw step seen by the receiver, vs the 16 % threshold", limit=8)
    r1, r2, ip, ih = 3.3e6, 300e3, 0.7e-6, 1.4e-6
    c("uvlo_start", 1.21 * (1 + r1 / r2) - ip * r1, "V", "VEN_RISE (1 + R1/R2) - Ip R1 (DS Eq. 3)", limit=13.5)
    c("uvlo_stop", 1.17 * (1 + r1 / r2) - (ip + ih) * r1, "V", "VEN_FALL (1 + R1/R2) - (Ip + Ih) R1", limit=6.0,
      op=">=")
    g_ = 1 / r1 + 1 / r2 + 1 / 100e3
    c("en_max", (23.6 / r1 + 5.5 / 100e3 + ip + ih) / g_, "V", "VIN 23.6 V and VBUS 5.5 V", limit=5.5)
    c("en_usb_only", (5.0 / 100e3 + 4.6 / r1 + ip) / g_, "V", "VBUS 5 V alone", limit=1.28, op=">=")
    c("vout", 0.8 * (1 + 75 / 24), "V", "0.8 V x (1 + R14/R15)", limit=3.4)
    c("ssr_if", (3.3 - 1.2) / 330 * 1e3, "mA", "(3.3 - VF) / 330", limit=5, op=">=")
    c("ssr_pout_typ", 2.5 ** 2 * 0.06, "W", "2.5 A^2 x 60 mOhm typ", limit=0.4)
    c("ssr_pout_max", 2.5 ** 2 * 0.1, "W", "2.5 A^2 x 100 mOhm max", limit=0.4, severity="warning",
      note="continuous 2.5 A only with a typical part at 25 C (HZ-3)")
    c("adc_in_30v", 30 * 12 / 162, "V", "ADC_IN 30 V -> ADC", limit=3.1)


def waivers(d):
    w = d.waive
    w("protect.threat", r"EXT_PWR declares threat 'esd'", "D6 (SMAJ28A) clamps VIN one series element in, after the "
      "reverse-block diode D5; a negative pulse is blocked by D5 (100 V)")
    w("protect.threat", r"ADC_IN declares threat 'esd'", "R32 (150 k) in series limits any ESD or surge current into "
      "the ESP32's clamp diodes to < 1 mA per 150 V; C30 100 nF absorbs the ESD charge")
    w("protect.entry_fuse", r"EXT_PWR", "the external supply is the customer's protected adapter; the buck draws "
      "< 0.5 A and D5/D6 protect against reversal and surge")
    w("protect.entry_fuse", r"RELAY_[AB]", "isolated relay contact: the switched circuit (door opener supply) "
      "carries its own fuse; GAQY252G3S tolerates 5 A for 100 ms (DS p.2)")
    w("protect.entry_fuse", r"VBUS", "USB hosts and chargers limit VBUS current (500 mA-3 A); the board draws < 0.35 A")
    w("protect.entry_fuse", r"BUS_A", "the intercom bus is current-limited by its own controller; our draw is "
      "limited to 33 mA (Q3/Q4) and 0.18 A (Q2)")


def operating(d):
    k = d.haslam
    f = d.find_part
    u1 = f("U1")
    d.converter("U1", "buck", vin="VIN", vout="+3V3", v_in=(4.4, 21.0, 23.6), v_out=(3.25, 3.33, 3.4),
                i_out=(0.02, 0.1, 0.36), eta=(0.75, 0.88), f_sw_Hz=500e3, fb="PWR/FB", v_ref=0.8, abs_max_V=32,
                tj_max_C=125, theta_jb_C_W=(19.3, 19.3, 25.0),
                hot_loops=[[u1["VIN"], f("C1")["1"], f("C1")["2"], u1["GND"]]],
                near=[(f("L1"), "tight", "SW node short (DS 10.3 layout)")],
                why="TPS62933 buck: ESP32-S3 module 20 mA sleep, ~100 mA connected, 355 mA TX peak; VIN 4.5 V "
                    "(USB) to 23.6 V (24 V bus/ext less a diode)",
                source="TPS62933 DS SLUSEA4D p.5 (32 V abs), p.6 (RθJB 19.3 C/W, fSW 500 kHz), p.32 Table 10-2")
    k.net("VIN", 21.0, range_V=(4.4, 23.6), source="D3", from_="BUS_P", kind="linear", eta=(0.9, 0.97),
          why="bus through the 33 mA limiter and D3 (USB through D4 at 4.6 V)")
    k.part("Q2", I_A=[0.0, 0.0, 0.18], why="TX sink: 0.18 A only during 2-6 ms telegram pulses")
    k.cable("J1", 5.0, why="intercom bus, relay and IO wiring behind the indoor station; the bus continues "
            "through the building (assumed 5 m effective)")
    k.cable("J2", 1.5, why="USB cable while flashing / powering")
    k.term("T-RX", "limit", "pickup.peak", where={"net": "BUS_DIV"}, max="20 mV", rate="2 mW_eq/mV",
           why="the slicer threshold sits 16 % (~0.28 V) below BUS_DIV; 20 mV of switching pickup is 7 % of that "
               "margin and below the 37 mV hysteresis", source="calc rx_threshold, R9; REQ-6")
    k.term("T-REF", "limit", "pickup.peak", where={"net": "BUS_REF"}, max="20 mV", rate="1 mW_eq/mV",
           why="as T-RX for the average node", source="calc rx_threshold; REQ-6")


def board(d):
    # outline and fixed parts: board.json (edge-anchored, so size_search can shrink it); d.board must agree on the
    # outline. No holes (Q-4).
    d.board("main", width_mm=56, height_mm=58, layers=2, thickness_mm=1.6, copper_oz=1.0, quantity=5,
            max_component_height_mm=10,
            notes="2-layer, GND pour both sides except the module's antenna keep-out (footprint zone). Terminal "
                  "strip on the south edge, module antenna on the north edge, USB-C on the west edge.")


def placement(d):
    pl = d.place
    f = d.find_part
    # REQ-6: the buck's switching parts away from the receiver (the antenna side is set by the module's fixed
    # position and its keep-out)
    for p in ("L1", "U1"):
        pl.far(f(p), f("U3"), "close", req="REQ-6", note="buck switch node away from the bus slicer (brief 5.2)")
        pl.far(f(p), f("C11"), "close", req="REQ-6", note="and from the slicer's average node")
    # REQ-7: ESD array at the USB connector
    pl.near(f("U4"), f("J2"), "close", requested=True, note="USB ESD at the connector (brief 5.5, REQ-7)")
    # REQ-2: short 2.5 A contact path between the relay and the terminal
    pl.near(f("U6"), f("J1"), "close", requested=True, note="relay contacts to J1.3/J1.4 short (REQ-2)")
    # surge path: the bus clamp and reverse diode at the terminal
    pl.near(f("D1"), f("J1"), "close", note="surge clamp at the bus entry")
    pl.near(f("U5"), f("J1"), "close", note="IO ESD at the terminal")


def build():
    d = Design("doorman-bus-gw", title="Doorman-style TC:BUS intercom gateway (ESP32-S3)",
               description="TCS/Koch 2-wire bus receiver and transmitter, bus/USB/ext powered 3.3 V buck, "
                           "ESP32-S3-WROOM-1, photo-MOSFET relay, analog input",
               revision="A", author="haslamsynth design agent", brief=BRIEF, ambient_c=(-10, 50))
    nets(d)
    intent(d)
    bus_in(d)
    bus_phy(d)
    power(d)
    mcu(d)
    relay_io(d)
    barriers(d)
    calcs(d)
    waivers(d)
    operating(d)
    board(d)
    placement(d)
    return d
