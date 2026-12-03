# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Part cards for solar-ups: one PartDef per distinct part.

Datasheets (TI English editions from ti.com/lit/ds/symlink, read 2026-12-03 as pdftotext text; page numbers are the
printed page numbers). JLC/LCSC stock from the JLCPCB parts API on 2026-12-03 (`haslamsynth parts search`).
Cards copied from solar-small (FireBeetle, TPS62933, 2N7002, SMAJ, KF128, JST PH) keep their sources; their stock was
re-checked on 2026-12-03 where noted. [S] marks a secondary source (LCSC listing).
"""
from haslamsynth import PartDef, PinDef, Ratings, VLimit
from haslamsynth.lib import IC, C, C_pol, Conn, D, Fuse, L, MountingHole, NMOS, R, PINMAP_SOT23_FET

DS = {
    "BQ24650": "https://www.ti.com/lit/ds/symlink/bq24650.pdf",
    "LM5175": "https://www.ti.com/lit/ds/symlink/lm5175.pdf",
    "LM74700": "https://www.ti.com/lit/ds/symlink/lm74700-q1.pdf",
    "INA226": "https://www.ti.com/lit/ds/symlink/ina226.pdf",
    "CSD18543": "https://www.ti.com/lit/ds/symlink/csd18543q3a.pdf",
    "TPS62933": "https://www.ti.com/lit/ds/symlink/tps62933.pdf",
    "FB2C6": "https://wiki.dfrobot.com/SKU_DFR1075_FireBeetle_2_Board_ESP32_C6",
    "TMPC1265": "https://www.lcsc.com/datasheet/C305223.pdf",
    "PJ102AH": "https://www.cuidevices.com/product/resource/pj-102ah.pdf",
    "B5819W": "https://www.lcsc.com/datasheet/lcsc_datasheet_2304140030_Jiangsu-Changjing-Electronics-Technology-Co---Ltd--B5819W-SL_C8598.pdf",
    "NANO2": "https://www.littelfuse.com/assetdocs/littelfuse-fuse-451-453-datasheet",
    "2N7002": "https://www.onsemi.com/pdf/datasheet/2n7002-d.pdf",
    "SMAJ": "https://www.littelfuse.com/assetdocs/littelfuse-tvs-diode-smaj-datasheet",
    "SWPA": "https://www.sunlordinc.com/",
}


def _lcsc(code, kind):
    return {"LCSC": code, "JLC": kind}


# ---------------------------------------------------------------------------------------------
# Generic passives (resistors 1 % thick film unless noted; capacitors X5R/X7R)

def res(ohms, pkg="0603", tol="1%", **kw):
    v = f"{ohms / 1e6:g}M" if ohms >= 1e6 else f"{ohms / 1e3:g}k" if ohms >= 1e3 else f"{ohms:g}"
    return R(v, pkg=pkg, tol=tol, **kw)


def cap(value, v, pkg="0603", diel="X7R", **kw):
    return C(value, v, pkg=pkg, dielectric=diel, **kw)


# ---------------------------------------------------------------------------------------------
# ICs (KiCad library symbols; pin numbers checked against each datasheet's pin table)

BQ24650 = PartDef(
    mpn="BQ24650RVAR", manufacturer="Texas Instruments", datasheet=DS["BQ24650"], category="ic",
    symbol="Battery_Management:BQ24650",
    footprint="Package_DFN_QFN:Texas_RVA_VQFN-16-1EP_3.5x3.5mm_P0.5mm_EP2.14x2.14mm_ThermalVias",
    description="Synchronous buck solar charge controller, input-voltage (MPP) regulation, 600 kHz, 5-28 V",
    ratings=Ratings(limits=[VLimit(("VCC", "STAT1", "STAT2", "SRP", "SRN"), ("GND",), 33, v_rec=28),
                            VLimit(("PH",), ("GND",), 36, v_min=-2, v_rec=30),
                            VLimit(("VFB",), ("GND",), 16, v_rec=14),
                            VLimit(("REGN", "LODRV", "TS", "MPPSET", "TERM_EN"), ("GND",), 7, v_rec=6.5),
                            VLimit(("BTST", "HIDRV"), ("GND",), 39, v_rec=34),
                            VLimit(("VREF",), ("GND",), 3.6, derate=False),
                            VLimit(("SRP",), ("SRN",), 0.5, v_min=-0.5, v_rec=0.2)]),
    source={"pins": "BQ24650 DS SLUSA75B (Jan 2020) p.4-5 Pin Functions (RVA, thermal pad = GND) = KiCad "
                    "Battery_Management:BQ24650 (pin 17 GND)",
            "ratings": "DS p.5 7.1 Abs Max: VCC, STAT, SRP, SRN 33 V; PH -2..36 V; VFB 16 V; REGN, LODRV, TS, MPPSET, "
                       "TERM_EN 7 V; BTST/HIDRV 39 V; VREF 3.6 V; SRP-SRN +/-0.5 V. 7.3 Recommended: VCC 28 V, PH 30 V. "
                       "p.6: VREG 2.1 V +/-0.5 %, IVFB 100 nA, VIREG_CHG 40 mV; p.7 MPPSET 1.2 V, IMPPSET 1 uA, "
                       "disable < 75 mV; ACOV 32 V; p.8 TS LTF 73.5 %, HTF 47.5 % of VREF; p.23 fsw 600 kHz"},
    fields=_lcsc("C53712", "expand, stock 5918 on 2026-12-03"),
    haslam=dict(f_sw_Hz=600e3, v_sw_max_V=36.0, I_A=(0.0007, 0.025, 0.03),
                why="BQ24650 DS SLUSA75B p.23: 600 kHz fixed; PH abs max 36 V (p.5); IAC 25 mA charging with "
                    "Qg_total 10 nC, 0.7 mA idle (p.6)"))

LM5175 = PartDef(
    mpn="LM5175PWPR", manufacturer="Texas Instruments", datasheet=DS["LM5175"], category="ic",
    symbol="Regulator_Switching:LM5175PWP",
    footprint="custom:HTSSOP-28-1EP_4.4x9.7mm_P0.65mm_EP3.4x9.5mm_ThermalVias_A0.18",
    description="42 V synchronous 4-switch buck-boost controller, DCM/skip at light load",
    ratings=Ratings(limits=[VLimit(("VIN", "EN/UVLO", "VISNS", "VOSNS", "ISNS(+)", "ISNS(-)"), ("AGND",), 60,
                                   v_rec=42),
                            VLimit(("BIAS",), ("AGND",), 40, v_rec=36),
                            VLimit(("SW1", "SW2"), ("PGND",), 60, v_min=-1),
                            VLimit(("FB", "SS", "DITH", "RT/SYNC", "SLOPE", "COMP"), ("AGND",), 3.6, derate=False),
                            VLimit(("VCC", "MODE", "PGOOD", "LDRV1", "LDRV2"), ("PGND",), 8.5, derate=False),
                            VLimit(("BOOT1", "HDRV1"), ("SW1",), 8.5, derate=False),
                            VLimit(("BOOT2", "HDRV2"), ("SW2",), 8.5, derate=False),
                            VLimit(("BOOT1", "BOOT2"), ("PGND",), 68),
                            VLimit(("CS", "CSG"), ("PGND",), 0.3, v_min=-0.3, derate=False)]),
    source={"footprint": "footprints/make_footprints.py: KiCad HTSSOP-28 EP3.4x9.5 ThermalVias with 0.66 mm via pads "
                         "(JLC 0.18 mm annular ring)",
            "pins": "LM5175 DS SNVSA37A (May 2016) p.4 Pin Functions, HTSSOP column = KiCad "
                    "Regulator_Switching:LM5175PWP (pin 29 PowerPAD to AGND)",
            "ratings": "DS p.5 7.1 Abs Max: VIN, EN/UVLO, VISNS, VOSNS, ISNS 60 V; BIAS 40 V; SW -1..60 V; FB, SS, DITH, "
                       "RT, SLOPE, COMP 3.6 V; VCC, MODE, PGOOD, LDRV 8.5 V; BOOT-SW 8.5 V; CS, CSG 0.3 V. 7.3: VIN "
                       "3.5-42 V. p.6: IQ 1.4 uA shutdown, 1.65 mA operating; VREF 0.8 V; EN 1.23 V, 3.5 uA hysteresis; "
                       "p.7 MODE 1.00 V (49.9 k) = DCM + hiccup"},
    fields=_lcsc("C113356", "expand, stock 7598 on 2026-12-03"),
    haslam=dict(I_A=(1.4e-6, 0.012, 0.02),
                why="LM5175 DS p.6: 1.4 uA shutdown; 1.65 mA non-switching plus gate charge 4 x 11 nC x 300 kHz x "
                    "7.35 V VCC: ~12 mA from VIN switching (CSD18543Q3A Qg 11.1 nC at 10 V, DS p.2)"))

LM74700 = PartDef(
    mpn="LM74700QDBVRQ1", manufacturer="Texas Instruments", datasheet=DS["LM74700"], category="ic",
    symbol="Power_Management:LM74700", footprint="Package_TO_SOT_SMD:SOT-23-6",
    description="Ideal diode controller for an external N-MOSFET, 3.2-65 V, 80 uA, EN",
    ratings=Ratings(limits=[VLimit(("ANODE",), ("GND",), 65, v_min=-65),
                            VLimit(("EN",), ("GND",), 65),
                            VLimit(("GATE", "VCAP"), ("ANODE",), 15, derate=False),
                            VLimit(("CATHODE",), ("ANODE",), 75, v_min=-5)]),
    source={"pins": "LM74700-Q1 DS SNOSD17G (Dec 2020) p.3 Table 5-1 DBV (SOT-23-6): 1 VCAP, 2 GND, 3 EN, 4 CATHODE, "
                    "5 GATE, 6 ANODE = KiCad Power_Management:LM74700",
            "ratings": "DS 6.1 Abs Max: ANODE -65..65 V; EN 65 V; GATE, VCAP to ANODE 15 V; CATHODE to ANODE -5..75 V. "
                       "6.5: I(SHDN) 0.9 uA typ (EN = 0), I(Q) 80 uA typ / 130 max; EN high 2.6 V max, low 0.5 V min; "
                       "VCAP >= 0.1 uF (6.3)"},
    fields=_lcsc("C2941042", "expand, stock 4124 on 2026-12-03"),
    i_off=(0.9e-6, 1.5e-6),
    haslam=dict(I_A=(0.9e-6, 80e-6, 130e-6), why="LM74700-Q1 DS 6.5: 80 uA operating, 0.9 uA shutdown"))

INA226 = PartDef(
    mpn="INA226AIDGSR", manufacturer="Texas Instruments", datasheet=DS["INA226"], category="ic",
    symbol="Sensor_Energy:INA226", footprint="Package_SO:TSSOP-10_3x3mm_P0.5mm",
    description="36 V 16-bit current, voltage and power monitor, I2C",
    ratings=Ratings(limits=[VLimit(("VS",), ("GND",), 6, v_rec=5.5),
                            VLimit(("Vin+", "Vin-", "Vbus"), ("GND",), 40, v_rec=36),
                            VLimit(("SDA", "SCL", "~{Alert}", "A0", "A1"), ("GND",), 6, v_rec=5.5),
                            VLimit(("Vin+",), ("Vin-",), 40, v_min=-40)]),
    source={"pins": "INA226 DS SBOS547C p.3 Table 4-1 (DGS VSSOP-10: A1 1, A0 2, Alert 3, SDA 4, SCL 5, VS 6, GND 7, "
                    "VBUS 8, IN- 9, IN+ 10) = KiCad Sensor_Energy:INA226",
            "ratings": "DS 5.1 Abs Max: VS 6 V; IN+/IN- differential +/-40 V, common mode to 40 V; recommended 0-36 V; "
                       "shunt full scale 81.92 mV, 2.5 uV/LSB; VBUS 1.25 mV/LSB; IQ 330 uA"},
    fields=_lcsc("C49851", "expand, stock 44607 on 2026-12-03"),
    haslam=dict(I_A=(2e-6, 330e-6, 420e-6), why="INA226 DS: 330 uA typ active, 2 uA power-down"))

TPS62933 = PartDef(
    mpn="TPS62933DRLR", manufacturer="Texas Instruments", datasheet=DS["TPS62933"], category="ic",
    symbol="Regulator_Switching:TPS62933", footprint="Package_TO_SOT_SMD:SOT-583-8",
    description="3.8-30 V 3 A sync buck, 12 uA Iq, PFM",
    ratings=Ratings(limits=[VLimit(("VIN", "SW"), ("GND",), 32, v_rec=30), VLimit(("EN", "FB"), ("GND",), 6)]),
    source={"pins": "KiCad Regulator_Switching:TPS62933 = DS SLUSEA4D Table 7-1 (RT 1, EN 2, VIN 3, GND 4, SW 5, "
                    "BST 6, SS 7, FB 8) (card from solar-small)",
            "ratings": "DS 6.1 Abs Max: VIN, SW (DC) 32 V, EN and FB 6 V; 3.8-30 V input; Iq 12 uA; FB 0.8 V"},
    fields=_lcsc("C3200405", "expand, stock 23195 on 2026-12-03"),
    i_off=(12e-6, 20e-6),
    haslam=dict(v_sw_max_V=32.0, why="TPS62933 DS SLUSEA4D 6.1: SW abs max 32 V DC"))

# FireBeetle 2 ESP32-C6 on two female headers (card and footprint from solar-small)
_FB_TOP = ["IO17", "IO16", "IO8", "IO14", "NC1", "IO1", "IO18", "IO9", "IO19", "IO20", "IO21", "IO22", "IO23", "NC2",
           "GND1", "NC3", "3V3_1", "RST"]
_FB_BOT = ["NC4", "IO7", "IO6", "IO15", "NC5", "IO2", "IO3", "IO4", "IO5", "IO19B", "IO20B", "GND2", "3V3_2", "VIN"]


def _fb_type(n):
    if n.startswith("GND") or n.startswith("3V3"):
        return "power_in"
    if n.startswith("NC"):
        return "no_connect"
    return "passive" if n == "VIN" else "bidirectional"


FIREBEETLE = IC(
    "DFR1075", manufacturer="DFRobot", datasheet=DS["FB2C6"], category="module",
    description="FireBeetle 2 ESP32-C6 (DFR1075) on 1x18 + 1x14 female headers",
    footprint="custom:FireBeetle2_ESP32-C6_Socket",
    pins=[PinDef(str(i + 1), n, _fb_type(n), "right") for i, n in enumerate(_FB_TOP)]
        + [PinDef(str(19 + i), n, _fb_type(n), "left") for i, n in enumerate(_FB_BOT)],
    ratings=Ratings(limits=[VLimit(("3V3_1", "3V3_2"), ("GND1", "GND2"), 3.6, v_rec=3.6)]),
    source={"pins": "DFRobot DFR1075 V1.1 schematic (headers P1, P2) and dimension drawing v1 silkscreen "
                    "(card from solar-small)",
            "ratings": "ESP32-C6 3.3 V I/O; module VIN feeds the on-board TPS62A02 (5.5 V max) and CN3165: not used",
            "footprint": "solar-small footprints/make_footprints.py (DFRobot DFR1075 dimension drawing v1: 60 x 25.4 "
                         "mm, two 2.54 mm rows 22.86 mm apart)"},
    notes="The module plugs in; JLC places the two headers (J1x, see BOM). Not soldered by JLC.",
    fields={"Assembly": "plug-in module, not in the JLC BOM"},
    haslam=dict(I_A=(0.002, 0.03, 0.35), core_I_A=(0.1, 0.25, 0.35), core_t_s=(1e-6, 2e-6, 5e-6), core_f_Hz=(1.0, 10.0, 100.0),
                why="core step = the Wi-Fi TX burst seen at the module pins (its own decoupling and the TPS62A02 output caps slow the edge to us), repeated per DTIM beacon; ESP32-C6: light sleep with Wi-Fi DTIM ~2-30 mA average, TX peaks "
                                              "~350 mA [S, Espressif ESP32-C6 datasheet typical]"))

# ---------------------------------------------------------------------------------------------
# Power discretes

# One switch type for all eight power positions (charger, buck-boost, both ideal diodes): one BOM line.
CSD18543 = PartDef(
    mpn="CSD18543Q3A", manufacturer="Texas Instruments", datasheet=DS["CSD18543"], category="mosfet",
    symbol="Transistor_FET:CSD18543Q3A", footprint="custom:VSON-8_3.3x3.3mm_P0.65mm_NexFET_G0.15",
    description="60 V N-MOSFET, 8.1 mOhm at 10 V, 12 mOhm at 4.5 V, Qg 11.1 nC",
    ratings=Ratings(limits=[VLimit(("D",), ("S",), 60), VLimit(("G",), ("S",), 20, v_min=-20)],
                    pin_i_max={"D": 12, "S": 12}, p_max=2.8),
    source={"footprint": "footprints/make_footprints.py: KiCad VSON-8 NexFET (TI land pattern) with the gate pad "
                         "10 um shorter: 0.15 mm S-G gap for JLC",
            "pins": "KiCad Transistor_FET:CSD18543Q3A (S 1-3, G 4, D 5 = pads 5-8 and the tab) = DS SLPS473 p.1 "
                    "package drawing",
            "ratings": "CSD18543Q3A DS p.1-2: VDS 60 V, VGS +/-20 V, 12 A continuous at RθJA 45 C/W (1 in2 2 oz), "
                       "PD 2.8 W at RθJA 45 C/W (TA 25 C); RDS(on) 8.1/9.9 mOhm at 10 V, 12.0/15.6 at 4.5 V; VGS(th) 1.5-2.7 V; Qg 5.6 nC (4.5 V), "
                       "11.1 nC (10 V); Qgd 1.7 nC; Coss 168 pF"},
    fields=_lcsc("C840100", "expand, stock 1671 on 2026-12-03"))

N2N7002 = NMOS("2N7002", "Package_TO_SOT_SMD:SOT-23", vds=60, vgs=20, i_d=0.115, pinmap=PINMAP_SOT23_FET,
               manufacturer="Jiangsu Changjing", datasheet=DS["2N7002"],
               source={"pinmap": "2N7002 SOT-23: 1 G, 2 S, 3 D", "ratings": "60 V, +/-20 V, 115 mA"},
               fields=_lcsc("C8545", "base"))

L_10U = L("10uH", "Inductor_SMD:L_TaiTech_TMPC1265_13.5x12.5mm", i_max=10.0, i_sat=15.5, mpn="TMPC1265HP-100MG-D",
          manufacturer="TAI-TECH", datasheet=DS["TMPC1265"], fields=_lcsc("C305223", "expand, stock 4149 on 2026-12-03"),
          source={"ratings": "LCSC listing [S]: 10 uH +/-20 %, 10 A rated (heat), 15.5 A saturation, 13.2 mOhm DCR, "
                             "13.5 x 12.5 mm; KiCad footprint L_TaiTech_TMPC1265 is this series"})

L_3V3 = L("4.7uH", "Inductor_SMD:L_Sunlord_SWPA4030S", i_max=2.0, i_sat=3.2, mpn="SWPA4030S4R7MT",
          manufacturer="Sunlord", datasheet=DS["SWPA"], fields=_lcsc("C57269", "expand"),
          source={"ratings": "LCSC listing [S]: 4.7 uH, 2 A rated, 3.2 A sat, 78 mOhm (card from solar-small)"})

# 10 mOhm 2512 everywhere: charge-current sense (BQ24650 40 mV -> 4.0 A), LM5175 current sense, battery shunt
R_10M = R("10m", pkg="2512", tol="1%", p_max=3.0, mpn="HoYLR2512-3W-10mR-1%", manufacturer="Milliohm",
          datasheet="https://www.lcsc.com/datasheet/C5375464.pdf", fields=_lcsc("C5375464", "expand, stock 222724"),
          source={"ratings": "LCSC listing [S]: 10 mOhm 1 % 3 W 2512 alloy, 50 ppm/K"})

C_BULK = C_pol("470uF", 35, "Capacitor_SMD:CP_Elec_10x10", mpn="RVT1V471M1010", manufacturer="Lelon",
               datasheet="https://www.lcsc.com/datasheet/C976030.pdf", fields=_lcsc("C976030", "expand"),
               source={"ratings": "LCSC listing [S]: 470 uF 35 V, 10 x 10.2 mm (card from solar-small)"})

# 40 V Schottky (basic part): REGN -> BTST bootstrap of the BQ24650 (BTST rides on PH up to the 25 V panel + 6 V) and
# the battery/wall OR for the 3.3 V supply (a reversed wall wart puts 16 V + VAUX across it); 30 V parts are too tight
B5819W = D("B5819W SL", "Diode_SMD:D_SOD-123", v_rrm=40, i_f=1.0, kind="D_Schottky",
           manufacturer="Jiangsu Changjing", datasheet=DS["B5819W"], fields=_lcsc("C8598", "base, stock 1985044"),
           source={"ratings": "B5819W DS [S]: VRRM 40 V, IF 1 A, VF 0.45 V at 0.1 A, 0.6 V at 1 A, IR <= 1 mA at 40 V"})

SMAJ26A = D("SMAJ26A", "Diode_SMD:D_SMA", v_rrm=26, i_f=9.5, kind="D_TVS", manufacturer="Littelfuse",
            datasheet=DS["SMAJ"], fields=_lcsc("C148225", "expand"),
            source={"ratings": "SMAJ26A: VRWM 26 V, VBR 28.9 V min, VC 42.1 V @ 9.5 A, 1 uA at VRWM (card from "
                               "solar-small): above the 25 V panel maximum, so ESD and short surges only"})
SMAJ16A = D("SMAJ16A", "Diode_SMD:D_SMA", v_rrm=16, i_f=15.4, kind="D_TVS", manufacturer="Littelfuse",
            datasheet=DS["SMAJ"], fields=_lcsc("C353474", "expand"),
            source={"ratings": "SMAJ16A: VRWM 16 V, VBR 17.8 V min, VC 26 V @ 15.4 A, 1 uA at VRWM"})

# KiCad has no 2410/6125 fuse footprint (the cheaper JFC2410 has none); the Littelfuse NANO2 451 has one
FUSE_10A = Fuse(10, 125, "Fuse:Fuse_Littelfuse-NANO2-451_453", mpn="0451010.MRL", manufacturer="Littelfuse",
                datasheet=DS["NANO2"], breaking_a=50, fields=_lcsc("C44479", "expand, stock 14452 on 2026-12-03"),
                source={"ratings": "Littelfuse 451/453 DS: 10 A very fast-acting, 125 V, 50 A interrupting at 125 V "
                                   "AC/DC, cold resistance ~5 mOhm [S]"})

# ---------------------------------------------------------------------------------------------
# Connectors

TERM_5_08 = Conn(2, "TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-2-5.08_1x02_P5.08mm_Horizontal", i_max=10,
                 v_max=250, mpn="KF128-5.08-2P-AA", manufacturer="Cixi Kefa", fields=_lcsc("C474952", "expand"),
                 datasheet="https://www.lcsc.com/datasheet/C474952.pdf",
                 source={"pins": "KF128 5.08 mm 2-pole: same 5.08 mm pitch and 1.3 mm hole as the Phoenix MKDS "
                                 "footprint [S]; pin 1 = +", "ratings": "LCSC listing [S]: 24 A, 250 V"})

BARREL = PartDef(
    mpn="PJ-102AH", manufacturer="CUI Devices", datasheet=DS["PJ102AH"], category="connector",
    symbol="Connector:Barrel_Jack_Switch", footprint="Connector_BarrelJack:BarrelJack_CUI_PJ-102AH_Horizontal",
    description="DC barrel jack 2.0 mm pin, 5.5 mm sleeve, 5 A 24 V, through-hole",
    pin_names={"1": "TIP", "2": "SLEEVE", "3": "SW"},
    ratings=Ratings(v_max=24, i_max=5),
    source={"pins": "KiCad Connector:Barrel_Jack_Switch (pin 1 drawn at the centre pin, 2 sleeve, 3 switch) and "
                    "BarrelJack_CUI_PJ-102AH_Horizontal pads 1-3 [I: CUI drawing not read; Q-4]",
            "pin_names": "same as pins: KiCad's Barrel_Jack_Switch symbol, not CUI's drawing [I] (Q-4)",
            "ratings": "LCSC listing [S]: 5 A, 24 V, 2.0 mm pin"},
    fields=_lcsc("C3096093", "expand, stock 1188 on 2026-12-03"))

JST_PH2 = Conn(2, "Connector_JST:JST_PH_B2B-PH-K_1x02_P2.00mm_Vertical", i_max=2, v_max=100,
               mpn="B2B-PH-K-S(LF)(SN)", manufacturer="JST", fields=_lcsc("C131337", "expand"),
               datasheet="https://www.jst-mfg.com/product/pdf/eng/ePH.pdf", source={"ratings": "JST PH: 2 A, 100 V"})

HOLE_M3 = MountingHole()
