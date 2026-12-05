# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Part cards for doorman-bus-gw: one PartDef per distinct part.

Datasheets read on 2026-12-05 (haslamsynth ds / datasheet: pdftotext, figures rendered). JLC/LCSC numbers and stock
from the JLCPCB parts API on 2026-12-05 ("base" = JLC basic part, no setup fee; "expand" = extended part).
[S] marks a secondary source (an LCSC listing), not a datasheet read here.
"""
from haslamsynth import PartDef, PinDef, Ratings, VLimit, Isolation
from haslamsynth.lib import IC, C, C_pol, Conn, D, L, LED, NPN, R, TVS_bi

DS = {
    "TPS62933": "https://www.ti.com/lit/ds/symlink/tps62933.pdf",
    "ESP32S3W1": "https://www.espressif.com/sites/default/files/documentation/esp32-s3-wroom-1_wroom-1u_datasheet_en.pdf",
    "GAQY252": "https://www.lcsc.com/datasheet/C7435106.pdf",
    "TLV7031": "https://www.ti.com/lit/ds/symlink/tlv7031.pdf",
    "BCP56": "https://www.onsemi.com/pdf/datasheet/bcp56-d.pdf",
    "BCP53": "https://www.lcsc.com/datasheet/C148109.pdf",
    "MMBT3906": "https://www.lcsc.com/datasheet/C2143.pdf",
    "SS210": "https://www.lcsc.com/datasheet/C14996.pdf",
    "SMAJ": "https://www.littelfuse.com/assetdocs/littelfuse-tvs-diode-smaj-datasheet",
    "USBLC6": "https://www.st.com/resource/en/datasheet/usblc6-2.pdf",
    "HRO": "https://www.lcsc.com/datasheet/C165948.pdf",
    "KF2EDGR": "https://www.lcsc.com/datasheet/C441178.pdf",
    "XL1615": "https://www.lcsc.com/datasheet/C965840.pdf",
    "TS1187": "https://www.lcsc.com/datasheet/C318884.pdf",
    "SWPA": "https://www.sunlordinc.com/",
    "JVJ": "https://www.lcsc.com/datasheet/C46550411.pdf",
}


def _lcsc(code, kind):
    return {"LCSC": code, "JLC": kind}


def res(ohms, pkg="0603", tol="1%", **kw):
    v = f"{ohms / 1e6:g}M" if ohms >= 1e6 else f"{ohms / 1e3:g}k" if ohms >= 1e3 else f"{ohms:g}"
    return R(v, pkg=pkg, tol=tol, **kw)


def cap(value, v, pkg="0603", diel="X7R", **kw):
    return C(value, v, pkg=pkg, dielectric=diel, **kw)


# ---------------------------------------------------------------------------------------------
# ICs and modules

TPS62933 = IC(
    "TPS62933DRLR", manufacturer="Texas Instruments", datasheet=DS["TPS62933"], symbol="Regulator_Switching:TPS62933",
    description="3.8-30 V 3 A sync buck, 12 uA Iq, precision EN (UVLO)", footprint="Package_TO_SOT_SMD:SOT-583-8",
    pins=None,
    ratings=Ratings(limits=[VLimit(("VIN", "SW"), ("GND",), 32, v_rec=30), VLimit(("EN", "FB"), ("GND",), 6)]),
    source={"pins": "KiCad Regulator_Switching:TPS62933 = DS SLUSEA4D Table 7-1 (RT 1, EN 2, VIN 3, GND 4, SW 5, "
                    "BST 6, SS 7, FB 8) (copied from solar-small, re-read p.3)",
            "ratings": "DS SLUSEA4D 6.1 p.5: VIN, SW 32 V, EN/FB 6 V; 6.5 p.6: VEN_RISE 1.21 V typ, VEN_FALL 1.17 V, "
                       "Ip 0.7 uA, Ih 1.4 uA; fSW 500 kHz with RT floating; Table 10-2 p.32: 3.3 V at 500 kHz -> "
                       "4.7 uH, 40 uF effective COUT (15 uF min)"},
    fields=_lcsc("C3200405", "expand, stock 22999 on 2026-12-05"),
    haslam=dict(v_sw_max_V=32.0, why="TPS62933 DS SLUSEA4D 6.1: SW abs max 32 V DC"))

# The brief's AP63203WU (C780769) and AP63203QWU (C5248536): 0 in stock at JLC on 2026-12-05 -> TPS62933 (same
# 3.8-30 V class, carded in solar-small, precision EN that the bus-side UVLO needs).

_S3_NC_OK = "unused GPIO (ESP32-S3-WROOM-1 DS v1.8 Table 3-1 p.11)"
ESP32S3 = IC(
    "ESP32-S3-WROOM-1-N8R2", manufacturer="Espressif", datasheet=DS["ESP32S3W1"], category="module",
    symbol="RF_Module:ESP32-S3-WROOM-1", footprint="custom:ESP32-S3-WROOM-1_EdgeAntenna", pins=None,
    description="ESP32-S3 module, 8 MB flash, 2 MB quad PSRAM, PCB antenna, -40..85 C",
    ratings=Ratings(limits=[VLimit(("3V3",), ("GND",), 3.6, v_rec=3.6)]),
    source={"pins": "KiCad RF_Module:ESP32-S3-WROOM-1 = DS v1.8 Fig. 3-1 / Table 3-1 p.10-11",
            "footprint": "KiCad RF_Module:ESP32-S3-WROOM-1 copied: courtyard cut to the module body (KiCad's includes "
                         "the 48 x 21 mm antenna clearance, 15 mm past the module on three sides); keep-out kept as the "
                         "board-wide strip beside the on-board antenna (module top to 6 mm below it); pad-41 vias "
                         "0.2 -> 0.3 mm drill (JLC standard 2-layer)",
            "ratings": "DS v1.8 Table 6-1 p.27: VDD33 3.6 V abs max; Table 6-2: 3.0-3.6 V, supply >= 0.5 A; "
                       "N8R2 is an 85 C variant (Table 1-1 p.3; R8 octal variants are 65 C only); Table 6-4 p.28: "
                       "Wi-Fi TX peak 355 mA (802.11b 20.5 dBm), RX 95 mA; EN RC 10 k / 1 uF (p.41); strapping "
                       "GPIO0, 3, 45, 46 (Table 4-1 p.13)"},
    fields=_lcsc("C2913204", "expand, stock 5663 on 2026-12-05"),
    haslam=dict(I_A=[0.02, 0.1, 0.355], I_sustained_A=0.1,
                core_I_A=[0.05, 0.25, 0.3], core_t_s=[1e-6, 2e-6, 1e-5], core_f_Hz=[10, 1000, 10000],
                why="ESP32-S3-WROOM-1 DS v1.8 Table 6-4: TX peak 355 mA, RX 95 mA; ~20 mA modem sleep [S]. Core "
                    "source: the module decouples its 240 MHz core inside the can (DS Fig. 8-1 schematic), so the "
                    "board sees the radio's PA burst: a 0.25 A step (RX 95 -> TX 355 mA) with a us-scale ramp, "
                    "repeating at packet rate (10 Hz beacons .. 10 kHz traffic) [I]"))

GAQY252 = IC(
    "GAQY252G3S", manufacturer="SUPSiC (GJSEMI)", datasheet=DS["GAQY252"], category="relay",
    description="Photo-MOSFET relay 1 Form A, 60 V 2.5 A, 60 mOhm, 3750 Vrms", footprint="Package_SO:SOP-4_3.8x4.1mm_P2.54mm",
    pins=[PinDef("1", "LED_A", "passive", "left"), PinDef("2", "LED_K", "passive", "left"),
          PinDef("3", "OUT_B", "passive", "right"), PinDef("4", "OUT_A", "passive", "right")],
    ratings=Ratings(limits=[VLimit(("OUT_A",), ("OUT_B",), 60, v_min=-60, v_rec=48),
                            VLimit(("LED_K",), ("LED_A",), 5, note="LED reverse")],
                    pin_i_max={"OUT_A": 2.5, "OUT_B": 2.5, "LED_A": 0.05},
                    isolation=[Isolation(("LED_A", "LED_K"), ("OUT_A", "OUT_B"), v_iso_rms=3750, grade="functional",
                                         v_work_dc=60, standard="GAQY252G3S DS p.2 VI/O 3750 Vrms 1 min")]),
    source={"pins": "DS Rev 1.2 p.3 application figure (1 LED anode, 2 cathode, 3/4 load) and p.5 outline (4.3 x 4.4 "
                    "body, 2.54 mm pitch; recommended pads 0.8 x 1.2 on 6.0 mm rows; KiCad SOP-4 3.8x4.1 P2.54 has "
                    "0.55 x 1.45 pads on 5.5 mm rows: overlaps the recommended pad, narrower)",
            "ratings": "DS p.2: VL 60 V, IL 2.5 A (derates to ~1.3 A at 80 C, p.4 curve), Ron 0.06/0.1 Ohm, Pout 400 mW, "
                       "IF 50 mA abs, IF(ON) 4 mA typ / 30 max, recommended IF 5-30 mA (7 typ), VF 1.2/1.4 V at 10 mA; "
                       "p.3 recommended VL 48 V DC"},
    fields=_lcsc("C7435106", "expand, stock 34928 on 2026-12-05"),
    haslam=dict(core=False, I_A=[0.0, 0.007, 0.009], why="LED input only: 7 mA when on (330 Ohm from 3.3 V)"))

TLV7031 = IC(
    "TLV7031DBVR", manufacturer="Texas Instruments", datasheet=DS["TLV7031"],
    description="nanopower comparator, 315 nA, push-pull, fail-safe inputs", footprint="Package_TO_SOT_SMD:SOT-23-5",
    pins=[PinDef("1", "OUT", "output", "right"), PinDef("2", "V-", "power_in", "bottom"),
          PinDef("3", "IN+", "input", "left"), PinDef("4", "IN-", "input", "left"),
          PinDef("5", "V+", "power_in", "top")],
    ratings=Ratings(limits=[VLimit(("V+", "IN+", "IN-"), ("V-",), 7, v_rec=6.5)]),
    source={"pins": "TLV7031 DS Table 4-1, SOT-23 column: OUT 1, V- 2, IN+ 3, IN- 4, V+ 5 (card from obd-solar)",
            "ratings": "DS 5.1: VS 7 V; inputs V- -0.3..7 V independent of V+; 3 us propagation [S: LCSC listing]"},
    fields=_lcsc("C2869832", "expand, stock 83325 on 2026-12-05"),
    haslam=dict(core=False, I_A=[2e-7, 3.15e-7, 1e-6], why="TLV7031 315 nA supply current"))

USBLC6 = PartDef(
    mpn="USBLC6-2SC6", manufacturer="STMicroelectronics", symbol="Power_Protection:USBLC6-2SC6",
    footprint="Package_TO_SOT_SMD:SOT-23-6", category="tvs", datasheet=DS["USBLC6"],
    description="2-line ESD protection, 0.85 pF, 6 V", value="USBLC6-2SC6",
    ratings=Ratings(limits=[VLimit(("VBUS", "I/O1", "I/O2"), ("GND",), 6)]),
    source={"pins": "KiCad Power_Protection:USBLC6-2SC6 (1/6 I/O1, 3/4 I/O2, 2 GND, 5 VBUS) [S]",
            "ratings": "LCSC listing C2827654 [S]: VRWM 5 V, VBR 6 V, 0.35 pF"},
    fields=_lcsc("C2827654", "expand, stock 191073 on 2026-12-05"),
    haslam=dict(core=False, I_A=[0.0, 1e-7, 1e-6], why="ESD array, leakage only"))

# ---------------------------------------------------------------------------------------------
# Discretes

BCP56 = NPN("BCP56-16T1G", "Package_TO_SOT_SMD:SOT-223-3_TabPin2", vce=80, i_c=1.0, p_max=1.5,
            pinmap={"B": "1", "C": "2", "E": "3"}, manufacturer="onsemi", datasheet=DS["BCP56"],
            fields=_lcsc("C16602", "expand, stock 29110 on 2026-12-05"),
            source={"pinmap": "SOT-223: 1 B, 2 C (and tab), 3 E [S: onsemi BCP56 drawing]",
                    "ratings": "LCSC listing [S]: 80 V, 1 A, 1.5 W, hFE >= 100 (-16)"})
BCP53 = NPN("BCP53-16", "Package_TO_SOT_SMD:SOT-223-3_TabPin2", vce=80, i_c=1.0, p_max=1.5,
            pinmap={"B": "1", "C": "2", "E": "3"}, symbol="Device:Q_PNP", description="PNP 80V 1A",
            manufacturer="Nexperia", datasheet=DS["BCP53"], fields=_lcsc("C148109", "expand, stock 27780 on 2026-12-05"),
            source={"pinmap": "SOT-223: 1 B, 2 C (and tab), 3 E [S]",
                    "ratings": "LCSC listing [S]: PNP 80 V, 1 A, 1.5 W, hFE >= 100 (-16)"})
MMBT3906 = NPN("MMBT3906", "Package_TO_SOT_SMD:SOT-23", vce=40, i_c=0.2, p_max=0.2,
               pinmap={"B": "1", "E": "2", "C": "3"}, symbol="Device:Q_PNP", description="PNP 40V 0.2A",
               manufacturer="Jiangsu Changjing", datasheet=DS["MMBT3906"],
               fields=_lcsc("C2143", "expand, stock 285211 on 2026-12-05"),
               source={"pinmap": "SOT-23: 1 B, 2 E, 3 C [S]", "ratings": "LCSC listing [S]: PNP 40 V, 200 mA, 200 mW"})

SS210 = D("SS210", "Diode_SMD:D_SMA", v_rrm=100, i_f=2, kind="D_Schottky", manufacturer="MDD",
          fields=_lcsc("C14996", "base"), datasheet=DS["SS210"],
          source={"ratings": "LCSC listing [S]: 100 V 2 A, 0.85 V @ 2 A, 500 uA @ 100 V. 100 V, not the 40 V SS34: a "
                             "reversed 28 V external supply with the bus at 28 V puts 56 V across D5"})
SMAJ28CA = TVS_bi("SMAJ28CA", "Diode_SMD:D_SMA", v_rwm=28, manufacturer="Littelfuse", datasheet=DS["SMAJ"],
                  fields=_lcsc("C908827", "expand, stock 170179 on 2026-12-05"),
                  source={"ratings": "LCSC listing [S]: bidirectional, VRWM 28 V, VBR 31.1 V min, VC 45.4 V @ 8.8 A"})
SMAJ28A = D("SMAJ28A", "Diode_SMD:D_SMA", v_rrm=28, i_f=8.8, kind="D_TVS", manufacturer="Littelfuse",
            datasheet=DS["SMAJ"], fields=_lcsc("C908775", "expand, stock 93046 on 2026-12-05"),
            source={"ratings": "LCSC listing [S]: VRWM 28 V, VBR 31.1 V min, VC 45.4 V @ 8.8 A"})

L_3V3 = L("4.7uH", "Inductor_SMD:L_Sunlord_SWPA4030S", i_max=2.0, i_sat=3.2, mpn="SWPA4030S4R7MT",
          manufacturer="Sunlord", datasheet=DS["SWPA"], fields=_lcsc("C57269", "expand"),
          source={"ratings": "LCSC listing [S]: 4.7 uH, 2 A rated, 3.2 A sat, 78 mOhm (card from solar-small); "
                             "TPS62933 DS Table 10-2: 4.7 uH for 3.3 V at 500 kHz"})
C_BULK = C_pol("220uF", 35, "Capacitor_SMD:CP_Elec_6.3x7.7", mpn="JVJ35V220M6x8", manufacturer="JVJ",
               datasheet=DS["JVJ"], fields=_lcsc("C46550411", "expand, stock 129190 on 2026-12-05"),
               source={"ratings": "LCSC listing [S]: 220 uF 35 V, 6.3 x 7.7 mm, 190 mA ripple at 120 Hz, 105 C 2000 h"})

LED_RED = LED("red", pkg="0603", mpn="KT-0603R", manufacturer="Hubei KENTO", fields=_lcsc("C2286", "base"),
              datasheet="https://www.lcsc.com/datasheet/C2286.pdf",
              source={"ratings": "LCSC listing [S]: 1.8-2.4 V at 20 mA"})
LED_RGB = PartDef(
    mpn="XL-1615RGBC-RF", manufacturer="XINGLIGHT", category="led", value="RGB", datasheet=DS["XL1615"],
    description="RGB LED 1.6 x 1.5 mm, common anode",
    pins=[PinDef("1", "R", "passive", "left"), PinDef("2", "A", "passive", "top"),
          PinDef("3", "G", "passive", "left"), PinDef("4", "B", "passive", "left")],
    footprint="custom:LED_RGB_XL-1615",
    ratings=Ratings(pin_i_max={"R": 0.02, "G": 0.02, "B": 0.02}),
    source={"pins": "DS p.8 outline: 2 common anode (+), 1 R, 3 G, 4 B",
            "footprint": "EasyEDA/LCSC C965840 via haslamsynth fp-fetch; pads 0.8 x 0.65 vs the DS p.8 recommended "
                         "0.45 x 0.65; pin 3/4 corners differ from DS p.8 top view (G and B may be swapped: firmware)",
            "ratings": "DS p.3: IF 20 mA each; VF R 1.8-2.4 V, G/B 2.6-3.4 V [S: listing]"},
    fields=_lcsc("C965840", "expand, stock 458107 on 2026-12-05"))

BTN = PartDef(mpn="TS-1187A-B-A-B", manufacturer="XKB", symbol="Switch:SW_Push", category="switch", value="TS-1187A",
              footprint="Button_Switch_SMD:SW_Push_1P1T_XKB_TS-1187A", datasheet=DS["TS1187"],
              description="tactile switch 5.1 x 5.1 mm, 12 V 50 mA", ratings=Ratings(v_max=12, i_max=0.05),
              source={"ratings": "LCSC listing [S]: 12 V 50 mA"}, fields=_lcsc("C318884", "base"))

USB_C = Conn(16, "Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12", i_max=3, v_max=20, mpn="TYPE-C-31-M-12",
             manufacturer="Korean Hroparts", symbol="Connector:USB_C_Receptacle_USB2.0_16P", datasheet=DS["HRO"],
             fields=_lcsc("C165948", "expand, stock 360785 on 2026-12-05"),
             source={"pins": "KiCad Connector:USB_C_Receptacle_USB2.0_16P on the matching KiCad HRO footprint",
                     "ratings": "LCSC listing [S]: 20 V 5 A"})

TERM9 = Conn(9, "Connector_Phoenix_MC:PhoenixContact_MC_1,5_9-G-3.5_1x09_P3.50mm_Horizontal", i_max=8, v_max=300,
             ratings=Ratings(v_max=300, i_max=8, isolation=[Isolation(("3", "4"), ("1", "2", "5", "6", "7", "8", "9"),
                             v_iso_rms=300, grade="functional", v_work_dc=300, creepage_mm=1.9,
                             standard="KF2EDGR 300 V rating [S]; 3.5 mm pitch, 1.6 mm pads: 1.9 mm creepage")]),
             mpn="KF2EDGR-3.5-9P", manufacturer="Cixi Kefa", datasheet=DS["KF2EDGR"],
             fields=_lcsc("C441178", "expand, stock 1484 on 2026-12-05"),
             source={"pins": "KF2EDGR 3.5 mm right-angle pluggable header: same 3.5 mm pitch as Phoenix MC 1,5/9-G-3.5 "
                             "[S]; mating plug KF2EDGK-3.5-9P (C440854) ships loose",
                     "ratings": "LCSC listing [S]: 10 A, 300 V"})
