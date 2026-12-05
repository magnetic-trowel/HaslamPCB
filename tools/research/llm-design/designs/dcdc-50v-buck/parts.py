# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Part cards for dcdc-50v-buck: one PartDef per distinct part.

Datasheets read on 2026-12-05 with `haslamsynth ds` (LCSC copies; text with pdftotext, drawings rendered).
JLC/LCSC numbers and stock from the JLCPCB parts API on 2026-12-05 (`haslamsynth jlc --search`). [S] marks a
secondary source (the LCSC parametric listing) where the maker's datasheet could not be read.
"""
from haslamsynth import PinDef, Ratings, VLimit
from haslamsynth.lib import IC, C, C_pol, Conn, Fuse, L, LED, MountingHole, R, D

DS = {
    # TI LMR38020 (Chinese edition ZHCSOE3C, Jan 2022, as LCSC serves it; English SNVSBQ7 has the same tables)
    "LMR38020": "https://www.ti.com/lit/ds/symlink/lmr38020.pdf",
    "SS310B": "https://www.lcsc.com/datasheet/lcsc_datasheet_2407261726_MDD-Microdiode-Semiconductor-SS310B_C14281.pdf",
    "SMBJ54A": "https://wmsc.lcsc.com/wmsc/upload/file/pdf/v2/lcsc/2201121900_DOWO-SMBJ54A_C2943880.pdf",
    "SWPA8040": "https://www.lcsc.com/datasheet/lcsc_datasheet_2310251551_Sunlord-SWPA8040S150MT_C16853.pdf",
    "0466": "https://www.littelfuse.com/assetdocs/littelfuse-fuse-466-datasheet",
    "KF128": "https://www.lcsc.com/datasheet/lcsc_datasheet_2408211511_Cixi-Kefa-Elec-KF128-5-08-2P-AA_C474952.pdf",
    "DC005": "https://www.lcsc.com/datasheet/lcsc_datasheet_2008122035_XUNPU-DC-005-A200_C720557.pdf",
    "RV100V47": "https://www.lcsc.com/datasheet/lcsc_datasheet_2505151725_jieerrui-RV100V47M8X10_C48935391.pdf",
}


def _lcsc(code, note):
    return {"LCSC": code, "JLC": note}


def res(ohms, pkg="0603", tol="1%", **kw):
    v = f"{ohms / 1e6:g}M" if ohms >= 1e6 else f"{ohms / 1e3:g}k" if ohms >= 1e3 else f"{ohms:g}"
    return R(v, pkg=pkg, tol=tol, **kw)


def cap(value, v, pkg="0603", diel="X7R", **kw):
    return C(value, v, pkg=pkg, dielectric=diel, **kw)


# ---------------------------------------------------------------------------------------------
# Converter IC

LMR38020 = IC(
    "LMR38020SDDAR", manufacturer="Texas Instruments", datasheet=DS["LMR38020"],
    description="4.2-80 V 2 A synchronous buck, PFM with spread spectrum, 200 kHz-2.2 MHz (RT), SO PowerPAD-8",
    footprint="Package_SO:TI_SO-PowerPAD-8_ThermalVias",
    pins=[PinDef("1", "GND", "power_in", "bottom"), PinDef("2", "EN", "input", "left"),
          PinDef("3", "VIN", "power_in", "left"), PinDef("4", "RT", "passive", "left"),
          PinDef("5", "FB", "input", "right"), PinDef("6", "PG", "open_collector", "right"),
          PinDef("7", "BOOT", "passive", "top"), PinDef("8", "SW", "power_out", "right"),
          PinDef("9", "EP", "power_in", "bottom")],
    ratings=Ratings(limits=[VLimit(("VIN", "SW"), ("GND",), 85, v_rec=80),
                            VLimit(("FB", "RT"), ("GND",), 5.5, derate=False),
                            VLimit(("PG",), ("GND",), 20, v_rec=20)],
                    t_min=-40, t_max=150),
    source={"pins": "LMR38020 DS ZHCSOE3C s.6 Fig. 6-1 / Table 6-1 (DDA: 1 GND, 2 EN, 3 VIN, 4 RT/SYNC, 5 FB, 6 PG, "
                    "7 BOOT, 8 SW; EP to GND)",
            "ratings": "DS s.7.1 Abs Max: VIN, SW 85 V; EN VIN+0.3 V; FB, RT, BOOT-SW 5.5 V; PG 20 V; TJ 150 C. "
                       "s.7.2: VIN 4.2-80 V, 0-2 A, fSW 200-2200 kHz. s.7.4: VREF 1.0 V +/-1.5 %, ISC 2.6-3.8 A, "
                       "RDS(on) 303/133 mOhm, tON-min 131 ns max, tOFF-min 300 ns max, tSS 4 ms. s.7.3: RthJB 13.6 K/W"},
    fields=_lcsc("C3192337", "expand, stock 15489 on 2026-12-05"),
    haslam=dict(v_sw_max_V=85.0, why="LMR38020 DS ZHCSOE3C s.7.1: SW abs max 85 V"))

# ---------------------------------------------------------------------------------------------
# Discretes

SS310B = D("SS310B", "Diode_SMD:D_SMB", v_rrm=100, i_f=3.0, kind="D_Schottky", manufacturer="MDD (Microdiode)",
           p_max=1.08,
           datasheet=DS["SS310B"], fields=_lcsc("C14281", "expand, stock 74092 on 2026-12-05"),
           source={"ratings": "MDD SS32B-SS3200B Rev 2024A3 p.1: VRRM 100 V, IF(AV) 3 A, IFSM 80 A, VF 0.85 V at 3 A, "
                              "IR 0.3 mA at 100 V 25 C / 3 mA at 100 C, RthJA 60 K/W on 5 x 5 cm copper, TJ 150 C",
                   "p_max": "(150 C - 85 C ambient, REQ-3) / 60 K/W = 1.08 W (no power rating stated)"})

SMBJ54A = D("SMBJ54A", "Diode_SMD:D_SMB", v_rrm=54, i_f=6.89, kind="D_TVS", manufacturer="DOWO",
            datasheet=DS["SMBJ54A"], fields=_lcsc("C2943880", "expand, stock 9228 on 2026-12-05"),
            source={"ratings": "DOWO SMBJ series p.1-4: VRWM 54 V, VBR 60.0-66.3 V at 1 mA, VC 87.1 V at IPP 6.89 A "
                               "(10/1000 us), PPP 600 W, IR 1 uA at VRWM, TJ -55..150 C"})

L_15U = L("15uH", "Inductor_SMD:L_Sunlord_SWPA8040S", i_max=2.6, i_sat=3.4, mpn="SWPA8040S150MT",
          manufacturer="Sunlord", datasheet=DS["SWPA8040"], fields=_lcsc("C16853", "expand, stock 15490 on 2026-12-05"),
          source={"ratings": "LCSC listing [S]: 15 uH +/-20 %, 2.6 A rated, 3.4 A saturation, 47 mOhm, 8 x 8 x 4 mm. "
                             "The LCSC PDF is LCSC's ISO certificate, not the datasheet (FRICTION.md); confirm Isat "
                             "definition (-30 % L) against Sunlord's SWPA catalogue"})

C_BULK = C_pol("47uF", 100, "Capacitor_SMD:CP_Elec_8x10.5", mpn="RV100V47M8X10", manufacturer="jieerrui",
               datasheet=DS["RV100V47"], fields=_lcsc("C48935391", "expand, stock 164515 on 2026-12-05"),
               source={"ratings": "LCSC listing [S]: 47 uF 100 V, -40..105 C, 2000 h at 105 C, 119 mA at 120 Hz, "
                                  "8 x 10.5 mm SMD. Damps the input LC (DS s.9.2.2.6), carries little ripple"})

FUSE_2A = Fuse(2, 63, "Fuse:Fuse_1206_3216Metric", mpn="0466002.NRHF", manufacturer="Littelfuse",
               datasheet=DS["0466"], breaking_a=50, fields=_lcsc("C3105", "expand, stock 41295 on 2026-12-05"),
               source={"ratings": "466 series (LCSC listing [S]): 2 A fast, 63 V, 50 A interrupting, -55..90 C"})

LED_G = LED("green", pkg="0603")

TERM_5_08 = Conn(2, "TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-2-5.08_1x02_P5.08mm_Horizontal", i_max=10,
                 v_max=250, mpn="KF128-5.08-2P-AA", manufacturer="Cixi Kefa", datasheet=DS["KF128"],
                 fields=_lcsc("C474952", "expand, stock 28307 on 2026-12-05"),
                 source={"pins": "KF128 5.08 mm 2-pole: same pitch and 1.3 mm hole as the Phoenix MKDS footprint "
                                 "[S]; wire entry on the footprint's +y side (KiCad Fab drawing)",
                         "ratings": "LCSC listing [S]: 24 A, 250 V, -40..105 C"})

# DC-005-A200 (XUNPU): the drawing's pins 4 (centre pin), 2 (sleeve) and 3 (switch) are the EasyEDA land
# pattern's pads 1 (x +3.07), 2 (x -3.08) and 3 (x +0.42, offset 4.66 mm): 6.2 mm and 4.7 mm spacings match.
JACK_DC005 = Conn(3, "custom:DC-005-A200", i_max=3, v_max=30, mpn="DC-005-A200", manufacturer="XUNPU",
                  datasheet=DS["DC005"], pin_names={"1": "PIN", "2": "SLEEVE", "3": "SW"},
                  fields=_lcsc("C720557", "expand, stock 114230 on 2026-12-05"),
                  source={"pin_names": "XUNPU DC-005-AXXX drawing, electrical circuit (4 pin, 2 sleeve, 3 switch)",
                          "pins": "XUNPU DC-005-AXXX drawing (electrical circuit: 4 = pin, 2 = sleeve, 3 = switch; "
                                  "recommended PCB layout 13.80/7.60/11.10/4.70 mm) mapped onto EasyEDA C720557 pads",
                          "footprint": "EasyEDA/LCSC C720557 via haslamsynth fp-fetch; checked against the drawing's "
                                       "recommended PCB layout (pad spacings 6.2 mm and 4.7 mm)",
                          "ratings": "drawing SPECIFICATIONS: 30 V DC / 3 A, -30..70 C, 2.0 mm pin (Q-2)"})

HDR_1x2 = Conn(2, "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical", i_max=3, v_max=50,
               mpn="PZ254V-11-02P", manufacturer="XFCN", fields=_lcsc("C492401", "expand, stock 757651 on 2026-12-05"),
               datasheet="https://www.lcsc.com/datasheet/C492401.pdf",
               source={"ratings": "LCSC listing [S]: 3 A, 250 V, -40..105 C"})

HOLE_M3 = MountingHole()
