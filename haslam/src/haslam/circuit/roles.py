# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Part and net roles from what a .kicad_pcb states: names, values, footprints, lib ids, pin
functions and types, fields, net classes and connectivity. Never positions.

Part roles come in two steps.
1. Kind (what the part is): a softmax over per-kind evidence scores from the reference
   prefix, lib id, value, Description/MPN fields, pin names and count, and attributes, with an
   explicit 'unknown' class. Kinds: resistor, resistor_array, capacitor, inductor, ferrite,
   common_mode_choke, transformer, diode, led, transistor, ic, crystal, oscillator,
   connector, antenna, test_point, mounting_hole, fiducial, switch, heatsink, jumper, net_tie,
   fuse, battery, buzzer, microphone, relay, potentiometer, thermistor, varistor,
   optocoupler, module, graphic, mechanical. A subtype refines it (schottky, tvs, esd_array,
   zener, rectifier, signal; nmos, pmos, npn, pnp; linear/switching/module regulator, mcu,
   fpga, memory, phy, opamp, ...; usb, power, header, rf, ethernet, audio, debug, ... for
   connectors).
2. Role (what it does on this board), from its nets: a capacitor between a rail and ground is
   decoupling or bulk by value and body; a resistor at or below 0.2 ohm (or a 4-terminal
   body) is a shunt; a resistor pair from a node to a rail and to ground is a divider; and so
   on. structures.py refines roles for parts that belong to a structure.

Net roles: ground (signal, analog, power, chassis, isolated), rails with a voltage
Belief (name, regulator part number, USB, battery; capacitor ratings bound it), switch
nodes, clocks, high-speed nets and differential pairs (by interface), analog-sensitive nets,
RF, reset and boot, and general signals with an interface tag. Each net gets one primary
role (priority ground > rail > switch_node > rf > clock > high_speed > analog > reset/boot
> signal) and keeps the others as tags.

All decisions carry `Evidence` (evidence.py); confidences are logistic in summed log odds.
"""
from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from haslam.parts import identity

from . import values as V
from .directions import diode_ends, regulator_ends
from .evidence import MODERATE, STRONG, WEAK, Evidence, confidence, ev, softmax_pick
from .mcu_pins import adc_channel
from .netlist import Netlist, Part
from .part_limits import limits

# =============================================================================== keyword tables
I = re.I


def rx(p, flags=I):
    """Compile a pattern; rx(0, pattern) compiles it case-sensitively (lib ids are CamelCase, and
    case-insensitive substrings misfire: 'ExtraFootprints' contains 'traFo')."""
    if isinstance(p, int):
        p, flags = flags, p
    return re.compile(p, flags)


# reference-designator prefix -> {kind: weight}
PREFIX = {
    'C': {'capacitor': 2.5}, 'CP': {'capacitor': 2.0}, 'CE': {'capacitor': 1.5}, 'CIN': {'capacitor': 2.0},
    'COUT': {'capacitor': 2.0},
    'R': {'resistor': 2.5}, 'RS': {'resistor': 1.5}, 'RSH': {'resistor': 2.0},
    'RN': {'resistor_array': 2.5}, 'RA': {'resistor_array': 1.5}, 'RR': {'resistor_array': 1.5},
    'L': {'inductor': 2.0, 'ferrite': 0.7}, 'FB': {'ferrite': 3.0}, 'FL': {'ferrite': 1.0, 'common_mode_choke': 1.0},
    'D': {'diode': 2.0, 'led': 0.8}, 'CR': {'diode': 1.5}, 'VD': {'diode': 1.5}, 'ZD': {'diode': 2.0}, 'DZ': {'diode': 2.0},
    'TVS': {'diode': 2.5}, 'ESD': {'diode': 2.5},
    'LED': {'led': 3.0}, 'LD': {'led': 1.5}, 'DL': {'led': 1.5}, 'DS': {'led': 1.5},
    'Q': {'transistor': 2.0}, 'T': {'transformer': 1.2, 'transistor': 0.8}, 'TR': {'transformer': 1.0, 'transistor': 1.0},
    'VT': {'transistor': 2.0}, 'FET': {'transistor': 2.5}, 'M': {'module': 0.5, 'mechanical': 0.5},
    'U': {'ic': 2.5}, 'IC': {'ic': 2.5}, 'Z': {'ic': 0.7}, 'N': {'ic': 0.5}, 'DA': {'ic': 1.0}, 'DD': {'ic': 1.0},
    'VR': {'ic': 1.0, 'potentiometer': 1.0}, 'PS': {'ic': 1.0, 'module': 1.0}, 'REG': {'ic': 2.0},
    'Y': {'crystal': 2.5, 'oscillator': 1.0}, 'XTAL': {'crystal': 3.0}, 'X': {'crystal': 0.8, 'connector': 0.8, 'oscillator': 0.4},
    'XT': {'crystal': 2.0}, 'OSC': {'oscillator': 3.0}, 'XO': {'oscillator': 2.0}, 'G': {'graphic': 0.8},
    'J': {'connector': 2.5}, 'P': {'connector': 1.5}, 'CN': {'connector': 2.5}, 'CON': {'connector': 2.5},
    'CONN': {'connector': 2.5}, 'USB': {'connector': 2.0}, 'JK': {'connector': 2.0}, 'XS': {'connector': 2.0},
    'XP': {'connector': 2.0}, 'J_P': {'connector': 2.0}, 'PWR': {'connector': 1.0}, 'TB': {'connector': 2.0},
    'TP': {'test_point': 3.0}, 'H': {'mounting_hole': 2.0}, 'MH': {'mounting_hole': 3.0}, 'HOLE': {'mounting_hole': 3.0},
    'MTG': {'mounting_hole': 3.0}, 'ST': {'mounting_hole': 1.0},
    'FID': {'fiducial': 3.0}, 'FD': {'fiducial': 2.0}, 'REF': {'graphic': 1.0},
    'SW': {'switch': 2.5}, 'S': {'switch': 1.5}, 'BTN': {'switch': 2.5}, 'KEY': {'switch': 2.0}, 'KSW': {'switch': 2.5},
    'SWA': {'switch': 1.5}, 'SWB': {'switch': 1.5}, 'SWC': {'switch': 1.5}, 'SWD': {'switch': 1.0}, 'RSW': {'switch': 2.0},
    'K': {'relay': 2.0, 'switch': 0.5}, 'RL': {'relay': 1.5}, 'RLY': {'relay': 2.5},
    'JP': {'jumper': 2.5}, 'SJ': {'jumper': 2.5}, 'W': {'jumper': 1.5}, 'NT': {'net_tie': 3.0},
    'F': {'fuse': 2.5}, 'FU': {'fuse': 2.5}, 'PTC': {'fuse': 2.0}, 'PF': {'fuse': 1.5},
    'BT': {'battery': 2.5}, 'BAT': {'battery': 2.0, 'connector': 0.8},
    'BZ': {'buzzer': 2.5}, 'LS': {'buzzer': 2.0}, 'SPK': {'buzzer': 2.0}, 'MK': {'microphone': 2.5}, 'MIC': {'microphone': 2.5},
    'RV': {'potentiometer': 2.0, 'varistor': 0.8}, 'POT': {'potentiometer': 2.5},
    'TH': {'thermistor': 1.5}, 'RT': {'thermistor': 1.5}, 'NTC': {'thermistor': 2.5},
    'AE': {'antenna': 3.0}, 'ANT': {'antenna': 3.0}, 'E': {'antenna': 0.5},
    'HS': {'heatsink': 3.0}, 'A': {'module': 1.0}, 'MOD': {'module': 2.0}, 'SH': {'mechanical': 1.5}, 'MCU': {'ic': 1.5, 'module': 1.0},
    'OK': {'optocoupler': 2.0}, 'OC': {'optocoupler': 1.5}, 'ISO': {'optocoupler': 1.0, 'ic': 1.0},
    'LOGO': {'graphic': 3.0}, 'KIBUZZARD': {'graphic': 3.0}, 'GRAPHIC': {'graphic': 3.0},
}

# (kind, subtype or None, weight, regex on value/MPN/description text)
TEXT_RULES = [
    # capacitors
    ('capacitor', None, 2.0, rx(r'\bcapacitor\b|\bcap(acitor)?\s+(cer|ceramic|tant|alu|elec)|\bMLCC\b|unpolari[sz]ed cap|polari[sz]ed cap')),
    ('capacitor', None, 1.5, rx(r'\b(GRM|GCM|CL\d{2}[ABC]|C\d{4}X\d|CC(0201|0402|0603|0805|1206|1210|1812|2220)|[EJLTU]MK(063|105|107|212|316|325|432)|C1005|C1608|C2012|C3216|'
                                 r'CGA\d|GJM|EEE-|EEU-|UVR|UWT|T491|T520|TAJ[A-E]|TPS[A-E]\d)\w*', 0)),
    # resistors
    ('resistor', None, 2.0, rx(r'\bresistor\b|\bthick film\b|\bthin film\b|\bres\s+(smd|thick|thin|0402|0603|0805)')),
    ('resistor', None, 1.5, rx(r'\b(RC(0[1-8]0[0-5]|1005|1608|2012|3216|12(06|10|18)|2010|2512)|ERJ-?\w+|CRCW\d+|RMCF|WR\d{2}|ERA-|RK73|MCR\d{2}|CR\d{4}-|0402WGF|0603WAF|'
                                r'RT0402|RT0603|RC0402|RC0603)', 0)),
    ('resistor', 'shunt', 2.0, rx(r'\bshunt\b|current sense res|\bWSL\d|\bWSK\d|\bWSR\d|\bCSR\d|\bPMR\d|\bLRMAP|\bKRL\d|\bCSS\d|\bULR\d|\bERJ-?\w*M\w*|Kelvin')),
    # inductors, beads, chokes, transformers
    ('inductor', None, 2.0, rx(r'\binductor\b|power ind|\bIHLP|\bSRP\d|\bSRN\d|\bSRR\d|\bXAL\d|\bXFL\d|\bMAPI|\bCD5\d|\bSWPA\d|'
                                r'\bASPI|\bLQH\d|\bLQM\d|\bNR\d{4}|\bVLS\d|\bDFE\d|\bTFM\d|\bMLZ\d|\bLPS\d|\bME3220|\bYSRH|\bWE-?P|\bSER29|'
                                r'\bCBW\d|\bLMSC\d|\b744\d{3}')),
    ('inductor', 'rf', 1.0, rx(r'\bLQW\d|\bLQG\d|\bLQP\d|\b0402CS|\b0603CS|\bL-07C|\bLL1005|\bLQW15')),
    ('ferrite', None, 3.0, rx(r'ferrite|\bbead\b|\bBLM\d|\bMPZ\d|\bBK\d{4}|\bHZ\d{4}|\bFBMH|\bMMZ\d|\bBLA\d|\bHI\d{4}|\bMI\d{4}|'
                               r'\bPE-\d{4}PFB|\bFB_\d|\bWE-CBF|\bUPZ\d|\bCIM\d|\bBKP\d|\bCBW\d{6}|\bGZ\d{4}|\bSBY\d|'
                               r'\b\d+\s*(R|Ω|ohm|Ohm|OHM|Z)\s*@|@\s*100\s*MHz')),
    ('common_mode_choke', None, 3.0, rx(r'common.?mode|\bCMC\b|\bACM\d|\bDLW\d|\bDLP\d|\bWE-CNSW|\bSRF\d{4}|\bACT45|\bCMM\d|\bMCZ\d')),
    ('transformer', None, 2.5, rx(r'transformer|\btrafo\b|\bpulse transformer|\bmagnetics\b|\bHX\d{4}|\bH1102|\bHR6\d{4}|\bTL016')),
    # diodes
    ('diode', 'schottky', 3.0, rx(r'schottky|\bBAT\d{2}|\bBAS[47]0|\bBAS30\d\d|\bSS\d{2,3}\b|\bSK\d{2,3}(?!\d)|\bSM5819|\b1N58\d{2}|\bMBRS?\d|\bPMEG\d|'
                                   r'\bSBR\d|\bSTPS\d|\bRB\d{3}|\bCUS\d|\bBS5817|\bSSA\d{2}|\bSKL\d|\bVSS\d|\bNSR\d|\bCDBA|\bDSS\d|'
                                   r'\bB\d{3,4}(-13|W|LW)?\b|\bSBRT|\bPDS\d|\bSL\d{2}\b|\bXBS\d|\b1N5817|\b1N5819')),
    ('diode', 'tvs', 3.0, rx(r'\bTVS\b|transient|\bSMAJ|\bSMBJ|\bSMCJ|\bSMF\d|\bP6KE|\bP4SMA|\b1\.5KE|\bSMDJ|\bSZ\w*\d|\bSLVU|'
                              r'\bLXES|\bSD\d{2}C?\b|\bPESD\d|\bESDA\d|\bESD\d{1,2}[A-Z]|\bD5V0|\bCDSOD|\bH5V|\bNSPM|\bSMS\d|\bTVS\d|'
                              r'\bSP(?!3[2-4]\d\d|30[78]\d)\d{4}|\bGBLC|\bESD5|\bCESD|\bMMBZ|\bSMAZ|\bTPSMA|\bSMBZ|\bUCLAMP|\bDT1042|\bESDLC|\bLC03')),
    ('diode', 'esd_array', 3.0, rx(r'\bUSBLC\d|\bTPD\d+E|\bESD\d{3}|\bPRTR5V|\bRCLAMP|\bSRV05|\bIP42\d{2}|\bNUP\d|\bSP05\d|'
                                    r'\bTPD\d[A-Z]|\bCM1213|\bESDA6|\bSRDA|\bPGB\d|\bNUF\d|\bECMF|\bESD7|\bTPD2|\bTPD4|\bPESD2CAN|'
                                    r'\bLCDA|\bULC\d|\bSMF05|\bCDDFN|\bH5VU|\besd protection|ESD array')),
    ('diode', 'zener', 2.5, rx(r'zener|\bBZX\d|\bBZT\d|\bMMSZ|\bZMM\d|\bBZV\d|\bMM3Z|\bDZ2|\b1N47[2-6]\d|\bTZM|\bBZB\d|\bMMBZ52|\bPDZ\d|\bUDZ')),
    ('diode', 'rectifier', 2.0, rx(r'\brectifier\b|\b1N400\d|\b1N540\d|\bS1[A-M]\b|\bUS1[A-M]|\bES[12][A-J]\b|\bMURS?\d|\bUF400\d|'
                                   r'\bRS1[A-M]|\bGS1[A-M]|\bSM4007|\bSOD4007|\bFR10\d|\bRL20\d|\bM7\b|\bUS2[A-M]|\bES1D|\bSF\d{2}\b')),
    ('diode', 'signal', 2.0, rx(r'switching diode|small signal|\b1N4148|\b1N914|\bBAV\d{2}|\bBAS\d{2,3}|\bBAW\d{2}|\b1SS\d|\bLL4148|'
                                r'\bMMBD\d|\bLBAV|\b4148\b')),
    ('diode', 'bridge', 2.5, rx(r'bridge rectifier|\bMB\d{1,2}[SF]\b|\bDB\d{3}|\bKBP\d|\bGBU\d|\bABS\d{1,2}\b|\bDF(005|0[1-8]|10)[SM]\b|\bHD0\d')),
    ('diode', None, 1.5, rx(r'\bdiode\b')),
    ('led', None, 3.0, rx(r'light emitting|\bLED\b|\bWS2812|\bSK6812|\bSK6805|\bAPA102|\bAPA107|\bLTST|\bKP-\d|\bKPH-|\bAPT\d{4}|\bSML-|'
                           r'\bOSK\d|\bNCD\d{4}|\bLTE-|\bTLPR|\bRGB\b|\bXTEAWT|\bAPHB|\bORH-')),
    ('led', None, 1.5, rx(r'^(RED|GREEN|BLUE|YELLOW|WHITE|AMBER|ORANGE|GRN|YLW|BLU|RLED|GLED|BLED)\b')),
    ('led', None, 0.6, rx(r'^(PWR|POWER|STATUS)\b')),
    # transistors
    ('transistor', 'nmos', 2.5, rx(r'N-?MOS|N-?ch(annel)?\b|\b2N7002|\bBSS138|\bBSS123|\bAO3400|\bAO34[01][02]\b|\bIRLML(2502|0030|6244|2060)|'
                                   r'\bSI2302|\bSI2300|\bDMN\d|\bDMG1012|\bNTR4\d{3}N|\bFDN3\d\dA?N\b|\bFDC3601|\bCSD[18]\d{4}|\bBSC\d{3}N|\bIPT\d{3}N|'
                                   r'\bIPB\d{3}N|\bIPD\d{3}N|\bPMV\d{2}EN|\bPMZ\d{3}UN|\bBS170|\bIRF(?!9)\w*\d|\bIRL[BRSZ]\d|\bEPC\d{4}|\bAON\d|'
                                   r'\bSQ\d{4}EN|\bBUK\d|\bPSMN|\bNVMFS|\bNTMFS|\bMMBT7002|\bDMN10H|\bPMV50ENE|\bRQ\dE|\bAOD4\d\d\b')),
    ('transistor', 'pmos', 2.5, rx(r'P-?MOS|P-?ch(annel)?\b|\bBSS84|\bAO3401|\bAO3407|\bIRLML(6402|6401|9301)|\bSI230[17]|\bSI2305|\bDMP\d|'
                                   r'\bDMG2305|\bDMG3415|\bFDN3\d\dA?P\b|\bCSD2[2-5]\d{3}|\bNTR\d{4}P|\bNTR1P|\bPMZB\d{3}UP|\bAOD403|\bSIA445|\bZXMP\d|\bBC2301|\bIRF9|\bSI4435|'
                                   r'\bFDS\d{4}P|\bAO4407')),
    ('transistor', 'npn', 2.5, rx(r'\bNPN\b|\b2N3904|\b2N2222|\bMMBT3904|\bMMBT2222|\bBC8[1-4]\d|\bBC54[6-9]|\bBC23[7-9]|\bBC18[2-4]|\bS8050|\bS9013|'
                                  r'\bPMBT3904|\bMPSA4[2-4]|\bBCX5[456]|\bTIP(29|3[135]|41|4[7-9]|50)(?!\d)|\bTIP12[0-2](?!\d)|\bBD13[579](?!\d)|\bMJD(31|41|44|3055)|\bBC550|\bMBT3904|\bLBC846|\bBCV27')),
    ('transistor', 'pnp', 2.5, rx(r'\bPNP\b|\b2N3906|\b2N2907|\bMMBT3906|\bMMDT3906|\bBC8[5-6]\d|\bBC80[7-8]|\bBC5(5[6-9]|60)|\bTIP(3[0246]|42)(?!\d)|\bTIP12[5-7](?!\d)|\bBD1(3[68]|40)(?!\d)|\bMJD(32|42|45|2955)|\bBC30[7-9]|\bS8550|\bS9012|'
                                  r'\bMPSA9[2-3]|\bBCX5[1-3]|\bBCM857|\b3906\b|\bHN4A56')),
    ('transistor', None, 2.0, rx(r'\bMOSFET\b|\btransistor\b|\bBJT\b|\bIGBT\b|\bFET\b')),
    # crystals, oscillators
    ('crystal', None, 3.0, rx(r'\bcrystal\b|\bquartz\b|\bresonator\b|\bXTAL|\bABM\d|\bABS\d{2}|\bECS-\d{2,3}|\bTSX-?\d|\bCX3225|\bFA-\d{3}|'
                               r'\bNX(1612|20(12|16)|2520|3215|3225|5032|8045)|\bFC-\d{3}|\b7A-\d|\bYIC-|\bASEK|\bQ\d+(\.\d+)?MHz|\bCrystal_GND')),
    ('oscillator', None, 3.0, rx(r'oscillator|\bTCXO\b|\bVCXO\b|\bOCXO\b|\bMEMS osc|\bASE-|\bASDM|\bDSC\d{4}|\bSIT\d{4}|\bSG-\d{3,4}|\bSG\d{3}(?!\d)|\bSG(1612|2016|2520|3225|5032|7050)(?!\d)|'
                                  r'\bKC2520|\bOB3225|\bECS-\d{4}MV|\bASFL|\bCB3LV|\bASV-|\bFXO-|\b512MLF|\bSi5\d{2}\b')),
    # connectors and friends
    ('connector', None, 2.5, rx(r'\bconn(ector)?\b|Conn_\d|\bheader\b|\breceptacle\b|\bplug\b|\bbarrel\b|\bterminal block|\bscrew[ _-]?terminal|'
                                 r'\bjack\b|\bUSB_?[ABC]\b|USB_C_|\bmicro.?SD\b|\bRJ45\b|\bDB\d{1,2}\b|\bDSUB|\bD-SUB|\bIDC\b|\bFFC\b|\bFPC\b|'
                                 r'\bJST\b|\bMolex\b|\bPinHeader|\bPinSocket|\bPin_Header|\bSocket_Strip|Conn_0\dx|CONN_\d|\bSMA\b|\bU\.?FL\b|'
                                 r'\bMMCX\b|\bBNC\b|\bMagJack\b|\bHDMI\b|\bSODIMM\b|\bM\.2\b|\bFMC\b|\bTag-?Connect|\bTC20[35]0|\bSFP\b')),
    ('antenna', None, 3.0, rx(r'\bantenna\b|\bANT[-_ ]\w|\b2450AT|\bW3\d{3}\b|\bAH316|\bchip ant|\bPCB_?ant|\bRF_Antenna')),
    ('test_point', None, 3.0, rx(r'\btest.?point\b|\btest.?pad\b|^TP\d*$|\bTestPoint')),
    ('mounting_hole', None, 3.0, rx(r'mounting.?hole|\bMountingHole|\bSCREWHOLE|\bScrew.?hole|\bstandoff\b|\bMTG\d|\bPLATED_HOLE|\bTooling_Hole|'
                                     r'\bClearanceHole|^Hole$|^H$|^M[2-6]$')),
    ('fiducial', None, 3.5, rx(r'\bfiducial\b|^FID\d*$')),
    ('switch', None, 2.5, rx(r'\bswitch\b|\bbutton\b|\bpush.?button|\btactile\b|^SW_|\bSW_Push|\bSW_SPDT|\bencoder\b|\bKailh|\bCherry\b|\bchoc\b|'
                              r'_SW\b|^SW\d*$|\bS[PD][DS]T\b|\bDP\dT\b|\bslide\b|\btoggle\b|\bDIP.?SW|'
                              r'\bTL3305|\bSKRK|\bTASV|\bSKQG|\bEVQ|\bPTS\d{3}')),
    ('heatsink', None, 3.5, rx(r'heat.?sink|\bHEATSINK')),
    ('jumper', None, 2.5, rx(r'\bjumper\b|SolderJumper|\bJumper_|^JP\d*$|^SJ\d*$')),
    ('net_tie', None, 3.5, rx(r'net.?tie|NetTie')),
    ('fuse', None, 3.0, rx(r'\bfuse\b|\bpolyfuse\b|\bPTC\b|\bMF-MSMF|\bnSMD\d|\bmSMD\d|\b0ZCJ|\b0ZCG|\bMF-R\d|\b1812L\d|\bSMD\d{3}P|\bPTCR|\bresettable')),
    ('battery', None, 3.0, rx(r'\bbattery\b|\bCR2032|\bCR(?!0[2468]0[1-5]|1206|1210|1812|2010|2512)\d{4}\b|\bcell holder|\bCellHolder|\bBatteryHolder|\bBattery_Cell')),
    ('buzzer', None, 3.0, rx(r'\bbuzzer\b|\bbeeper\b|\bspeaker\b|\bpiezo\b|\bPS1240|\bCMI-\d|\bCMT-\d')),
    ('microphone', None, 3.0, rx(r'microphone|\bMEMS mic|\bSPH0\d|\bSPK0\d|\bICS-\d{5}|\bCMC-\d{4}|\bMic_')),
    ('relay', None, 3.0, rx(r'\brelay\b|\bSRD-\d|\bG5V|\bG6K|\bHF\d{2}F|\bTQ2|\bAQY\d')),
    ('potentiometer', None, 3.0, rx(r'potentiometer|\btrimmer\b|\btrimpot|\bR_POT|\b3296W|\b3362P|\b3266W|\bRV09|\bAlpha_RV')),
    ('thermistor', None, 3.0, rx(r'thermistor|\bNTC\b|\bNTCG|\bNCP\d{2}[XW]|\b\d+k\s*\d{4}K\b|\bB57\d{3}')),
    ('varistor', None, 3.0, rx(r'varistor|\bMOV\b|\bMOV-|\bV\d{2,3}E|\bS\d{2}K\d')),
    ('optocoupler', None, 5.5, rx(r'opto.?coupler|optoisolator|photocoupler|solid.?state relay|PhotoMOS|\bPC817|\b6N13[5-9]|\bTLP\d{3}|\bH11[A-L]\d|\b4N2[5-8]|\b4N3[5-7]|'
                                   r'\bMOC\d{4}|\bGAQY|\bEL817|\bPS2501|\bVTL5C|\bLTV-?\d|\bSFH6\d{2}|\bACPL|\bHCPL|\bVO\d{3,4}')),
    ('module', None, 3.0, rx(r'\bmodule\b|\bWROOM|\bWROVER|\bESP32-[A-Z0-9]+-MINI|\bMINI-1|\bESP-\d{2}|\bXIAO|\bRPi_Pico|^Pico\w*$|\bArduino|'
                              r'\bWeMos|\bDevKit|breakout|\bXBEE|\bXB24|\bNORA-|\bBL54L|\bRFM9\d|\bSIM\d{3,4}|\bProMicro|\bRP2040-Zero|'
                              r'\bDFPlayer|\bMini360|\bSC14CVMDECT|\bmikoto|\bSAMD21_breakout|SUPERMINI|\bHC-0\d|\bnRF52\d{2}-\w*module|'
                              r'\bTeensy|\bDaisy.?Seed')),
    ('graphic', None, 2.5, rx(r'\blogo\b|\bOSHW\b|\bWEEE\b|\bROHS\b|\bkibuzzard|\bQRCode|\bgraphic|\bSign_|\bLONGTHING|\bart\b|\bCreative_Commons')),
    ('mechanical', None, 1.5, rx(r'\bMECHANICAL\b|\bPCM_kikit:Board|\bpanel|\bmouse.?bite|\bcutout')),
]

LIB_RULES = [
    ('capacitor', 3.0, rx(0, r'(^|:)(C|CP|CAP)_|Capacitor|CAP[CM]\d{4}|EIA_\d{4}_CAP|Cap_|_Elec_|C_Elec|Capacitors|CP_Radial|C_Disc|C_Rect')),
    ('resistor', 3.0, rx(0, r'(^|:)R_(?!Array|Pack|POT)|Resistor(?!_Array)|RES[CM]\d{4}|EIA_\d{4}_RES|Resistors')),
    ('resistor_array', 3.0, rx(0, r'R_Array|Resistor_Array|R_Pack|Resistor_Pack|ARRAY|CAY16|_Array_')),
    ('inductor', 2.5, rx(0, r'(^|:)L_|Inductor|IND[CM]?\d{4}|IND_|EIA_\d{4}_INDUCTOR|IHLP|SRP\d|SRN\d|SRR\d|CD5\d|SWPA|Coil|INDC|HSMRH|SMDRI')),
    ('ferrite', 3.0, rx(0, r'Ferrite|(^|:)FB_\d|Bead')),
    ('common_mode_choke', 3.0, rx(0, r'CommonMode|Choke_Common|L_CommonMode|CMC_')),
    ('transformer', 3.0, rx(0, r'Transformer|Trafo|PulseTransformer|Audio_transformer')),
    ('diode', 2.5, rx(0, r'(^|:)D_|Diode|SOD-?\d{2,3}|(^|[_:])SMA(_|$)|(^|[_:])SM[BC](_|$)|DO-?\d{2}|MELF|DO214|SMA-KA|SOD\d{3}|D_SMA|Diodes_SM')),
    ('led', 3.0, rx(0, r'(^|:)LED|LED_|_LED|WS2812|SK6812|SK6805|APA102|PLCC.?\d|LED-\d')),
    ('transistor', 1.0, rx(0, r'Package_TO_SOT|SOT-?23|SOT-?323|SOT-?523|TO-92|TO-220|TO-252|TO-263|D2PAK|DPAK|PowerPAK|PowerDI|LFPAK|SOT-?89|'
                           r'SOT-?223|SC-?70|PG-HSOF|TDSON|SuperSO|Transistor')),
    ('ic', 1.5, rx(0, r'Package_(SO|QFP|DFN_QFN|BGA|DIP|SON|CSP|LGA|PLCC|SIP)|SOIC|SSOP|TSSOP|MSOP|QFN|DFN|LQFP|TQFP|PQFP|BGA|WSON|USON|VSON|'
                   r'VQFN|WQFN|UQFN|LGA-\d|LFCSP|TSOT|PLCC|SOP-?\d|DIP-\d|WLCSP|XQFN|XSON|SON\d|QFP')),
    ('crystal', 3.0, rx(0, r'Crystal|Resonator|XTAL|(^|:)Q_|Quartz')),
    ('oscillator', 3.0, rx(0, r'Oscillator|(^|:)OSC|_OSC|TCXO|VCXO')),
    ('connector', 3.0, rx(0, r'Connector|connector|Conn_|CONN|_jst_|jst_ph|jst_sh|PinHeader|PinSocket|Pin_Header|Socket_Strip|TerminalBlock|Terminal_|BarrelJack|DC_?Jack|'
                          r'(^|[_:])USB|Jack_|_Jack|AudioJack|RJ45|RJ11|MagJack|Coax|(^|[_:])SMA_|U\.?FL|IPEX|MMCX|BNC|SMPM|DSUB|D-Sub|IDC-|JST|'
                          r'Molex|Phoenix|Hirose|HRS_|FFC|FPC|microSD|SD_?Card|SDCARD|SIM_|M\.2|PCIe|PCBEdge|PCB-Edge|SODIMM|Tag-Connect|TC20[35]0|'
                          r'Samtec|FTSH|SHF|HDR-|SolderWirePad|Solderpad|WirePad|Wire_Pads|XT30|XT60|Harwin|Keystone5|MIDI|DIN5|XLR|SCART|HDMI|'
                          r'DisplayPort|SFP|QSFP|CardEdge|FMC|USB-C|TYPE-C|MINI-USB|Eurorack_Power|FanPinHeader|Power_Jack|JACK_ALIM|'
                          r'powertab|SolderPads|Socket|_Plug|Receptacle|Header|(^|[-_:])CON\d')),
    # Eagle library names, upper case: DCJACK_2MM_PTH, 2X05_1.27MM, 1X04_LOCK, PINHD-2X5 (KiCad's 'PinHeader_1x02' is
    # matched above; a capacitor or LED plugged into a header keeps its own kind)
    # EAGLE can suffix duplicate package names with @<index>. A header footprint
    # still outweighs a JP reference, but explicit jumper text wins over both.
    ('connector', 2.5, rx(0, r'DC_?JACK|BARREL_?JACK|(^|[_:])[1-4]X\d{1,2}(?:@\d+)?(_|$)|PINHD|'
                             r'(?i:(^|[_:])(?:screw[ _-]?terminal|power[ _-]?jack))')),
    ('antenna', 3.5, rx(0, r'RF_Antenna|Antenna|(^|[_:])ANT_|_ANT(_|$)|PCB_Antenna')),
    ('test_point', 3.5, rx(0, r'TestPoint|Test_Point|(^|:)TP_|TestPad')),
    ('mounting_hole', 4.0, rx(0, r'MountingHole|Mounting_Hole|MTG\d|SCREWHOLE|ClearanceHole|_Clearance_|Tooling_Hole|Standoff|(^|:)Hole|MECHANICAL_CLEARANCE|MTG_|DrillHole|(^|:)M[2-6]_|PanelHole_Bourns')),
    ('fiducial', 3.5, rx(0, r'Fiducial')),
    ('switch', 3.0, rx(0, r'Button_Switch|(^|:)SW_|Switch|_switch|switch_|button|Tactile|TASV|TL3305|SKRK|choc|Kailh|Cherry|MX_|Rotary_Encoder|Encoder|Slide')),
    ('heatsink', 3.5, rx(0, r'Heatsink|HEATSINK|Heat_Sink')),
    ('jumper', 3.0, rx(0, r'Jumper|SolderJumper|SolderBridge')),
    ('net_tie', 3.5, rx(0, r'NetTie|Net_Tie')),
    ('fuse', 3.0, rx(0, r'(^|:)Fuse|Fuse_|PTC_|Polyfuse|Littelfuse')),
    ('battery', 3.0, rx(0, r'Battery|CellHolder|BatteryHolder|Keystone_?30\d\d|battery_holder')),
    ('buzzer', 3.0, rx(0, r'Buzzer|Speaker|Beeper')),
    ('microphone', 3.0, rx(0, r'Microphone|Sensor_Audio|MIC_')),
    ('relay', 3.0, rx(0, r'Relay')),
    ('potentiometer', 3.0, rx(0, r'Potentiometer|TRIM_|Trimmer|RV2X4')),
    ('optocoupler', 2.5, rx(0, r'OptoDevice|Opto')),
    ('module', 3.5, rx(0, r'(^|:)Module|RF_Module|ESP32-|WROOM|XIAO|RPi_Pico|Arduino|WeMos|DevKit|Breakout|XBEE|NORA-|RFM9\d|BL54L|SC14CVMDECT|'
                       r'ProMicro|RP2040.Zero|DFPlayer|Mini360|SUPERMINI|wemos|nice_nano|nano_|_nano|xiao|Teensy|Daisy.?Seed')),
    ('graphic', 3.0, rx(0, r'Logo|LOGO|logo|(^|:)Symbol|kibuzzard|Graphic|GRAPHIC|OSHW|oshw|QRCode|Sign_|Panelization|w_logo|Aesthetic|LONGTHING|bongo|Bongo')),
    ('mechanical', 2.0, rx(0, r'(^|:)Board$|kikit|MECHANICAL|Mechanical|mikoto|Cutout|PanelHole|Mech_')),
]

# IC subtypes from part numbers; first match wins, order matters
BRIDGE_OUTPUT = re.compile(r'^([AB]O[12]|[AB]?OUT\d?[AB]?[12]?|OUT[AB+-]\d?|[AB]OUT\d|OUT\d|OUT_?[ABCUVW]\d?|SH_?[ABC]|SH[ABC]|PH_?[ABC]|[UVW]|OUT[PN]|'
                        r'OUTP[LR]?|OUTN[LR]?|SPK[+-]?\w*|[LR]OUT[PN+-]|OUT_?[LR][PN+-]?|VOUT[+-]|OUT1[AB]|OUT2[AB]|MOT\w*)$', re.I)

IC_RULES = [  # specific families first: the first match the part's body allows wins (ic_subtype)
    ('esd_array', rx(r'\bUSBLC\d|\bTPD\d+E|\bESD\d{3}|\bPRTR5V|\bRCLAMP|\bSRV05|\bIP42\d{2}|\bNUP\d|\bSP05\d|\bCM1213|\bECMF|\bNUF\d|\bCDDFN|\bH5VU')),
    ('fpga', rx(r'\bXC[2-7][A-Z]{1,3}\d|\bXCR3|\bXC95|\bXCKU|\bXCZU|\bICE40|\bLFE5|\bLCMXO|\bECP5|\b10M\d{2}|\bEP4C|\bEP2C|\bEPM\d|\bGW1N|'
                  r'\bATF1[56]|\bGAL\d|\bPAL\d|\bAGL\d|\bA3P\d|\bT20F|\bTi60|\bCCGM|\bS5933|\bXC4\d{3}')),
    ('mcu', rx(r'\bSTM32|\bSTM8|\bATMEGA|\bATTINY|\bATXMEGA|\bAVR\d{2,3}[A-Z]{2}|\bAT90|\bPIC1\d|\bPIC2\d|\bPIC_\d|\bdsPIC|\bRP2040|\bRP2350|'
                 r'\bESP32(?!-[A-Z0-9]+-(MINI|WROOM|WROVER))|\bESP8266|\bnRF5\d|\bnRF9\d|\bSAM[DEGLCV]\d|\bATSAM|\bMCF52|\bCH55\d|\bCH32V|\bEFM32|'
                 r'\bEFR32|\bEFM8|\bAT89|\bGD32|\bPIC32|\bMSPM0|\bMCIMX\d|\bLPC\d{3,4}|\bMSP430|\bCY8C|\bMKL\d|\bMK\d{2}|\bK\d{2}F|\bR7FA|\bRA[246][A-Z]\d|\bTM4C|\bF1C100|\bT113|'
                 r'\bZ80|\bW806|\bCC2(?!5[029]\d)\d{3}|\bCC13\d{2}|\bCC26\d{2}|\bAPM32|\bMIMXRT|\bIMXRT|\bi\.MX|\bSTM32H|\bMyra|\bBM1362|\bmicrocontroller')),
    ('memory', rx(r'\bXC17[0-9S]\d|\bXCF\d{2}[SP]|\bW25[QNX]\d|\bMX25|\bMX66|\bS25FL|\bIS25|\bGD25|\bAT25|\bAT24|\b24C\d|\b24AA|\b24LC|\bM24C|\bM24\d|\b93C\d|\bMT4[17]|\bMT48|'
                    r'\bMT29|\bMT25|\bMT60|\bMT53|\bIS6[1-6]|\bIS4[2-6]|\bIDT61|\bSST\d{2}|\bAPS6404|\bS27K|\beMMC|\bMB85|\bFM25|\bFM24|'
                    r'\b23LC|\bCY62|\bAS4C|\bK4[ABT]\d|\bH5[TA]Q|\bDDR\d|\bSDRAM|\bZDSD|\b4C4001|\bKGST|\bTHGB|\bFLASH\b|\bEEPROM\b|'
                    r'\bSRAM\b|\b28C\d{2}|\b27C\d{2}|\b62256|\bAT28|\bAT49')),
    ('battery_monitor', rx(r'\bMAX1704[89]|\bBQ769\d{2}|\bBQ7695\d|\bBQ7690\d|\bBQ7693\d|\bLTC68\d{2}|\bADBMS\d|\bISL942\d|\bMAX1785\d|\bBQ2970|'
                            r'\bBQ77\d{3}|\bBQ40Z|\bS-8254|\bMP279\d|\bBMS AFE')),
    ('usb_pd', rx(r'\bFUSB3\d{2}|\bSTUSB|\bHUSB\d{3}|\bCYPD\d|\bTPS6598\d|\bIP2721|\bCH224|\bAP33771|\bPD controller')),
    ('phy', rx(r'\bRTL8\d{3}|\bDP83\d{3}|\bKSZ\d{4}|\bLAN87\d{2}|\bLAN9\d{3}|\bVSC8\d{3}|\bAR8\d{3}|\bW5500|\bENC28J60|\bTUSB\d{3,4}|'
                 r'\bUSB33\d\d|\bUSB2514|\bUSB4604|\bLT8912|\bADV7\d{3}|\bTFP\d{3}|'
                 r'\bSN65DSI|\bTC358|\bPTN3\d{3}|\bIT66\d{2}|\bDS90|\bSN75LVDS|\bCH7\d{3}|\bAD724|\bTDA8501|\bTHS7\d{3}|\bMAX985')),
    ('interface', rx(r'\bFT2232|\bFT232|\bFT230|\bFT231|\bFT4232|\bFT201|\bCP210\d|\bCH340|\bCH341|\bCH343|\bCH9102|\bPL2303|\bMCP2200|'
                       r'\bMCP2221|\bMCP255\d|\bMCP2562|\bMCP251\d|\bSN65HVD|\bTCAN\d|\bSIT10\d{2}|\bPCA82C|\bTJA10\d{2}|\bMAX3485|'
                       r'\bMAX485|\bMAX13487|\bTHVD\d|\bSP3485|\bMAX232|\bMAX202|\bMAX3232|\bMAX3237|\bSP3232|\bXR2\d{4}|\bSC18IS|'
                       r'\bPCA9\d{3}|\bTCA9\d{3}|\bTCA6\d{3}|\bPCA6\d{3}|\bMCP230\d{2}|\bTXS0\d{3}|\bTXB0\d{3}|\bPCA9306|\bNTS0\d{3}|'
                       r'\bSN74AVC|\bSN74LVC\dT|\b74LVC\dT|\bLVC1T45|\bLVC8T245|\bTXS02612|\bSI86\d{2}|\bISO7\d{3}|\bADUM\d|\bCH9350')),
    ('motor_driver', rx(r'\bDRV8\d{2,3}|\bTB6612|\bTB67|\bA49\d{2}|\bA39\d{2}|\bL29[38]|\bL62\d{2}|\bTMC2\d{3}|\bTMC5\d{3}|\bTMC6\d{3}|'
                        r'\bMP65\d{2}|\bBD6\d{3}|\bMCF83\d{2}|\bSTSPIN|\bL6474|\bDRV2603|\bAT8236|\bMX1508|\bVNH\d|\bBTN\d{4}|\bMCF8316|'
                        r'\bmotor driver|\bH-?bridge')),
    ('gate_driver', rx(r'\bIX44\d{2}|\bMIC50[12]\d|\bUCC27\d{3}|\bUCC21\d{3}|\bIR21\d{2}|\bIR2\d{3}|\bLM510[0-9]|\bDRV83\d{2}|\bFAN73\d{2}|\bNCP51\d{2}|'
                       r'\bMIC44\d{2}|\bTC44\d{2}|\bADUM4\d{3}|\bLTC70\d{2}|\bMAX1561|\bgate driver|\bEPC23104|\bLM5113|\bLMG1\d{3}')),
    ('audio_amp', rx(r'\bMAX9835\d|\bMAX9836\d|\bTPA\d{4}|\bPAM8\d{3}|\bTAS\d{4}|\bSSM2\d{3}|\bNS4168|\bLM386|\bTDA\d{4}|\bCS4\d{3}|\bPCM\d{4}|'
                     r'\bWM8\d{3}|\bTLV320|\bSGTL5000|\bES8\d{3}|\bAK4\d{3}|\bCS42\d{2}|\bmax98357')),
    ('current_sense', rx(r'\bINA1([36][89]|[89]\d)|\bINA2[0-9]\d|\bINA3\d{2}|\bINA4\d{2}|\bACS7\d{2}|\bMAX4(069|07[0-3]|08[01]|17[23]|37[2-8])|\bMAX9938|\bLMP86\d{2}|\bAD8418|'
                         r'\bZXCT\d|\bLT6106|\bINA2\d{2}A|\bcurrent sense')),
    ('load_switch', rx(r'\bTPS22\d{3}|\bMAX4020[0-3]|\bAP21[4-9]\d|\bAP226\d|\bTPS2[01]\d{2}|\bAP22[89]\d|\bAP25\d{2}|\bSLG5NT|\bRT9742|\bMAX17613|\bNCP4556\d|\bSY62\d{2}|\bMIC20\d{2}|'
                       r'\bLTC4412|\bTPS2115|\bLM6600|\bpower switch|\bload switch|\bideal diode|\bLM5050|\bLTC435\d|\bTPS2116|'
                       r'\bTPS259\d|\bTPS2660|\bLM5069|\bLTC4365|\beFuse')),
    ('adc_dac', rx(r'\bADS\d{4}|\bADS1\d{3}|\bMCP3\d{3}|\bMCP4\d{3}|\bAD7\d{3}|\bAD5\d{3}|\bDAC\d{3,5}|\bMAX11\d{3}|\bMAX5\d{3}|\bLTC2\d{3}|'
                    r'\bMAX6675|\bMAX31855|\bMAX318\d{2}|\bADC\d{3,4}|\bPCM18\d{2}|\bDS4432|\bAD9\d{3}|\bHX711|\bNAU7802|\bCS55\d{2}')),
    ('reference', rx(r'\bLM4040|\bLM4041|\bREF\d{2,4}|\bTL431|\bLM431|\bADR\d{3}|\bMAX6\d{3}|\bLT6656|\bLT1009|\bAZ431|\bvoltage reference|\bshunt reference')),
    ('rf', rx(r'\bSX12\d{2}|\bSX127\d|\bSX126\d|\bCC1101|\bCC25[029]\d|\bCC1\d{3}|\bnRF24|\bAT86RF|\bSI44\d{2}(?!\w*[DE]Y\b)|\bRFM6\d|\bRFM9\d|\bA7105|\bRFX\d{4}|'
                r'\bSKY\d{5}|\bQPF\d{4}|\bLNA\b|\bBGA7\d{2}|\bMAX2\d{3}|\bTRF\d{4}|\bADF\d{4}|\bSi4\d{3}(?!\w*[DE]Y\b)|\bLR11\d{2}|\bRF\s*transceiver')),
    ('sensor', rx(r'\bBME\d{3}|\bBMP\d{3}|\bBMI\d{3}|\bBMA\d{3}|\bBNO\d{3}|\bBMM\d{3}|\bLIS[23]\w+|\bLSM\d|\bISM330|\bLSM6|\bMPU\d{4}|'
                    r'\bICM\d{5}|\bMMC5\d{3}|\bQMC\d|\bAPDS\d|\bTSL\d{4}|\bVEML\d|\bOPT\d{4}|\bPAW\d{4}|\bPMW\d{4}|\bDHT\d{2}|\bSHT\d{2}|'
                    r'\bSHTC\d|\bHDC\d{4}|\bSi70\d{2}|\bMCP98\d{2}|\bTMP\d{3,4}|\bAT30TS|\bLM75|\bDS18B20|\bMAX3\d{4}|\bSCD\d{2}|'
                    r'\bSGP\d{2}|\bCCS811|\bMQ-\d|\bVL53|\bAH\d{4}|\bDRV5\d{3}|\bA13\d{2}|\bTMAG|\bTSOP\d{4}|\bQRE1113|\bRV-8263|'
                    r'\bPCF85\d{2}|\bDS3231|\bRV-\d{4}|\bsensor\b|\bAS5\d{3}|\bMLX9\d{4}')),
    ('regulator_module', rx(r'\bTPSM\d|\bMPM\d{4}|\bLMZ\d|\bMYMG|\bMYRG|\bLTM4\d|\bLTM8\d|\bMUN12|\bRPM\d|\bRPX-|\bR-78|\bRAC\d|\bIRM-\d|'
                            r'\bTSR[ -]?\d|\bTMR[ -]?\d|\bTEN[ -]?\d|\bA05\d\dS|\bA12\d\dS|\bB05\d\dS|\bMORNSUN|\bURB\d{4}|\bP78E|\bVX78|\bCRV1D|'
                            r'\bMini360|\bConverter_DCDC|\bMPT1584|\bVXO\d|power module')),
    ('charge_pump', rx(r'\bICL7660|\bLM2664|\bLM2775|\bTPS60\d{3}|\bMAX1044|\bLTC1044|\bMAX660|\bCAT3200|\bLM27762|\bMAX1680')),
    ('pmic', rx(r'\bnPM\d{4}|\bAXP\d{3}|\bTPS65\d{3}|\bDA9\d{3}|\bACT88\d{2}|\bRT5\d{3}|\bMAX7765|\bBD71\d{3}|\bPF\d{4}|\bMP5\d{3}|\bTPS6521')),
    ('charger', rx(r'\bXC680\d|\bBQ24\d{3}|\bBQ25\d{3}|\bMCP7383\d|\bMCP73831|\bTP4056|\bTP4054|\bLTC4054|\bIP5306|\bMAX1555|\bCN3065|\bLTC4067|'
                   r'\bSL9062|\bMCP7303\d|\bBQ2105\d|\bLTC4162|\bMAX7765')),
    ('regulator_switching', rx(r'\bTPS5\d{3,4}|\bTPS56\d|\bTPS6[0-3]\d{2,3}|\bTPS82|\bTLV6[12]\d{3}|\bLMR\d{4,5}|\bLM259[16]|\bLM257[56]|'
                               r'\bLM267\d|\bLM25\d{3}|\bLM3671|\bLM3670|\bMP1584|\bMP2\d{3}|\bMP1\d{3}|\bMP8\d{3}|\bMPQ\d|\bSY8\d{3}|'
                               r'\bAP63\d{3}|\bAP62\d{3}|\bAP3441|\bAP3012|\bAP3015|\bAOZ\d{4}|\bRT8\d{3}|\bRT60\d{2}|\bRT7\d{3}|\bXL[1-7]\d{3}|'
                               r'\bMT2492|\bMT3410|\bMT3608|\bSX1308|\bTX4138|\bFAN53\d{2}|\bISL85\d{2}|\bLTC3\d{3}|\bLT8\d{3}|\bLT1(37[0-7]|9[34]\d|07[0-6]|17[0-2])(?!\d)|'
                               r'\bLT3(?!0(0[7-9]|[1-9]\d))\d{3}|\bLT1373|\bLT1930|\bLT1935|\bMAX1503\d|\bMAX1750\d|\bMIC2(?!9)\d{4}|\bMIC28\d{3}|\bNCP3\d{3}|\bADP2\d{3}|\bADP1[68]\d{2}(?!\d)|'
                               r'\bST1S\d|\bL5973|\bBD9\w+|\bSC4\d{2}|\bJW5\d|\bETA\d{4}|\bLM27313|\bLM2731|\bLM2735|\bMCP16\d{2}|\bNCP1402|'
                               r'\bBL8530|\bCE8301|\bRT9266|\bHT77\d\d|\bACT4\d{3}|\bSGM61\d{2}|\bLM5\d{3}|\bLM3478|\bMAX1724|\bMIC2250|'
                               r'\bHT746\d|\bME2108|\bME2188|\bXC9[1-3]\d{2}|\bXC63[67]\d|\bLT8364|\bLM25119|\bTPS55340|\bLM2842|\bLM2853|\bAP3211|\bMIC28517|\bR7\d{3}|\bbuck\b|\bboost\b|'
                               r'step.?down|step.?up|switching regulator|\bDC-?DC\b|DC/DC')),
    # TLV7: TI's TLV70x/TLV73x-TLV76x LDOs, but TLV7011-TLV7044 are comparators (opendrone whoop TLV7031
    # made its push-pull output /OSD_SYNC a rail)
    ('regulator_linear', rx(r'\bLDO\b|\b(AMS|AZ|LM|LT|LD|NCP|SPX|TLV|BL|REG|IL|CJT|MC33|UA)?1117|\bLM317|\bLM337|\b(L|LM|MC|UA|KA|NJM|AN|LM3)?78[LM]?\d\d(?!\d)|'
                            r'\b(L|LM|MC|UA|KA)?79[LM]?\d\d(?!\d)|\bLM29(3[1-9]|4\d)|\bAP21\d{2}|\bAP22\d{2}|\bAP7\d{3}|\bMCP17\d{2}|\bMCP18\d{2}|\bXC6[2456]\d{2}|\bXC670\d|\bRT90\d{2}|'
                            r'\bRT91\d{2}|\bTLV7(?!0[1-4][1-4](?!\d))\d{2,3}|\bTLV1117|\bTPS7\d{2}|\bTPS7A|\bLP59\d{2}|\bLP29\d{2}|\bLP38\d{2}|\bMIC5\d{3}|\bMIC29\d{3}|'
                            r'\bSPX\d{4}|\bHT7[0-9]{3}|\bME62\d{2}|\bLD39\d{3}|\bLD29\d{3}|\bLDL\d|\bLDLN|\bLDO\d{2}|\bL4931|'
                            r'\bNCP1[01]\d(?!\d)|\bNCP16\d(?!\d)|\bNCP7\d{2}|\bNCV(42\d\d|4949|59\d{3}|81\d\d|1117|33375)|\bMC33375|\bNCP177|\bNJM\d{4}|\bLT1129|\bLT1763|\bLT3042|\bLT1086|\bLT30(0[7-9]|[1-9]\d)|\bLT1(08[4-7]|175|185|52[19]|58[4-7]|76[1-4]|96[2-5])|\bADP1\d{2}(?!\d)|\bADP17\d{2}|\bADP7\d{3}|'
                            r'\bRT9078|\bSGM2\d{3}|\bTC1185|\bTC1262|\bTPL810|\bR5617|\bZLDO|\blinear regulator|\blow.?dropout|\bvoltage regulator')),
    ('opamp', rx(r'\bLM358|\bLM324|\bLM2904|\bLM6\d{3}|\bTL07\d|\bTL08\d|\bNE5532|\bNE5534|\bOPA\d{3,4}|\bMCP60\d{2}|\bMCP6\d{3}|\bMCP6N|'
                   r'\bLMV3\d{2}|\bLMV7\d{2}|\bAD8\d{2,3}|\bAD86\d{2}|\bADA4\d{3}|\bLT1\d{3}|\bLT6\d{3}|\bTLV9\d{3}|\bTLV2\d{3}|'
                   r'\bTSV\d{3}|\bGS32\d|\bGSV33\d|\bINA8\d{2}|\bINA12\d|\bTHS4\d{3}|\bECC83|\bop.?amp|\boperational amplifier|'
                   r'\binstrumentation amp|\bLM393|\bLM339|\bLMV331|\bTLV3\d{3}|\bTLV70[1-4][1-4](?!\d)|\bcomparator|\bAD8338|\bLT1794')),
    ('logic', rx(r'\b74[A-Z]+\d{2,6}|\b74\d{2,4}(?!\d)|\bSN74|\bCD40\d{2}|\bCD74|\bNC7[SZ]|\bHEF4\d{3}|\bMC14\d{3}|\bTC74|\bAiP74|\b4C\d{3}|\bTC7S|\bMAX809|'
                   r'\bAPX8\d{2}|\bTPS3\d{3}|\bSTM6\d{3}|\bMCP1[0-3]\d\b|\bsupervisor|\bDS1\d{3}|\bNE555|\bLM555|\bTLC555|\bICM7555')),
]

def switch_emitter(fn):
    """Explicit integrated switch emitter. Callers must still establish
    boost topology and a physical ground connection (a buck uses it as SW).
    See https://www.ti.com/lit/ds/symlink/mc34063a.pdf#page=3 .
    """
    return bool(re.fullmatch(r"SW(?:ITCH)?[\s_-]*E(?:MITTER)?", (fn or "").strip(), re.I))


# pin function patterns
PWR_PIN = rx(r'^(P?VIN\d*[A-Z]?|VIN_?\w*|VCC\w*|VDD\w*|AVDD\w*|DVDD\w*|IOVDD|PVDD\w*|VCCIO\w*|VCCINT|VCCAUX\w*|VCCA\w*|VCCB\w*|VBAT\w*|'
             r'VSYS|VBUS|VUSB|VS|VS\d|V\+|\+VS|VM|VMOT\w*|VBB|VPP|VDDQ\w*|VDDIO\w*|VDDA\w*|VREG_?IN|VSUP\w*|VCORE|VIO|V_?IO|'
             r'3V3|5V|1V8|1V2|VLED|VDRV|VAUX|VHV|VPWR|PWR|V_?IN|V_?CC|V_?DD|VLOGIC|VL|VCP)$')
GND_PIN = rx(r'^(P?GND\w*|AGND\w*|DGND\w*|SGND|VSS\w*|[A-Z]{1,2}VSS\w*|EP|EPAD|E?PAD|THERMAL\w*|TAB|GNDA|GNDD|0V|COM|V-|-VS|PAD\d?|'
             r'GND_?EP|EXP|SLUG|PGND\d*|GROUND|SUB)$')
SW_PIN = rx(r'^(SW\d?[A-Z]?|LX\d?|PH|PHASE\d?|SW_?\d|LX_?\d|L\d|SWA|SWB|SW[12]|L[12]|LXA|LXB|DRAIN|SH[ABC]?|VSW\d?|'
            r'V?LX_?SMPS|VLX\w*|\w*_LX\d?|LX_\w+|SW_(BUCK|BOOST|REG|DCDC)\w*|(BUCK|BOOST|DCDC|SMPS|REG)\d?_?(SW|LX)\d?|SMPS_?(SW|LX))$')
OUT_PIN = rx(r'^(V?OUT\d?|P?VOUT\d?|VO|OUTPUT|VREG(_?OUT)?|V_?OUT|LDO_?OUT|VOUT_?\w*|VREG_VOUT|OUT[12]?|V[A-Z0-9]+_OUT|[+-]V?O(UT)?\d?|V?O(UT)?[+-]|'
             r'[+-]VOUT\w*|VOUT[+-]\w*|V[+-]OUT)$')
IN_PIN = rx(r'^(P?VIN\d?|VI|VCC|VDD|IN|VS|VBAT|PVDD|AVIN|VSUP|VSYS|V\+|INPUT|VIN_\w+|[+-]VIN|VIN[+-]|[+-]?V_?IN)$')
FB_PIN = rx(r'^(V?FB\d?|FB[+-]?|ADJ|ADJ/GND|VSENSE|VOS|FBK|FB_?\w*|SENSE)$')
SUPPLY_PIN = rx(r'^(P?VIN\d*|AVIN|VBAT\w*|VDD\w*|VCC\w*|[A-Z]{1,2}VDD\w*|[A-Z]{1,2}VCC\w*|AVDD\w*|DVDD\w*|IOVDD|PVDD\w*|VBUS|VSYS|VDDIO\w*|VDDA\w*|VCCIO\w*|VREG_?IN|REGIN|'
                 r'VSUP\w*|VMOT\w*|VM|VBB|VCORE|VCCINT|VCCAUX\w*)$')
BOOT_PIN = rx(r'^(BST\d?|BOOT\d?|CB|BS|CBOOT|VBST|BOOTSTRAP|HB|BTST|C_?BOOT|VB|VBS|VBOOT|BST_?[A-D12])$')
# charge-pump pins of bridge drivers and gate drivers: flying caps (CPH/CPL, CP1/CP2) and storage (VCP)
CP_PIN = rx(r'^(CP[HL]\d?|CP\d?[+-]?|CP[OI]|CP_?OUT|CP_?IN|C[12][PNHL+-]|CPP|CPN|VCP\w*|CFLY\w*|FLY\w*|VGH)$')
EN_PIN = rx(r'^(EN\w*|SHDN\w*|ON|ON/OFF|CE|RUN|INH|STBY|SLEEP|nSLEEP|CTRL)$')
XTAL_PIN = rx(r'(XTAL|XIN|XOUT|X_?IN|X_?OUT|^XI$|^XO$|^X[12]$|OSC_?IN|OSC_?OUT|OSC\d?_?(IN|OUT)|OSCI|OSCO|OSC32|HSE|LSE|CLKIN|CLK_?IN|'
             r'XTAL[12PN]|XC[12]$|^XT[12]$|EXTAL|^XA$|^XB$|RTC_?X|32K_?X)')
# PH0/PH1/PC14/PC15 are STM32 GPIO names that double as oscillator pins: a clock only with a crystal on the net
RF_PIN = rx(r'(^|[^A-Z])(RF|ANT\d?|RFIO|RF_?IO|LNA_?IN|PA_?OUT|RF_?IN|RF_?OUT|RFP|RFN|RF[+-]|ANTENNA|TX_?RF|RX_?RF|RF\d)($|[^A-Z])')
RESET_PIN = rx(r'^(N?RST\w*|RESET\w*|N?RESET|MCLR\w*|RUN|POR|CHIP_?EN|CHIP_?PU|EN|XRES|SRST|RSTN|RST_?N|RESETB|RESET_?N)$')
BOOTSEL_PIN = rx(r'^(BOOT\d?|BOOTSEL|BOOT_?\d|BOOT_?MODE\w*|MODE\d?|IO0|GPIO0|PROG|FLASH_?MODE|BOOTSTRAP\w*|STRAP\w*)$')
ANALOG_PIN = rx(r'^(A?IN\d*[+-]?|[+-]IN\w*|IN[+-]\w*|INP\w*|INN\w*|AIN\w*|ADC\w*|AN\d+|VREF\w*|REF\w*|REFIN\w*|REFOUT|FB\w*|COMP\w*|SENSE\w*|'
                 r'ISNS\w*|IS[+-]|CS[+-]|CSP|CSN|SNS\w*|SRP|SRN|IMON|VMON|TS|NTC|THERM\w*|VCM|BIAS|MIC\w*|LINE\w*|AUX\w*|XADC\w*|'
                 r'VP|VN|VIN[+-]|V[+-]IN|SENSEP|SENSEN|-|\+|-IN\w*|\+IN\w*|IN[AB][+-]|[+-]IN[AB])$')
OPAMP_IN_PIN = rx(r'^([+-]|IN[+-]|[+-]IN|[+-]IN[A-D]?|IN[A-D]?[+-]|IN[A-D]?_?[PN]|[+-]IN_?[A-D]|V[+-]IN|INP|INN|NON-?INV\w*|INV\w*|IN_?[PN]\d?)$')

# the names that say what a pin is: a record's name that is none of these leaves the pin to the rules for unnamed pins (unnamed)
READ_PINS = (PWR_PIN, GND_PIN, SW_PIN, OUT_PIN, IN_PIN, FB_PIN, SUPPLY_PIN, BOOT_PIN, CP_PIN, EN_PIN)
# the pins that set or tell what a converter does, by the words of their names (SS/TR, RT/CLK, COMP1): none carries its power, so a
# record that calls a pin so has said what it is
CONTROL_WORD = rx(r'^N?(P(WR)?_?G(OO)?D?\d?|PG_\w+|PWRGD|POK|MODE|M|SYNCH?(IN|OUT)?\d?|SYNC_?OUT|SS\d?|C?SS|SST|TR|TRK|TRACK|DELAY|DLY|RT\d?|RON|TON|TOFF|CT|CF|RC|RTCT|ROSC|R?FMIN|'
                  r'OSC|CLK|CLKOUT|FSW|FREQ|FS|FSET|FSEL|RF|FPWM|PWM|PFM|SKIP|PS|PSM|HYS|DEMB|RAMP|SLOPE|I?COMP\w?|COMP\d|VC|ITH|EAO|EAI|EANI|INV|REF|V_?REF\w*|BGREF|BG|'
                  r'R?ILIM\w*|I?LIM(IT)?|OCSET|TRIP|RCL|CLS|CL|IPK|V?I?SET\d?|RSET|IADJ|IREF|ICHG|IMON|IS|ISENSE?|ISNS[+-]?|CS[PNG]?\d?|CSS|ZCD|UV|OV|UVLO|OVP|OVLO|LINEUV|LINE|RES|'
                  r'RESET|RST|FAULT|FLT|STAT\d?|LBI|LBO|DIM|SD|DIS|SLEEP|VSEL\d?|SEL\d?|CFG\d?|ADDR?|SDA|SCL|TS|TTC|TMR|LV|TEST|NC|DNC|N\.C\.|UNSPECIFIED|CTRL|CTL|CONTROL|VCONTROL|'
                  r'PROG|TEMP|THERM|NTC|DITH|TSET|DTC?|RTD|RSLOPE|RFREQ|VERR|IBAT|'
                  r'(UG|LG|G|H|L|HI|LO)DRV|DRV[HL]\d?)$')
# the pin of a converter's internal supply, by the names that records give it (REGN of a BQ24xxx, VREG5 of a TPS51xxx, BP of a TinySwitch): it has a
# capacitor and may feed other parts, but is not the output that the converter delivers to
INTERNAL_SUPPLY = rx(r'^(REGN|VREG[35]|V?BIAS|BP[SP]?\d*|BYP|V7V)$')

GND_NET = rx(r'(^|[^A-Z])(A|D|P|S|C|E)?GND|^VSS|^0V$|^GND|GND$|GROUND')
GND_ANY = rx(r'GND|VSS|EARTH|CHASSIS|GROUND')
NEG_PWR_NET = rx(r'(^|[^A-Z])(BAT\w?|BATT\w*|PACK|CELL|PWR|POWER|DC|MAINS|CHG|SUPPLY|LOAD|B|P)\s*_?\s*(-|NEG|MINUS)$|^-$')
CHASSIS_NET = rx(r'EARTH|CHASSIS|SHIELD|^PE$|^FG$|^CGND|^SGND$|CASE|^SH$|SHLD|FRAME|^GNDCHASSIS|CHASSIS_?GND|^EGND')
PWR_NET = rx(r'^(\+?\d+(\.\d+)?V\d*\w*|\+[A-Z0-9_.]+|V(CC|DD|BUS|IN|SYS|BAT|MOT|M|PP|REG|CORE|CAP|S|IO|LOGIC|AUX|LED|DRV|SUP)\w*|'
             r'[AD]V(DD|CC)\w*|P\d+V\d*\w*|\d+V\d+\w*|[0-9]+V[0-9]*_?\w*|-\d+(\.\d+)?V\w*|V_?\d+V\d*|VDD_?\w+|VCC_?\w+|'
             r'BATT?\+?|VBATT?\w*|PWR\w*|POWER\w*|SUPPLY\w*|RAW|VUSB\w*|USB_?5V|USB_?VBUS|VIN_?\w*|VOUT\w*|V_\w+|\w+_(3V3|5V|1V8|12V|24V|3V|VCC|VDD))$')
# a rail name only by its voltage suffix ('MOTOR_12V', but also level-shifted logic 'SCK_3V', 'LCD_DATA1_5V'):
# no name evidence when the base is a signal or interface name, weaker evidence at a logic level
# (a supply suffix 'USB_VCC', 'CAN_VCC' and a supply word in the base 'VDA_USB_3V3' stay rail names)
PWR_SUFFIX = rx(r'^(\w+)_(3V3|5V|1V8|12V|24V|3V)$')
LOGIC_SUFFIX = rx(r'_(3V3|5V|1V8|3V)$')
SUPPLY_TOKEN = rx(r'(^|_)(V(DD|CC|DA|IO|BUS|BATT?|SYS|IN|OUT|REG|CORE|PP|A|D)\w*|PWR|POWER|SUPPLY|BATT?\w*)(_|$)')
PWR_NET_BASE = rx(PWR_NET.pattern.replace(r'|\w+_(3V3|5V|1V8|12V|24V|3V|VCC|VDD))$', r')$'))
PWR_WEAK = rx(r'VOUT|VDD|VCC|VBUS|VBAT|VIN|PWR|SUPPLY|BATT|\bV\d|^P\d+V\d*|VSYS|VMOT|VLED|RAIL|VREG')
CTRL_NET = rx(r'(^|[^A-Z])(FB|VFB|BOOT|BST|BS|EN|ENABLE|COMP|SS|PG|PGOOD|ILIM|RT|CT|TRK|SENSE|SNS|ISNS|CS|XTAL|XI|XO|OSC|RST|RESET|NRST|'
              r'ADC|AIN|SDA|SCL|TXD?|RXD?|LED|GATE|HO|LO|PWM|SIG|DATA|CLK|INT|IRQ|MISO|MOSI|SCK|CSN?|USB|D[PMN+-]|CC\d?|SBU\d?|'
              r'STAT|CHG|FAULT|ALERT|SDO|SDI|DIN|DOUT|DET|MON|MODE|SEL|CTRL|SET|ADJ|TS|NTC|ON|OFF|SW\d|BTN|KEY|ROW|COL|GPIO|IO\d+|'
              r'PA\d|PB\d|PC\d|PD\d|P\d_\d|SPI|I2C|UART|CAN|HS|LS)([^A-Z]|$)')

# net-name interfaces: (interface, speed, regex on the short name)
IFACE = [
    ('usb3', 'gbps', rx(r'USB3|(^|[^A-Z])SS_?(TX|RX)|^TX[12][+-PN]|^RX[12][+-PN]|USB_?SS')),
    ('usb2', 'hs', rx(r'USB.*(D[PMN+-]|DP|DM|DN|_P$|_N$|D\+|D-)|^D[+-]$|^USB_?D?[PMN+-]$|^(USB)?D[PMN]\d?$|^U?D[PM]$|^USB\d?_?[PN]$|^D_?[PN]$|'
                      r'HSIC|ULPI|^USB_?DATA[+-]')),
    ('pcie', 'gbps', rx(r'PCIE|PCI_?E|(^|[^A-Z])(PE[TR][PN]\d|PE_?[TR]X|PERST|CLKREQ)')),
    ('sata', 'gbps', rx(r'SATA')),
    ('hdmi', 'gbps', rx(r'HDMI|TMDS|(^|[^A-Z])(DDC|CEC|HPD)')),
    ('displayport', 'gbps', rx(r'^DP_?(AUX|ML|LANE)|DISPLAYPORT|(^|[^A-Z])EDP([^A-Z]|$)')),
    ('mipi', 'gbps', rx(r'MIPI|(^|[^A-Z])(CSI|DSI)\d*([^A-Z]|$)')),
    ('lvds', 'gbps', rx(r'LVDS|^LV_')),
    ('serdes', 'gbps', rx(r'SFP|(^|[^A-Z])MGT|^GT[PXHY]|SERDES|(^|[^A-Z])[TR]X_?[PN]\d?$|SGMII|XAUI|(^|[^A-Z])XFI|GTREF')),
    ('ethernet_mdi', 'hs', rx(r'MDI|TRD\d?_?[PN+-]|TRX\d?_?[PN+-]|ETH.*(TX|RX|TD|RD)\w*[PN+-]$|^TD_?[PN+-]$|^RD_?[PN+-]$|ETH_?(TX|RX)[+-]|'
                              r'^(TX|RX)[+-]$|MDI\.|^TPI|^TPO')),
    ('rgmii', 'hs', rx(r'RGMII|RMII|^MII|GMII|^E?TXD\d|^E?RXD\d|TX_?EN$|RX_?DV|CRS_?DV|TX_?CLK|RX_?CLK|ETH_?REF_?CLK|RX_?ER|TX_?ER|'
                       r'^ETH_?(TXD|RXD)|ETH_?(TX|RX)_?(EN|DV|CLK)')),
    ('mdio', 'ls', rx(r'MDIO|^MDC$|_MDC$')),
    # tokens anchored at a word edge: unanchored, CAS/CKE/ODT/RAS/_A1/DDR matched CASE_TEMP, PLL_LOCKED, PODT, PHRASE, LED_A1, ADDR0
    ('ddr', 'gbps', rx(r'(^|[^A-Z])(LP)?DDR|DQS|(^|_)DQ\d|DQM|^DM\d|_DM\d$|SDRAM|^MA\d{1,2}$|(^|_)BA\d$|(^|_)N?(RAS|CAS)(_?N|_?B|#)?$|'
                     r'(^|_)(ODT|CKE)\d?(_|$)|^CK_?[PN]|DRAM|HYPERBUS|HYPERRAM|^HB_')),
    ('emmc_sd', 'medium', rx(r'SDIO|SDMMC|EMMC|MMC|SD_?(CMD|CLK|DAT|D\d)|SDC\d?_?(CMD|CLK|D\d)|^SD_|_SD_?(CMD|CLK|D\d)|^DAT[0-7]$|^CMD$')),
    ('qspi', 'medium', rx(r'QSPI|OSPI|OCTOSPI|QIO\d|QSPI_?SD|FLASH_?(IO|D)\d|^IO[0-3]$|_SIO\d|QSPI_?S?CLK|QSPI_?SS|OSPI_?')),
    ('spi', 'medium', rx(r'SPI|MOSI|MISO|^SCK|_SCK|SCLK|^SDO$|^SDI$|COPI|CIPO|^SDA$(?!)')),
    ('i2s', 'medium', rx(r'I2S|BCLK|LRCLK|LRCK|^WS$|MCLK|^SDOUT|^SDIN|^DOUT$|^DIN$|PDM|^ASDO|^DSDI')),
    ('can', 'ls', rx(r'^CAN_?[HL]$|CANH|CANL|CAN_?[+-]$|CAN\d?_[HL]$|CAN.*[_.](H|L|DP|DN|P|N)$|CAN\.[HL]')),
    ('rs485', 'ls', rx(r'RS-?485|485_?[AB]|RS485_?[AB+-]|^RS_?[AB]$|MODBUS|DMX')),
    ('i2c', 'ls', rx(r'SDA|SCL|I2C|IIC|TWI|I3C')),
    ('uart', 'ls', rx(r'UART|USART|TXD|RXD|^TX\d?$|^RX\d?$|RTS|CTS|_TX$|_RX$|^TX_|^RX_|SERIAL|CONSOLE')),
    ('debug', 'ls', rx(r'JTAG|^TCK|_TCK|^TMS|_TMS|^TDI|_TDI|^TDO|_TDO|TRST|SWD|SWCLK|SWDIO|^SWO|_SWO|UPDI|^PDI|^ICSP|^PGC|^PGD|^DEBUG|^SPY')),
    ('video', 'medium', rx(r'VGA|HSYNC|VSYNC|CVBS|LUMA|CHROMA|^PAL$|^NTSC$|COMPOSITE|^Y_?IN|^C_?IN|VIDEO')),
]
I2C_NAME = rx(r'I2C|IIC|TWI|SMBUS|PMBUS|I3C')
# the slow sideband of a fast interface: hot-plug, CEC, DDC, PCIe reset and clock request, enables, resets,
# power-downs, SFP status, Type-C CC/SBU. 'HDMI_HPD' is HDMI, but it is not a gigabit line
# (docs/topics/llm/net-role-classification.md: "is this net fast?" is not a keyword question)
SIDEBAND = rx(r'(^|[^A-Z])(HPD|CEC|DDC\w*|PERST\w*|CLKREQ\w*|WAKE\w*|PRSNT\w*|LOS|MOD_?ABS|MOD_?DEF\d?|TX_?FAULT|TX_?DIS(ABLE)?|RS[01]|'
              r'N?EN|ENABLE|N?RST|RESET\w*|N?RESET|PWDN|PDN|PWR_?DN|SHDN|STBY|N?INT|IRQ|ALERT|SMB\w*|CC\d?|SBU\d?|ID|DET|LED\w*|'
              r'PG|PGOOD|VREF\w*|VTT\w*|ZQ\d?|W_?DISABLE\w*)(_?N|_?B|#)?\d*([^A-Z0-9]|$)')


HDMI_AUDIO = rx(r'(^|[^A-Z])(I2S|SPDIF|S?DOUT|S?DIN|BCLK|LRCL?K|MCLK|WS)\d*([^A-Z]|$)')
# the card-detect and write-protect switches of an SD socket; DAT3 doubles as card detect ('SD_DAT3/CD') and is data
CARD_SENSE = rx(r'^(?!.*D(ATA?)?3).*(^|[^A-Z])N?(CD|WP|CARD_?DET\w*|DETECT)(_?N|_?B|#)?([^A-Z0-9]|$)')


def name_iface(s: str, skip=()) -> tuple[str | None, str | None]:
    """(interface, speed) from a net name: the first IFACE row that matches, except that an I2C word wins
    (an 'I2C1_SCLK' is a two-wire bus, not SPI), and a sideband word makes a fast interface's net low speed
    ('HDMI_HPD', 'PCIE_PERST', 'CSI_EN' -> speed 'ls')."""
    if 'i2c' not in skip and I2C_NAME.search(s):
        return 'i2c', 'ls'
    for name_, sp, r in IFACE:
        if name_ not in skip and r.search(s):
            if name_ == 'hdmi' and HDMI_AUDIO.search(s):
                return 'i2s', 'medium'         # an I2S bus into an HDMI transmitter, not a TMDS lane
            slow = SIDEBAND.search(s) or (name_ == 'emmc_sd' and CARD_SENSE.search(s))
            return name_, ('ls' if sp != 'ls' and slow else sp)
    return None, None


CLOCK_NET = rx(r'CLK|CLOCK|XTAL|^XIN|^XOUT|^XI$|^XO$|^X[12]$|OSC|^HSE|^LSE|REFCLK|MCLK|BCLK|SCK|SCLK|^CK_?[PN]?$|_CK$|^CK\d|32K|RTC_?X|'
              r'^EXTAL|^XTAL')
ANALOG_NET = rx(r'(^|[^A-Z])(ADC|AIN|AN\d+|ANA|ANALOG|VREF|REF(IN|OUT|P|N)?|SENSE|SNS|KELVIN|ISENSE|ISNS|IMON|VSENSE|VMON|FB|VFB|COMP|'
               r'AUDIO|MIC|LINE_?(IN|OUT)?|HP_?[LR]|HPL|HPR|HPCOM|IN[+-]|INP|INN|AINP|AINN|THERM|NTC|RTD|TC[+-]?|TEMP|BRIDGE|STRAIN|LOADCELL|'
               r'PIEZO|PHOTO|TIA|VCM|BIAS|ECG|EEG|EMG|XADC|CV|SIGNAL_?IN|PREAMP|GAIN|VOL|POT|DRY|WET|MIX|AUDIO|SPDIF|SENS|SENSOR|LDR|'
               r'CURR|CURRENT|SHUNT|VBAT_?SENSE|VBAT_?ADC|VDIV|DIV|ISET|IREF|IPROG|RSET)([^A-Z]|$)')
# current-setting pins of converters and chargers (a resistor sets a current; LTC4054 PROG also monitors it)
PROG_PIN = rx(r'^(R?PROG|ISET\d?|IREF|RSET|R?ILIM\w*|RISET|IMON|ICHG|ISET_?\w+)$')
PROG_SUBS = ('charger', 'regulator_linear', 'regulator_switching', 'regulator_module', 'pmic', 'load_switch')
# a control or bus suffix on an analog word names a digital line about the analog thing (TEMP_ALERT, MIC_EN, NTC_EN,
# SENSE_ENABLE, TEMP_SCL, an ADC's ADC_CS / ADC_DRDY / ADC_DAT, AUDIO_MUTE), as CTRL_SUFFIX does for rails
ANALOG_CTRL_SUFFIX = rx(r'[_-](N?EN|ENABLE|ALERT|DET|SEL|N?INT|IRQ|N?PG|PGOOD|PWRGD|FAULT|FLT|STAT|STATUS|CTRL|CTL|BTN|SCL|SDA|N?RST|RESET|'
                        r'TRIG|N?CS|DRDY|RDY|BUSY|SYNC|CONVST|DAT|DATA|DIN|DOUT|MISO|MOSI|MUTE|BYPASS|STBY|STANDBY|SHDN|SD|PWDN|PDN)'
                        r'\d?(_?N|_?B)?$')
RF_NET = rx(r'(^|[^A-Z])(RF|ANT|ANTENNA|RFIN|RFOUT|RF_?IN|RF_?OUT|LNA|PA_?OUT|2G4|GNSS|GPS|LORA|SUBGHZ|915|868|433|BLE_?ANT|WIFI_?ANT|'
            r'RFIO|U\.?FL|SMA|COAX|50R|50OHM)([^A-Z]|$)')
RESET_NET = rx(r'(^|[^A-Z])(N?RST|RESET|N?RESET|MCLR|POR|CHIP_?EN|CHIP_?PU|SRST|TRST|RST_?N|RESETN|RESETB|XRES|RUN)([^A-Z0-9]|$)')
BOOT_NET = rx(r'(^|[^A-Z])(BOOT\d?|BOOTSEL|BOOT_?MODE|BOOT_?\d|USB_?BOOT|FLASH_?MODE|PROG_?MODE|STRAP)([^A-Z]|$)')

# designer net classes are explicit intent, the first evidence layer (docs/topics/llm/net-role-classification.md): a class
# that names a role is STRONG and can establish it alone; classes that name only a width, a level or a medium-speed bus
# ('BOLD', '8.4V', 'QSPI') stay MODERATE corroboration
RAIL_CLASS = rx(r'POWER|PWR|VCC|VDD|\dV|BIGPOWER|HIPOWER|SUPPLY|VBUS|VIN|VOUT|BOLD|RAIL|HV\b|\bV\d|POWER_\d|AMP')
RAIL_CLASS_EXPLICIT = rx(r'POWER|PWR|VCC|VDD|SUPPLY|VBUS|VIN|VOUT|RAIL')
GND_CLASS = rx(r'GND|GROUND|VSS|EARTH')
HS_CLASS = rx(r'DIFF|(^|[^0-9])(85|90|100)_?(R|OHMS?)([^A-Z]|$)|HIGH_?SPEED|(^|[^A-Z])HS([^A-Z]|$)|IMPEDANCE|USB|LVDS|PCIE|HDMI|TMDS|'
              r'(^|[^A])DDR|DRAM|MGT|SERDES|MIPI')
HS_CLASS_ANY = rx(r'DIFF|ZDIFF|USB|LVDS|PCIE|MDI|HDMI|DDR|DRAM|SDRAM|RGMII|MGT|OCTOSPI|QSPI|SDIO|HS')


def _class_overrides(evs: list) -> list:
    """Name-layer and pin-count evidence against a role that the designer's net class states: kept for the record at
    weight 0, since names rank below explicit intent (docs/topics/llm/net-role-classification.md)."""
    return [ev(e.kind, e.fact + ' (outranked by the net class)', 0.0) if e.weight < 0 and e.kind in ('name', 'count') else e
            for e in evs]


POLARITY = {'P': 'N', 'N': 'P', '+': '-', '-': '+', 'M': 'P', 'H': 'L', 'L': 'H', 'T': 'C', 'C': 'T', 'A': 'B', 'B': 'A'}
COMPLEMENTS = (('P', 'N'), ('P', 'M'), ('+', '-'), ('H', 'L'), ('T', 'C'), ('A', 'B'))   # (positive, negative)

# interface -> (Zdiff ohm, window low, window high). Where the cited doc gives vendor windows that conflict, the window is
# their intersection, or the doc's default when they do not intersect; the alternatives and any conflict are listed in
# ZDIFF_SRC, which is the brief's `basis` (docs/topics/rules/rule-pack-format.md: conflicts recorded, not silently resolved)
def _pct(z, tol):
    return (z, round(z * (1 - tol), 2), round(z * (1 + tol), 2))


ZDIFF = {'usb2': _pct(90.0, 0.15), 'usb3': _pct(90.0, 0.15), 'ethernet_mdi': _pct(100.0, 0.10), 'hdmi': (100.0, 90.0, 110.0),
         'lvds': _pct(100.0, 0.10), 'mipi': (92.5, 85.0, 100.0), 'pcie': _pct(85.0, 0.15), 'sata': _pct(100.0, 0.15),
         'serdes': _pct(100.0, 0.10), 'ddr': _pct(100.0, 0.05), 'displayport': _pct(100.0, 0.10), 'can': _pct(120.0, 0.10),
         'rs485': _pct(120.0, 0.10), 'clock': _pct(100.0, 0.10)}
ZDIFF_SRC = {'usb2': 'docs/topics/rules/interfaces/usb2.md (TI SLLA414A: 90 ohm +-15%)',
             'usb3': 'docs/topics/rules/interfaces/usb3-usb4-typec.md: default 90 ohm +-15% (SLLA414A, TUSB9261, TUSB1046, SLLU149E). '
                     'Vendor windows conflict (AM65xx 95 +-5% vs Microchip AN26.2 85 +-5 do not intersect), so the default is '
                     'kept; alternatives: AM57xx 83.7-96.3, AM65xx 95 +-5%, Microchip 85 +-5, Qualcomm 70-100 ohm. Pick by PHY vendor',
             'ethernet_mdi': 'docs/topics/rules/interfaces/ethernet.md (TI SNLA387: 100 ohm +-10%; Pulse +-15% is looser)',
             'hdmi': 'docs/topics/rules/interfaces/hdmi-dp.md: intersection of SLLA414A 100 ohm +-15% and TI AM57xx 90-110 ohm; '
                     'Intel 100 +-10% [S] agrees',
             'displayport': 'docs/topics/rules/interfaces/hdmi-dp.md (SLLA414A: 100 ohm +-10%)',
             'lvds': 'TIA/EIA-644 100 ohm termination [I]',
             'mipi': 'docs/topics/rules/interfaces/mipi.md: intersection of Qualcomm 70-100 ohm and TI AM62x 85-115 ohm; '
                     'value is its centre',
             'pcie': 'docs/topics/rules/interfaces/pcie.md (85 ohm CEM add-in)', 'sata': 'docs/topics/rules/interfaces/sata-ufs-sd.md',
             'serdes': 'generic 100 ohm differential [I]',
             'ddr': 'docs/topics/rules/interfaces/ddr.md (TI SPRABI1D: 100 ohm +-5% on DQS and CK pairs)',
             'can': 'docs/topics/rules/interfaces/can-rs485.md (120 ohm cable)', 'rs485': 'docs/topics/rules/interfaces/can-rs485.md (120 ohm cable)',
             'clock': 'differential clock, 100 ohm [I]'}


# =============================================================================== result types
@dataclass
class PartRole:
    ref: str
    kind: str
    subtype: str | None
    role: str
    confidence: float
    evidence: list
    kind_confidence: float = 0.0
    attrs: dict = field(default_factory=dict)
    told: str = ''                                # what a stated part number changed of its kind, or left to the board (identified)

    @property
    def is_passive2(self) -> bool:
        return self.kind in ('resistor', 'capacitor', 'inductor', 'ferrite')


@dataclass
class NetRole:
    net: str
    role: str
    subrole: str | None
    confidence: float
    evidence: list
    tags: dict = field(default_factory=dict)     # other roles this net also plays: role -> confidence
    attrs: dict = field(default_factory=dict)    # volts Belief, interface, speed, pair, ...


@dataclass
class DiffPair:
    p: str
    n: str
    interface: str
    speed: str
    confidence: float
    evidence: list
    channel: str = ''
    kicad_pair: bool = True          # KiCad's own suffix rule pairs these names (DRC_ENGINE::MatchDpSuffix)
    rename: dict | None = None       # {p: new name, n: new name} that KiCad would pair, when it does not


@dataclass
class Roles:
    nl: Netlist
    parts: dict = field(default_factory=dict)     # ref -> PartRole
    nets: dict = field(default_factory=dict)      # net -> NetRole
    grounds: list = field(default_factory=list)   # ground nets, primary first
    gnd: str | None = None                        # primary ground
    rails: dict = field(default_factory=dict)     # net -> NetRole (role 'rail')
    pairs: list = field(default_factory=list)     # DiffPair
    switch_nodes: dict = field(default_factory=dict)   # net -> dict(kind, parts, evidence)
    caps_to: dict = field(default_factory=dict)   # net -> [(cap ref, gnd net)]
    log: list = field(default_factory=list)

    def kind(self, ref) -> str:
        r = self.parts.get(ref)
        return r.kind if r else 'unknown'

    def sem(self, p) -> str | None:
        """Pin semantics ('ground', 'supply', 'supply_out', 'analog', 'signal' or None), cached; see pin_sem."""
        c = self.__dict__.setdefault('_sem', {})
        k = (p.ref, p.number, p.net)
        if k not in c:
            c[k] = pin_sem(self, p)
        return c[k]

    def is_ground(self, net) -> bool:
        return net in self._gset

    def is_rail(self, net) -> bool:
        return net in self.rails

    @property
    def _gset(self):
        return set(self.grounds)


# =============================================================================== helpers
# radios and GNSS receivers by part number, value, library or footprint name (a part that transmits or receives
# over the air: the board's EMI priority, intent-driven-objectives.md "standing priorities"); first match wins
RADIO_RULES = [
    ('gnss', rx(r'\bNEO-?[5-9M]\w*|\bMAX-?M\d|\bMAX-[678]|\bZOE-?M\d|\b[SC]AM-?M\d|\bu-?blox.?(M8|M9|M10|NEO|MAX)|\bL(26|76|80|86|89)\b|'
                r'\bLC76|\bLC86|\bMT333\d|\bATGM33\d|\bORG14\d\d|\bSIM(28|33|68)\w*|\bA2235|\bFGPMMOPA|\bPA6[CH]|\bVenus6\d\d|'
                r'\bTESEO|\bSL869|\bGNSS|\bGPS(?!IO|DO)')),
    ('cellular', rx(r'\bSIM(800|808|868|900|7\d{3}|5\d{3})\w*|\bQuectel|\bBG9[56]|\bEG9[15]|\bEC2[015]\b|\bM95\b|\bUC20|\bSARA-|'
                    r'\bLARA-|\bTOBY-|\bnRF91|\bLTE.?(M|CAT)')),
    ('subghz', rx(r'\bSX12\d\d|\bSX127\d|\bSX126\d|\bLR11\d\d|\bRFM[69]\d|\bCC1101|\bCC11\d\d|\bCC12\d\d|\bSi44\d\d|\bLoRa|'
                  r'\bRAK\d{4}|\bE(22|32)-|\bRN2[49]03|\bnRF24|\bAT86RF|\bXBEE|\bXB24|\bA7105|\bSC14CVMDECT|\bDECT\b|\bRFX\d{4}')),
    ('wifi_bt', rx(r'\bESP32(?!-P4)|\bESP8266|\bESP-\d\d|\bESP-WROOM|\bWROOM|\bWROVER|\bnRF5[1-4]|\bCC2[56]\d\d|\bCC13\d\d|'
                   r'\bCC2[45]\d\d|\bEFR32|\bBGM\d|\bMGM\d|\bBL6\d\d|\bBL54L|\bHC-0[56]|\bRN4[0-9]\d\d|\bBM7\d|\bCYW43|\bATWINC|'
                   r'\bWINC15|\bRTL87\d\d|\bW600|\bPico.?W\b|\bDA1458\d|\bNORA-|\bANNA-|\bBLE\b|\bBluetooth|\bWi-?Fi\b|\bSTM32WB|\bSTM32WL')),
]
RADIO_SUB = ('rf',)       # an IC subtype that is a radio whatever its part number (haslam.circuit.roles IC_RULES)


def radio_kind(text: str, kind: str | None = None, subtype: str | None = None) -> str | None:
    """'gnss', 'cellular', 'subghz', 'wifi_bt' or 'rf' for a radio or GNSS part (its value, library and footprint
    text), else None. Only active parts (ICs and modules) count: an antenna or an RF connector is the radio's
    load, not a radio."""
    if kind not in ('ic', 'module', 'unknown', None):
        return None
    for k, pat in RADIO_RULES:
        if pat.search(text or ''):
            return k
    return 'rf' if subtype in RADIO_SUB else None


def _text(part: Part) -> str:
    return part.text()


def _ic_subtype(part: Part) -> tuple[str | None, str]:
    sub, m, _ = ic_subtype(part)
    return sub, m


# The smallest package each IC subtype comes in, from the vendors' datasheets: a part with fewer pads cannot be
# one, whatever its part number reads as. Only subtypes whose floor a datasheet states are listed.
SUBTYPE_MIN_PADS = {
    'fpga': (16, 'the smallest FPGA package is 16 balls (Lattice iCE40 UltraLite UWG16, DS1050); PLDs have 20 pins (GAL16V8)'),
    'mcu': (6, 'the smallest MCU package is 6 pins (Microchip ATtiny4/5/9/10 and PIC10F200, SOT-23-6)'),
}
# Subtypes that need signal pins (a logic, bus, clock or data interface): a part whose named pins are only supply
# in, supply out, ground, enable and feedback (a three-terminal regulator's pin set) is none of them. Analog subtypes
# are not listed: a temperature or Hall sensor (LM35, MCP9700, A1301) and a reference have exactly +VS, VOUT and GND.
SIGNAL_SUBS = ('fpga', 'mcu', 'memory', 'phy', 'interface', 'rf', 'usb_pd', 'battery_monitor', 'adc_dac', 'logic',
               'audio_amp', 'motor_driver', 'gate_driver')
REG_PIN_SET_EXTRA = re.compile(r'^(NC|N\.?C\.?|DNC|BYP(ASS)?|NR|NR/SS|SS|PG|PGOOD|TAB|EP|PAD|~)$', re.I)


def regulator_pin_set(part: Part) -> bool:
    """A supply input typed power_in, a supply output typed power_out, ground, and otherwise only enable, feedback
    or regulator accessory pins (bypass, soft start, power good, no-connect): the pin set of a regulator or a load
    switch, not of a part with signal pins. The pin types are required: names alone do not tell a regulator's
    IN/OUT from a logic gate's (SN74LVC1G14: IN, OUT, VCC, GND) or a gate driver's (TC4428: IN, OUT, VDD, GND)."""
    pins = [p for p in part.pins if p.fn]
    if not pins or len(part.active_pins()) > 8:
        return False
    has_in = any(IN_PIN.match(p.fn) and p.ptype == 'power_in' for p in pins)
    has_out = any(OUT_PIN.match(p.fn) and p.ptype == 'power_out' for p in pins)
    has_g = any(GND_PIN.match(p.fn) for p in pins)
    ok = all(GND_PIN.match(p.fn) or EN_PIN.match(p.fn) or FB_PIN.match(p.fn) or REG_PIN_SET_EXTRA.match(p.fn) or
             (IN_PIN.match(p.fn) and p.ptype in ('power_in', 'passive', '')) or (OUT_PIN.match(p.fn) and p.ptype == 'power_out')
             for p in pins)
    return has_in and has_out and has_g and ok


PACKAGE_PINS = re.compile(r'(?:^|[:_ -])(?:SOT-?23|SOT-?323|SOT-?523|SC-?70|SOT-?89|SOT-?223|TO-?92|TO-?220|TO-?252|TO-?263|DPAK|D2PAK|'
                          r'MLF|SOIC|SOP|SSOP|TSSOP|MSOP|VSSOP|QFN|DFN|VQFN|WQFN|UQFN|SON|WSON|VSON|LQFP|TQFP|QFP|PQFP|BGA|LGA|'
                          r'DIP|PDIP|PLCC|WLCSP|CSP|TSOT-?23|SC-?74)(?:[-_]?(\d{1,4}))?(?=$|[-_ x.:])', re.I)
# the pin count of a package named without one (its JEDEC outline): SOT-23 and SOT-89 have 3 leads, SOT-223 and
# DPAK/D2PAK 3 leads and a tab, TO-92 3 leads
PACKAGE_DEFAULT_PINS = {'SOT23': 3, 'SOT323': 3, 'SOT523': 3, 'SC70': 3, 'SOT89': 3, 'SOT223': 4, 'TO92': 3, 'TO220': 3,
                        'TO252': 3, 'TO263': 3, 'DPAK': 3, 'D2PAK': 3, 'TSOT23': 3}


def package_pins(part: Part) -> int:
    """The part's pin count: its pads, or the count its footprint name states ('QFN-48', 'SOT-23-5', 'TQFP-144')
    when that is larger (a test fixture or a symbol-only part lists fewer pads than its package has)."""
    n = part.npads
    for m in PACKAGE_PINS.finditer(part.lib_id or ''):
        pk = re.sub(r'[^A-Z0-9]', '', m.group(0).upper())
        n = max(n, int(m.group(1)) if m.group(1) else PACKAGE_DEFAULT_PINS.get(pk, 0))
    return n


def subtype_veto(part: Part, sub: str) -> Evidence | None:
    """Why the part's own body rules `sub` out (its pin count, its pin set), as zero-weight evidence; None if it
    does not. Zero weight: a name the body contradicts is explained away, not counted against the other reading."""
    floor = SUBTYPE_MIN_PADS.get(sub)
    n = package_pins(part)
    if floor and 0 < n < floor[0]:
        return ev('count', f"{n} pins rule out {sub}: {floor[1]}", 0.0)
    if sub in SIGNAL_SUBS and regulator_pin_set(part):
        return ev('pinfunction', f"pins {', '.join(sorted({p.fn for p in part.pins if p.fn}))} are a regulator's pin set, "
                                 f"not a {sub}'s", 0.0)
    return None


IDENTITY_FILE = Path(__file__).with_name('part_kinds.json')
# the IC subtypes a datasheet-library identity admits as a refinement of its own subtype (a switching regulator the
# name rules call a module, PMIC or charge pump is still one)
IDENTITY_ADMITS = {'regulator_switching': ('regulator_switching', 'regulator_module', 'pmic', 'charge_pump'),
                   'charger': ('charger', 'pmic'), 'gate_driver': ('gate_driver', 'motor_driver')}      # (DRV8300: gates of a motor's bridge)


@lru_cache(maxsize=1)
def _identities() -> tuple:
    if not IDENTITY_FILE.exists():
        return ()
    return tuple(json.loads(IDENTITY_FILE.read_text()).get('parts', []))


def library_identity(part: Part) -> dict | None:
    """The datasheet-library entry (part_kinds.json) whose part-number pattern names this part best, or None:
    haslam.excite.beliefs.best_match on the value and part-number fields."""
    ents = _identities()
    if not ents:
        return None
    from haslam.excite.beliefs import best_match
    return best_match(ents, lambda e: e['match'], part_number_text(part), value=stated_number(part) or part.value, name_of=lambda e: e.get('part'))


def ic_subtype(part: Part) -> tuple[str | None, str, list]:
    """(subtype, what named it, evidence) for a part read as an IC: what the record of its part number is (haslam.parts.identity.kind_of), which a naming
    rule may refine; else what the rules say (named_subtype); else, where the facts state another part than the board names, the board's."""
    if MODULE_LIB.search(part.lib_id):
        return named_subtype(part)
    number = part_number_text(part)
    sub, name, evs = named_subtype(part, number if part.filed else None)
    rec = identity.kind_of(number)
    refines = lambda rsub: bool(sub) and (rec.coarse or sub in IDENTITY_ADMITS.get(rsub, (rsub,)))
    if not part.filed:
        rsub = rec.subtype if rec and rec.kind in ('ic', 'module') else None
        if not rsub or part.npads == 0 or subtype_veto(part, rsub):
            return sub, name, evs
        evs = evs + [ev('table', f"record {rec.who}: {rsub}", STRONG)]
        if refines(rsub):
            return sub, name, evs
        return rsub, rec.who, evs + ([ev('table', f"'{name}' also reads as {sub}", -MODERATE)] if sub else [])
    if rec:
        kind, rsub, who = rec.kind, rec.subtype, rec.who
        if kind not in ('ic', 'module'):
            return (rsub if rsub == 'esd_array' else None), who, [ev('table', f"record {who}", STRONG)]
        if rsub:
            evs = [e for e in evs if e.weight > 0 and refines(rsub)] + [ev('table', f"record {who}: {rsub}", STRONG)]
            return (sub, name, evs) if refines(rsub) else (rsub, who, evs)
    if sub:
        return sub, name, evs
    sub, name, evs = ic_subtype(part.as_filed())
    return sub, name, [ev('field', f"the board's part before {number} was stated: {e.fact}", e.weight) for e in evs]


def named_subtype(part: Part, t: str | None = None) -> tuple[str | None, str, list]:
    """(subtype, what named it, evidence) for a part read as an IC.

    1. A DC/DC module footprint (MODULE_LIB) makes a regulator module.
    2. Every IC_RULES pattern that matches is a candidate, in table order; a candidate the part's own body rules out
       (subtype_veto: too few pads for that subtype, or a regulator's pin set on a part that needs signal pins) is
       dropped. Part-number prefixes are shared across vendors ('XC6206' is a Torex LDO; 'XC6S' a Xilinx Spartan-6).
    3. A datasheet-library identity (part_kinds.json) outranks the name patterns. Where the first remaining name
       candidate disagrees with it, that candidate is evidence against the identity's subtype (-MODERATE, the
       weight it would have had for its own), so the confidence says the two sources disagree.
    t: the text that the patterns read in place of the part's own."""
    t = t or f"{part.value} {part.fields.get('MPN', '')} {part.fields.get('Manufacturer Part Number', '')} " \
        f"{part.fields.get('Part Number', '')} {V.footprint_text(part.lib_id, part.fields).split(':')[-1]} {part.description}"
    m = MODULE_LIB.search(part.lib_id)
    if m:
        # a DC/DC module footprint (Murata OKI-78SR, Recom R-78, Traco TSR): whatever the value names
        # ('LM7805' on a drop-in switching module), the part is a switching module with its inductor inside
        return 'regulator_module', m.group(0).strip(':_'), [ev('lib_id', f"DC/DC module footprint '{part.lib_id}'", MODERATE)]
    evs, cands = [], []
    for sub, r in IC_RULES:
        mm = r.search(t)
        if not mm:
            continue
        veto = subtype_veto(part, sub)
        if veto is not None:
            evs.append(ev(veto.kind, f"part number '{mm.group(0).strip()}' reads as {sub}, but {veto.fact}", 0.0))
            continue
        cands.append((sub, mm.group(0).strip()))
    ident = library_identity(part) if part.npads else None
    if ident is not None:
        isub = ident['subtype']
        admits = IDENTITY_ADMITS.get(isub, (isub,))
        evs.append(ev('table', f"datasheet library: {ident.get('part')} is a {ident.get('library_kind')} ({ident.get('source')})", STRONG))
        if cands and cands[0][0] in admits:
            return cands[0][0], cands[0][1], evs + [ev('table', f"part number '{cands[0][1]}' ({cands[0][0]})", MODERATE)]
        if cands:
            evs.append(ev('table', f"part number '{cands[0][1]}' also reads as {cands[0][0]}", -MODERATE))
        return isub, str(ident.get('part') or ''), evs
    if cands:
        return cands[0][0], cands[0][1], evs + [ev('table', f"part number '{cands[0][1]}' ({cands[0][0]})", MODERATE)]
    return None, '', evs


MODULE_LIB = rx(0, r'Converter_DCDC|OKI-?78SR|(^|[_:])R-?78[A-Z]{1,2}\d|RECOM_R-?78|TRACO_TSR|(^|[_:])TSR_?1-|MORNSUN_K78|(^|[_:])K78\d\d-')
PART_NUMBER_FIELDS = ('MPN', 'Manufacturer Part Number', 'Manufacturer_Part_Number', 'Part Number', 'PartNumber',
                      'MFR_PN', 'MFN', 'Mfr. No.', 'Comment', 'Val')


def stated_number(part: Part) -> str:
    """The part number the operating facts state for a part (haslam.intent.facts.named), or ''. It says what the part is, whatever the board's
    value says."""
    return str((part.fields or {}).get('facts.parts.mpn') or '')


def part_number_text(part: Part) -> str:
    """Value and part-number fields only: no footprint name, Description or datasheet, whose
    pitches, body sizes, current ratings and input ranges ('P0.5mm', '3.9x4.9mm', '1.8A',
    'VIN 0.5-5.5 V') are not an output voltage. A field that names another part than a recorded one in the value is
    left out (identity.names_another). The part number the facts state, where they do, and nothing else."""
    if number := stated_number(part):
        return number
    texts = [str(part.fields[k]) for k in PART_NUMBER_FIELDS if part.fields.get(k)]
    return ' '.join([part.value] + [t for t in texts if not identity.names_another(part.value, t)])


# negative-output linear regulators (datasheets: TI TPS723xx and TPS7A30/33, ADI LT1964, LT3090, LT3015 and ADP7182,
# TI LM2990, the 79xx family): a fixed voltage read from their part number is below ground
NEG_LDO = re.compile(r'TPS723\d|TPS7A3[03]|LT1964|LT3090|LT3015|ADP7182|LM2990|LM79|MC79|UA79|L79')


def part_vout(part: Part) -> tuple[float, str] | None:
    """regulator_vout of a part: by its number, and where the facts state one that tells no voltage, by what the board's value says ('LDO 3.3V')."""
    number = part_number_text(part)
    return regulator_vout(number) or (regulator_vout(part.value) if stated_number(part) and 'ADJ' not in number.upper() else None)


def regulator_vout(text: str) -> tuple[float, str] | None:
    """Fixed output voltage from a regulator part number ('AMS1117-3.3', 'MCP1700-3302E', 'XC6206P332MR',
    'L7805', 'NCP177AMX330', 'TLV74318'); None for adjustable or unknown parts. Pass the part-number
    text (part_number_text), not Part.text(). A negative regulator's (NEG_LDO: 'TPS72325', -2.5 V) is negative."""
    rv = _regulator_vout(text)
    if rv and rv[0] > 0 and NEG_LDO.search((text or '').upper()):
        return -rv[0], rv[1]
    return rv


def _regulator_vout(text: str) -> tuple[float, str] | None:
    t = (text or '').upper().replace(',', '.')
    if re.search(r'ADJ', t):
        return None
    # a range ('0.5 ~ 5.5V', '4.5V - 15V', '2.7 to 5.5 V') is an adjustable output or an input span, and a
    # voltage followed by 'input' is the input: neither is the output the part is fixed at
    t = re.sub(r'(?<![\w.])\d{1,3}(\.\d{1,3})?\s*V?\s*(~|-|–|TO)\s*\d{1,3}(\.\d{1,3})?\s*V\b', ' ', t)
    t = re.sub(r'(?<![\w.])\d{1,3}(\.\d{1,3})?\s*V\s*(INPUT|IN\b|VIN)', ' ', t)
    # a decimal is a voltage only with a V ('3.3V', '5.0 V') or as a part-number suffix ('-3.3',
    # 'B5.0', not followed by another unit): a bare decimal read the first number anywhere, so
    # 'X2SON-4_L1.0' made a 2.85 V LDO (TPS7A20285) 1.0 V and '1.8A' made a buck-boost 1.8 V
    m = (re.search(r'(?<![\d.])(\d{1,2})\.(\d{1,2})\s*V(?![\d])', t)                    # 3.3V, 5.0 V
         or re.search(r'(?<=[-_A-Z])(\d{1,2})\.(\d{1,2})(?![\d.X]|\s*(?:MM|MA|A\b|W\b|[UNP][FH]|[KM]?HZ|%))', t))  # -3.3, -3.3TRG1, R-78B5.0-2.0
    if m and 0.5 <= float(f"{m.group(1)}.{m.group(2)}") <= 60:
        return float(f"{m.group(1)}.{m.group(2)}"), m.group(0)
    m = re.search(r'(?<!\d)(\d)V(\d)(?!\d)', t)                               # 3V3
    if m:
        return float(f"{m.group(1)}.{m.group(2)}"), m.group(0)
    m = re.search(r'(?<![A-Z0-9])[A-Z]{0,3}(78|79)[LM]?(\d{2})(?!\d)', t)          # 7805, 78L05, LM7812, VX7805, K7805-1000
    if m and m.group(2) not in ('00',):
        v = float(m.group(2))
        return (-v if m.group(1) == '79' else v), m.group(0)
    fam = (r'(ME62\d\d[A-Z]?|ME2188[A-Z]?|XC62\d\d[A-Z]?|HT7[0-9]?|MCP17\d\d[A-Z]?-?|MCP18\d\d[A-Z]?-?|L4931[A-Z]{0,2}|LDLN\d{3}[A-Z]?|'
           r'LDL1117[A-Z]*|LD1117[A-Z]?|AP7375[A-Z]?-?|AP21\d\d[A-Z]?-?|AP22\d\d[A-Z]?-?|TLV7\d\d|TLV76\d|TLV75\d|TLV73\d|TLV1117LV|TPS72\d|TPS76\d|TPS7A\d\d|'
           r'LP59\d\d[A-Z]*-?|RT9013-?|RT9193-?|RT9080-?|NJM\d{4}[A-Z]?|SPX3819[A-Z0-9]*-?|MIC5219-?|MIC5317-?|LDO40LPU|NCP177[A-Z]{2,4}|'
           r'NCV59801[A-Z]{2,4}|BL8555-?|SGM20\d\d-?|AP632|AP633|TLV1117-)')
    m = re.search(fam + r'(\d{2,4})', t)
    if m:
        code = m.group(2)
        if code in ('01', '00'):
            return None
        if len(code) == 2:
            v = float(code[0] + '.' + code[1])
        elif len(code) == 3:
            # NCP177 and TI's TPS7A/TLV7 code x.xx (TPS7A20285: 2.85 V); XC62xx adds an accuracy digit (332: 3.3 V)
            v = float(code[0] + '.' + code[1:]) if m.group(1).startswith(('NCP177', 'NCV59801', 'TPS7A', 'TLV7')) \
                else float(code[0] + '.' + code[1])
        else:
            v = float(code[0] + '.' + code[1])
        if m.group(1).startswith(('AP632', 'AP633')):
            v = {'03': 3.3, '05': 5.0, '00': None}.get(code[-2:], None) or 0
            if not v:
                return None
        if 0.5 <= v <= 60:
            return v, m.group(0)
    return None


def shunt_ohms(text: str) -> float | None:
    """Milliohm codes in shunt part numbers: 'LVK25R005FER' -> 0.005, 'WSL2512R0100FEA' -> 0.01."""
    m = re.search(r'\d(?:R|L)(\d{3,4})(?=[A-Z]|\b)', text or '')
    if m and re.search(r'LVK|LVR|WSL|WSK|WSR|CSS|CSR|PMR|KRL|TLR|ULR|CSM|SMV|BVS|ERJ', text or '', re.I):
        return float('0.' + m.group(1))
    return None


# =============================================================================== part kinds
# words of a value, footprint or description that call a part a link
LINK_TEXT = rx(r'\blink\b|jumper|zero[\s_-]?ohm|(?<![\w.])0[\s_-]?(ohm|R\b|Ω)')
BEAD_VALUE = re.compile(r'\s*(FB\d*|ferrite([ _-]?bead)?|bead)([ _-]+\d{4})?\s*', re.I)       # a value field that holds no value but the kind
LINKS = ('link', 'inductor_link')      # subtypes of a 0-ohm resistor in a bead's and in an inductor's position


def normally_open(part: Part) -> bool:
    """Explicit open assembly evidence for a jumper. NO-SILK is artwork."""
    for field in (part.value, part.lib_id):
        text = re.sub(r'[^A-Z0-9]+', ' ', field.upper())
        if re.search(r'\b(?:OPEN|UNBRIDGED|CLOSE WHEN|DNP|DNF|NO(?! (?:SILK\w*|PASTE|MASK)\b))\b', text):
            return True
    return False


def classify_part(part: Part) -> tuple[str, str | None, float, list]:
    """(kind, subtype, confidence, evidence) for one part, from its own text and pins, and where the facts state another part, from that (identified)."""
    return identified(part)[:4]


def identified(part: Part) -> tuple[str, str | None, float, list, str]:
    """classify_part, and what a stated part number changed of it or left to the board, to be told ('' for none). Its kind and subtype are its
    record's; else what the naming rules read in the number; else what the board's own text and circuit say. So a number never takes a part's kind
    away without a word, and no switch node or cell with it."""
    if not part.filed:
        return *_classify(part), ''
    number, rec = stated_number(part), identity.kind_of(stated_number(part))
    was, was_sub, p, evs = _classify(part.as_filed())
    now, sub, p_now, evs_now = _classify(part)
    names = [(k, s) for k, s, _, rx_ in TEXT_RULES if rx_.search(number)]
    named = None if MODULE_LIB.search(part.lib_id) else named_subtype(part, number)[0]           # (a module's footprint is the board's word)
    if named and now == 'ic':
        names.append(('ic', None))
    if rec:
        kind = was if {was, rec.kind} in SAME_KIND else rec.kind
    else:
        kind = now if now in (k for k, _ in names) or was == 'unknown' else was
    if kind == now:
        p, evs = p_now, evs_now
    elif kind != was:
        evs = [ev('table', f"record {rec.who}", STRONG)]
        p = confidence(evs)
    said = (rec and rec.kind == kind and rec.subtype) or next((s for k, s in names if k == kind and s), None)
    if kind in ('ic', 'module'):
        sub = ic_subtype(part)[0] if kind == 'ic' else sub if now == kind else None
        said = (rec and rec.subtype) or named
    elif kind != 'connector':
        sub = said or (sub if now == kind else None) or (was_sub if was == kind else None)
    what = lambda k, s: f"{k} ({s})" if s else k
    who = f"record {rec.who}" if rec else f"the number {number}"
    if (kind, sub) != (was, was_sub) and was != 'unknown' and (kind != was or was_sub):
        return kind, sub, p, evs, f"{who} says {what(kind, sub)}, the board's text and circuit {what(was, was_sub)}: {'the record' if rec else 'the number'} is taken"
    if not rec and not names or kind in ('ic', 'module') and sub and not said:
        return kind, sub, p, evs, (f"{'its record does not tell' if rec else 'neither a record nor a naming rule tells'} what {number} is: {what(kind, sub)} "
                                   f"is taken from the board's text and circuit")
    return kind, sub, p, evs, ''


# kinds that one part may have on the board and in its record: a power module is drawn as an IC, a coupled inductor as a transformer or a choke
SAME_KIND = [{'ic', 'module'}, {'inductor', 'transformer'}, {'inductor', 'common_mode_choke'}]


def isolated(part: Part) -> bool:
    """Whether the record of a part gives the isolation between a converter's input and output: it switches nothing outside
    itself. Of a stated number that no record knows, the board's own part still tells what it is."""
    known = not part.filed or identity.kind_of(stated_number(part))
    return bool(limits(part_number_text(part if known else part.as_filed())).get('isolated'))


def kind_words(part: Part) -> str:
    """The text that tells what an IC switches where no record gives a converter's topology (a maker's number series, a class D amplifier): the part's
    own; where a number without a record is stated with what the board said."""
    return part.text() if part.filed and identity.kind_of(stated_number(part)) else part.symbol_text()


def _classify(part: Part) -> tuple[str, str | None, float, list]:
    """(kind, subtype, confidence, evidence) for one part, from its own text and pins."""
    sc = defaultdict(float)
    evs = defaultdict(list)
    sub = {}

    def add(kind, w, e):
        sc[kind] += w
        evs[kind].append(e)

    pfx = part.prefix
    for k, w in PREFIX.get(pfx, {}).items():
        add(k, w * 0.9, ev('refdes', f"reference prefix '{pfx}'", w * 0.9))
    if pfx.startswith(('KIBUZZARD', 'LOGO', 'REF**', 'GRAPHIC', 'SIGN_', 'MOUSE')) and part.npads == 0:
        add('graphic', 3.0, ev('refdes', f"reference '{part.refdes}' with no pads", 3.0))
    lib = part.lib_id
    # a bead or an inductor drawn on a resistor's or a capacitor's land pattern of its size: where the value field holds a part number of
    # digits ('742792662', 'MFB-201209-0011PW'), no value speaks for a resistor (10k) or a capacitor (100nF), and the reference says what it is
    borrowed = ('resistor', 'capacitor') if {'inductor', 'ferrite'} & set(PREFIX.get(pfx, {})) and \
        re.search(r'\d{6}', re.sub(r'(?<=\d)[ .\-](?=\d)', '', part.value)) and V.resistance(part.value) is None and V.capacitance(part.value) is None else ()
    for k, w, r in LIB_RULES:
        m = r.search(lib)
        if m and k not in borrowed:
            add(k, w, ev('lib_id', f"footprint '{lib}' ({m.group(0).strip(':_')})", w))
    if 'fuse' in sc and re.fullmatch(r'\s*(\d+(\.\d+)?|\.\d+)\s*m?A(\b.*)?|.*fuse.*', part.value, re.I):
        # a fuse on the footprint of another chip or diode package: its reference and its value (a current) say what it is
        add('fuse', 1.5, ev('value', f"value '{part.value}' on a part named {part.refdes}", 1.5))
    text = f"{part.value} | {part.description} | " + ' '.join(
        str(part.fields[k]) for k in ('MPN', 'Manufacturer Part Number', 'Part Number', 'Comment', 'Val', 'LCSC Part Number')
        if part.fields.get(k))
    for k, s, w, r in TEXT_RULES:
        m = r.search(text)
        if m:
            add(k, w, ev('value' if m.start() < len(part.value) + 1 else 'field', f"text '{m.group(0).strip()}'", w))
            if s and (k not in sub or w > sub[k][1]):
                sub[k] = (s, w)
    # value parses as a quantity
    val = part.value
    cap = V.capacitance(val)
    if cap is not None and re.search(r'\d\s*[pnuµμ]|\d[pnu]\d|F\b', val):
        add('capacitor', 1.5, ev('value', f"value '{val}' reads as {V.si(cap, 'F')}", 1.5))
    ind = V.inductance(val)
    if V.zero_inductance(val):
        add('inductor', 1.5, ev('value', f"value '{val}' states an inductance", 1.5))
    elif ind is not None and re.search(r'H\b|H\s|[nu]H|\d[nu]\d', val, re.I):
        add('inductor', 1.5, ev('value', f"value '{val}' reads as {V.si(ind, 'H')}", 1.5))
    res = V.resistance(val)
    e_ohm = V.e_ohms(val)[0] is not None          # '330E': E for ohm, as '330R'
    if res is not None and (e_ohm or re.search(r'\d\s*[kKM]\b|\d[kKMR]\d|\dR\b|^R\d|\dm\b|^0$|^0R$', val) or re.search(r'\d\s*(Ω|ohm)', val, re.I)):
        add('resistor', 1.2, ev('value', f"value '{val}' reads as {V.si(res, 'Ω')}", 1.2))
        if (e_ohm or re.search(r'Ω|ohm|\dR\b', val, re.I)) and sc.get('inductor', 0) > 0 and res >= 10:
            # inductors are never specified in ohms; beads are (impedance at 100 MHz)
            add('ferrite', 4.0, ev('value', f"impedance value '{val}' on an inductor-like part", 4.0))
            sc['inductor'] -= 1.5
    if {'inductor', 'ferrite'} & set(PREFIX.get(pfx, {})) and BEAD_VALUE.fullmatch(val):
        # the value says what the part is, over the reference and an inductor's land pattern: 'FB' on L101
        add('ferrite', 4.0, ev('value', f"value '{val}' names a bead", 4.0))
        sc['inductor'] -= 1.5
    fq = V.frequency(val)
    if fq is not None and re.search(r'hz', val, re.I) or fq is not None and part.npads <= 4 and re.search(r'\dk\d|\dM\b', val, re.I):          # ('2k2' of a resistor array)
        add('crystal', 1.0, ev('value', f"value '{val}' reads as {V.si(fq, 'Hz')}", 1.0))
        add('oscillator', 0.6, ev('value', f"value '{val}' reads as {V.si(fq, 'Hz')}", 0.6))
    # pins
    n_act = len(part.active_pins())
    fns = {p.fn for p in part.pins}
    types = Counter(p.ptype for p in part.pins if p.ptype)
    if part.npads == 0:
        # no pads, no electrical function: a logo, a panel cut-out drawing, a board outline
        add('graphic', 2.5, ev('count', 'no pads', 2.5))
        for k in list(sc):
            if k not in ('graphic', 'mechanical', 'mounting_hole', 'fiducial', 'heatsink'):
                sc[k] -= 3.0
    if part.npads == 1:
        for k in ('test_point', 'mounting_hole', 'fiducial', 'connector', 'antenna', 'heatsink'):
            add(k, 0.5, ev('count', 'one pad', 0.5))
        for k in ('capacitor', 'resistor', 'inductor', 'ic', 'diode', 'transistor', 'crystal'):
            sc[k] -= 2.0
        if all(p.pad_kind == 'np_thru_hole' for p in part.pins) or not part.pins:
            add('mounting_hole', 1.0, ev('footprint', 'a non-plated hole', 1.0))
        if part.pins and not part.pins[0].net and part.pins[0].pad_kind == 'smd':
            add('fiducial', 0.8, ev('footprint', 'one SMD pad with no net', 0.8))
    if all(p.pad_kind == 'np_thru_hole' for p in part.pins) and part.pins:
        add('mounting_hole', 1.5, ev('footprint', 'only non-plated holes', 1.5))
        # unplated holes carry no current: a panel cut-out or a tooling hole, whatever the footprint is named
        for k in list(sc):
            if k not in ('graphic', 'mechanical', 'mounting_hole', 'fiducial', 'heatsink'):
                sc[k] -= 3.0
    if fns and fns <= {'G', 'D', 'S', '1', '2', '3', '4', '5', '6', '7', '8', 'TAB', 'EP'} and {'G', 'D', 'S'} <= fns:
        add('transistor', 3.0, ev('pinfunction', 'pins named G, D, S', 3.0))
        sub.setdefault('transistor', ('mosfet', 1.0))
    if {'B', 'C', 'E'} <= fns and len(fns) <= 4:
        add('transistor', 3.0, ev('pinfunction', 'pins named B, C, E', 3.0))
        sub.setdefault('transistor', ('bjt', 1.0))
    if {'A', 'K'} <= fns and len(fns) <= 3:
        add('diode', 2.0, ev('pinfunction', 'pins named A, K', 2.0))
        add('led', 0.5, ev('pinfunction', 'pins named A, K', 0.5))
    if types.get('power_out') and n_act >= 3 and not (sc.get('connector', 0) > 0 or sc.get('fuse', 0) > 0 or sc.get('resistor', 0) > 0):
        add('ic', 0.5, ev('pintype', f"{types['power_out']} pin(s) typed power_out", 0.5))
    sig_t = sum(types.get(t, 0) for t in ('input', 'output', 'bidirectional', 'tri_state', 'open_collector'))
    if sig_t >= 2 and n_act >= 4:
        add('ic', 1.0, ev('pintype', f"{sig_t} pins typed as logic I/O", 1.0))
        add('module', 0.3, ev('pintype', f"{sig_t} pins typed as logic I/O", 0.3))
    if n_act >= 8 and not sc.get('connector'):
        add('ic', 0.5, ev('count', f"{n_act} connected pins", 0.5))
    if n_act > 2:
        for k in ('capacitor', 'resistor', 'ferrite'):
            if sc.get(k):
                sc[k] -= 1.5 if n_act > 4 else 0.5
    if n_act == 2 and len(part.pins) <= 3:
        for k in ('ic',):
            sc[k] -= 1.0
    if 'board_only' in part.attrs and part.npads == 0:
        add('graphic', 1.0, ev('attr', 'board_only with no pads', 1.0))
    # IC subtype: a part number that names a regulator, MCU, ... is itself evidence of an IC
    isub, imatch = _ic_subtype(part)
    rec = identity.kind_of(part_number_text(part))
    coarse = bool(rec) and rec.coarse and imatch == rec.who
    if isub == 'esd_array':
        add('diode', 2.5, ev('table', f"ESD array part number '{imatch}'", 2.5))
        sub['diode'] = ('esd_array', 9.0)
        sc['ic'] -= 2.0
    elif isub == 'reference' and n_act >= 2:
        add('ic', 3.0, ev('table', f"voltage reference part number '{imatch}'", 3.0))
    elif isub and n_act >= 3 and not (sc.get('module', 0) >= 3.0 and isub in ('mcu', 'rf')) and not (
            coarse and any(e.kind in ('value', 'field') and w > 0 for k, w in sc.items() if k != 'ic' for e in evs[k]) or
            coarse and any(e.kind == 'refdes' for e in evs.get('connector', ()))):          # (a microphone is a sensor too; the title 'HLW8032 Click' on a socket's J2)
        add('ic', 1.5, ev('table', f"part number '{imatch}' ({isub})", 1.5))
    if sc.get('mounting_hole', 0) >= 3.5 and part.npads <= 1 or (sc.get('mounting_hole', 0) >= 3.5 and
                                                                  len({p.net for p in part.pins}) <= 1):
        add('mounting_hole', 1.0, ev('footprint', 'a mounting-hole footprint with one net at most', 1.0))
    if re.search(r'\bjumper\b', part.value, re.I) and part.npads <= 3:
        add('jumper', 1.0, ev('value', f"value '{part.value}'", 1.0))
    # two-terminal crystal vs oscillator: an oscillator has a supply pin
    # ('X' alone is a crystal, a connector or an oscillator: Eagle names connectors X1, so the prefix is no evidence)
    xo_named = any(e.kind != 'refdes' for e in evs.get('crystal', []) + evs.get('oscillator', []))
    if xo_named and n_act <= 8 and any(PWR_PIN.match(f) or f in ('OUT', 'OUTPUT', 'CLK', 'VDD', 'VCC', 'EN', 'OE', 'ST', 'TRI-STATE')
                                                                          for f in fns):
        add('oscillator', 1.5, ev('pinfunction', 'a supply or output pin (active oscillator)', 1.5))
    kind, p = softmax_pick({k: v for k, v in sc.items() if v > 0}, unknown=1.0)
    if kind in ('ferrite', 'inductor') and (V.zero_ohm(val) or V.zero_inductance(val) and LINK_TEXT.search(f"{text} {lib}")):
        # the position is a bead's or an inductor's, the part fitted is a link: every reader gets a 0-ohm resistor, and the
        # subtype keeps that it stands in a supply's filter position (the rail rules: the net behind it is the same rail).
        # An inductor on a converter's switch pin is taken back (_unfilled_inductors)
        sub['resistor'] = ('link' if kind == 'ferrite' else 'inductor_link', 0)
        evs['resistor'] += [ev('value', f"value '{val}': a 0-ohm link in {'a bead' if kind == 'ferrite' else 'an inductor'}"
                                        f" position", STRONG)]
        kind = 'resistor'
    subtype = sub.get(kind, (None, 0))[0]
    if kind == 'ic':
        subtype = isub
    if kind == 'transistor' and subtype in (None, 'mosfet'):
        for k2 in ('nmos', 'pmos', 'npn', 'pnp'):
            for _, s2, _, r2 in [t for t in TEXT_RULES if t[0] == 'transistor' and t[1] == k2]:
                if r2.search(text):
                    subtype = k2
    if kind == 'connector':
        subtype = None          # set from nets later (connector_type)
    if kind == 'jumper' and normally_open(part):
        subtype = 'normally_open'
    if kind == 'resistor':
        ohm = res if res is not None else shunt_ohms(text)
        if (ohm is not None and 0 < ohm <= 0.2) or re.search(r'Shunt|Kelvin|_4T_|4-?Terminal', part.lib_id):
            subtype = 'shunt'
    if kind == 'diode' and subtype is None and re.match(r'^\d+(\.\d+)?V\d*$|^\d+V\d+$', part.value.strip(), re.I):
        subtype = 'zener'            # a diode valued in volts ('16V', '5V1') is a zener
    return kind, subtype, p, sorted(evs.get(kind, []), key=lambda e: -e.weight)


# =============================================================================== the inference
class _Ctx:
    """Indexes shared by the role rules."""

    def __init__(self, nl: Netlist, roles: Roles):
        self.nl = nl
        self.r = roles

    def kind(self, ref):
        return self.r.parts[ref].kind

    def parts_on(self, net):
        return self.nl.parts_on(net)

    def two(self, part):
        return self.nl.two_nets(part)


def cells_inverting(default=False):
    """Whether inverting buck-boost cells are recognised (HASLAM_CELLS_INVERTING=1/0; unset: `default`). The evaluator
    recognises them by default; the placer and the router do not yet (their cell stages assume a ground return)."""
    import os
    v = os.environ.get("HASLAM_CELLS_INVERTING")
    return default if v is None or not v.strip() else v.strip().lower() in ("1", "true", "yes", "on")


GND_FN = re.compile(r'^(P?GND|AGND|EP|PAD|EPAD|VSS)\w*$', re.I)


def inverting_ic(nl: Netlist, roles: Roles, ref):
    """The negative rail an IC references (its ground pins all on one non-ground net), or None: an inverting
    buck-boost's controller sits between its input and the negative output it makes."""
    g = set(roles.grounds)
    gp = [p for p in nl.parts[ref].active_pins() if GND_FN.match(p.fn or '')]
    nets = {p.net for p in gp}
    if len(nets) != 1:
        return None
    n = next(iter(nets))
    return n if n and n not in g else None


def cells_flag(name, default=False):
    """A recogniser class's own flag (env `name` = 1/0; unset: `default`). HASLAM_CELLS_DUALRAIL (the negative half of a
    dual +/- rail IC) and HASLAM_CELLS_INVBUCK (TPS6371x inverting bucks) default to the brief's inverting
    recognition (cells_inverting: on for the evaluator, off for the placer and the router), their recogniser, DC,
    evaluator and router paths being tested; set either to 0 to leave its class out."""
    import os
    v = os.environ.get(name)
    return default if v is None or not v.strip() else v.strip().lower() in ("1", "true", "yes", "on")


NEG_OUT_PIN = re.compile(r'^(VNEG|VN|NEG\w*|VOUTN|OUTN|VOUT_?N|V_?NEG\w*|VOUT2|OUT2|V-)$', re.I)


def inverting_output(nl: Netlist, roles: Roles, ic, swn):
    """The negative rail a dual +/- rail IC's inverting half makes (TPS65131/2/3: its SWN switch from the input, the
    inductor SWN to ground, an internal rectifier from SWN to its VNEG pin), or None: a pin of the IC named for a
    negative output (NEG_OUT_PIN) on a net that is no ground and, where its name states a voltage, below ground."""
    g = set(roles.grounds)
    for p in nl.parts[ic].active_pins():
        if not p.net or p.net in g or p.net == swn or not NEG_OUT_PIN.match(p.fn or ''):
            continue
        nv_ = V.net_voltage(p.net)
        if nv_ is None or nv_[0] < 0:
            return p.net
    return None


def inverting_rectifier(nl: Netlist, roles: Roles, swn, ind_ref=None):
    """(diode, negative rail) of a dedicated inverter's switch node (TPS63700, MC34063 in its inverting circuit): a
    rectifier with its cathode on the switch node and its anode on a net that is not a ground (the negative output,
    which it charges below ground while the inductor, switch node to ground, discharges), or (None, None)."""
    g = set(roles.grounds)
    for p in nl.nets[swn].pins:
        if p.ref == ind_ref or roles.parts[p.ref].kind != 'diode' or roles.parts[p.ref].subtype in ('tvs', 'esd_array', 'zener'):
            continue
        part = nl.parts[p.ref]
        o = nl.other_net(part, swn)
        k = terminal(p) == 'K' or (not p.fn and p.number == '1' and len(part.active_pins()) == 2)
        nv_ = V.net_voltage(o) if o else None
        if k and o and o not in g and (nv_[0] < 0 if nv_ else bool(roles.caps_to.get(o))):
            return p.ref, o
    return None, None


# parts whose datasheet names its switch and input pins outside the usual words: (part regex, {pin function: the
# usual word}, source). TI TPS65130/1/2/3 (datasheet SLVS493, pin functions): INP the boost's switch node (the
# inductor from the input), OUTN the inverter's switch node, INN the inverter's power input.
PIN_ALIAS = [(re.compile(r'TPS6513[0-3]', re.I), {'INP': 'SWP', 'OUTN': 'SWN', 'INN': 'PVINN'},
              "TI TPS6513x datasheet (SLVS493) pin functions"),
             (re.compile(r'TPS612[02]\d', re.I), {'L': 'SW'}, "TI TPS6120x (SLVS577) and TPS6122x (SLVS776) datasheets, pin "
                                                              "functions: L, the connection for the inductor"),
             (re.compile(r'TPS5[13]\d{3}', re.I), {'LL': 'SW'}, "TI TPS53353 datasheet, pin functions: LL, the output of the "
                                                              "converted power, connected to the inductor")]


def _label_pins(nl: Netlist):
    """A part whose every named pin is named after its own net (pin facts taken from a schematic's net labels: a
    meshsat board's 'S2_SW', 'VBAT', 'GND' on the pins of those nets, all typed passive) has no pin functions:
    its names are read as absent, so the rules for unannotated pins apply (an AP64500 alone on its switch node)."""
    for part in nl.parts.values():
        named = [p for p in part.pins if p.fn and p.net]
        if len(named) >= 3 and all(p.fn == nl.nets[p.net].short.upper().lstrip('/') for p in named if p.net in nl.nets):
            for p in part.pins:
                p.__dict__['fn'] = ''


def _alias_pins(nl: Netlist):
    """Pin functions read through PIN_ALIAS (the parts' own names kept in Pin.function; Pin.fn reads the alias)."""
    _label_pins(nl)
    _library_pins(nl)
    for part in nl.parts.values():
        text = part.symbol_text()
        for rx_, alias, _src in PIN_ALIAS:
            if rx_.search(text):
                for p in part.pins:
                    a = alias.get(p.fn)
                    if a:
                        p.__dict__['fn'] = a          # Pin.fn is a cached property: the alias is what it reads


GROUND_NAME = rx(r'^([PADS]?GND\w*|GROUND|EARTH|VSS\w*|0V)$')
_EXPOSED = rx(r'exposed|thermal|\bpad(dle)?\b|\btab\b')
_PIN_WORDS = {'FEEDBACK': 'FB', 'GROUND': 'GND', 'ON/OFF': 'EN', 'INPUT': 'VIN'}


def _record_pin(text) -> str:
    """The pin function a parts-library record's pin text states, as one word ('' when it states none): 'BOOT (0.1 uF
    to PH)' is BOOT, 'OUTPUT (switch node, SW)' the switch pin SW, 'FEEDBACK' FB, an exposed pad ''."""
    head, _, note = str(text or '').partition('(')
    head = head.strip().upper()
    if head in ('OUT', 'OUTPUT') and re.search(r'\bswitch', note, I):
        return 'SW'
    if re.match(r'(EXPOSED|THERMAL|POWER ?)\s*PAD|^PAD$|^EP$', head):
        return 'EP'
    head = _PIN_WORDS.get(head, head)
    return head if re.fullmatch(r'[A-Z0-9/+_.-]{1,12}', head) else ''


_EXPOSED = rx(r'exposed|thermal|\bpad(dle)?\b|\btab\b')
_BELOW = rx(r'^(VNEG|V?OUT-|V?OUTN)$')
# the summary of a part that can only invert (a charge-pump inverter, an inverting power module), not of one that also steps up or doubles
_INVERTS = rx(r'(?<!or )(?<!and )(?<!/)(charge-pump inverter(?! or)|\binverting (buck-boost(?! output)|converter|power module))')


@lru_cache(maxsize=512)
def _record_pins(text: str):
    """[(part number, {pad number: function}, the exposed pads, which a board may number otherwise or leave out, the pads whose output is below
    ground)] of the converters the parts library's records name for a board's part text (haslam.parts.identity.records_of, orders_of), () when none."""
    out, recs = [], identity.records_of(text)
    for r in identity.orders_of(recs) or recs:
        pins = ((r.get('package') or {}).get('pins') or {}) if r.get('class') in ('controller', 'charger') else {}
        if pins:
            names = {str(k).upper(): _record_pin(v) for k, v in pins.items()}
            out.append((r['mpn'], names, {str(k).upper() for k, v in pins.items() if {str(k).upper(), _record_pin(v)} & {'EP', 'TAB'} or _EXPOSED.search(str(v))},
                        {k for k, f in names.items() if _BELOW.match(f) or OUT_PIN.match(f) and not f.endswith('+') and _INVERTS.search(r.get('summary') or '')
                         or f == 'CPOUT' and _INVERTS.search(r.get('summary') or '')}))
    return tuple(out)


def by_record(p) -> bool:
    """Whether a pin has its name from its part's record (_library_pins), not from the board."""
    return bool(p.__dict__.get('by_record'))


def pin_read(fn) -> bool:
    """Whether a pin's name is one that says here what the pin is."""
    return any(rx_.match(fn) for rx_ in READ_PINS)


def control_pin(fn) -> bool:
    """Whether a pin's name is one of a converter's control pins (COMP, SS/TR, RT/CLK)."""
    first = re.split(r'[/_]', fn)[0]
    return CONTROL_WORD.match(first) is not None or first != fn and EN_PIN.match(first) is not None


def internal_supply(fn) -> bool:
    """Whether a pin's name is that of a converter's internal supply (REGN, VREG5, BP/M)."""
    return INTERNAL_SUPPLY.match(fn.split('/')[0]) is not None


def unnamed(p) -> bool:
    """Whether the rules for a pin without a name hold for a pin: it has none, or one that came from a part's record (_library_pins)
    and that no rule here reads (SNS, L, SYS) and that is no control pin's (SS, COMP). A record's names add to what the circuit tells of a pin and take none of it away;
    a name that the board itself gives has always been the last word."""
    return not p.fn or by_record(p) and not pin_read(p.fn) and not control_pin(p.fn)


def _agreed(maps: list) -> dict:
    """{pad: function} on which the pin maps of several records agree: the names say the same (VOUT and OUT, not SW1 and SW2).
    A record that states no name for a pad leaves it to the others, as long as no two of the maps contradict each other."""
    says = lambda f: (tuple(bool(rx_.match(f)) for rx_ in READ_PINS), re.sub(r'\D', '', f)) if pin_read(f) else f
    names = {k: [m.get(k, '') for m in maps] for k in dict.fromkeys(k for m in maps for k in m)}
    clash = any(len({says(f) for f in fs if f}) > 1 for fs in names.values())
    return {k: next(filter(None, fs), '') for k, fs in names.items() if len({says(f) for f in fs if f or clash}) == 1}


# what a board's library or an importer writes of an isolated module's pins, in the words of the parts library's pin maps
_MODULE_WORDS = tuple((w, rx(p)) for w, p in (
    ('VIN+', r'[+]?V_?IN|V_?IN[+]|[+]?VI|VI[+]|VCC|VDD'), ('VIN-', r'-V_?IN|V_?IN-|-VI|VI-'), ('VOUT+', r'[+]?V_?O(UT)?|V_?O(UT)?[+]'),
    ('VOUT-', r'-V_?O(UT)?|V_?O(UT)?-'), ('COM', r'COM(MON)?|CM')))
_MODULE_WORDS = tuple((w, re.compile(f"^(?:{p.pattern})$", p.flags)) for w, p in _MODULE_WORDS)


def _module_words(names: dict, ac: bool) -> dict:
    """{pad: 'VIN+', 'VIN-', 'VOUT+', 'VOUT-', 'COM' or 'AC'} of the pads whose printed names say it: 'V_{O}', '-Vout_4', '+VIN_(VCC)'.
    'V+' and 'V-' are the output of a module on the mains. 'GND' is the return of what feeds a DC-DC module, else of the
    output; '0V' that of the output, or the common pin of two."""
    out, left = {}, {}
    for n, name in names.items():
        if ac and AC_PIN.match(name or ''):
            out[n] = 'AC'
            continue
        w = re.sub(r'(_+\d+)+$|@\d+$', '', re.sub(r'\(.*?\)|[{}]', '', name or '').strip()).rstrip('_').upper()
        if ac and w in ('V+', '+V', 'V-', '-V'):
            out[n] = 'VOUT+' if '+' in w else 'VOUT-'
            continue
        word = next((k for k, p in _MODULE_WORDS if p.match(w)), None)
        if word:
            out[n] = word
        elif w in ('0V', 'GND'):
            left[n] = w
    for n, w in left.items():
        out[n] = ('COM' if 'VOUT-' in out.values() else 'VOUT-') if ac or w == '0V' else 'VIN-'
    return out


def converter_pins(text: str, pads, grounded, fed) -> tuple[dict, str, set]:
    """({pad number: pin function}, whence, {pads whose output is below ground}) of a converter whose own pin names do not say it, for its part text and
    pads [(number, net, name)]. Whence is 'record' or 'circuit', '' where the board's names say it or nothing does.

    A pad takes the name on which the parts library's records of the package's pin count agree (_agreed: a family is made in several packages,
    of several orders), and none when the board's nets contradict the map: no input, switch,
    bootstrap or output pin on a ground (`grounded(net)`; the returns may be, and either output pin of an isolated module), and not
    other pins on the ground than its ground pins alone. An
    isolated module's own names come first, in the library's words. One with neither, on the mains, is read from the circuit:
    its return is on a ground, its output is the one other net that is a supply (`fed(net)`), and the rest is the mains side."""
    lim = limits(text)
    module, ac = bool(lim.get('isolated')), bool(lim.get('ac_input'))
    names = {n.upper(): (f or '') for n, _, f in pads}
    named = any(f and f.upper() != n for n, f in names.items())
    if module:
        said = _module_words({n: f if named else n for n, f in names.items()}, ac)
        if 'VOUT+' in said.values():
            return said, '', set()
    if named and not module:
        return {}, '', set()
    have, maps, low = set(names), [], set()
    for _mpn, m, pad, below in _record_pins(text):
        if set(m) - pad <= have and len(have - set(m)) <= 1:        # the board may draw one more pad: the tab or exposed pad
            maps.append({k: f for k, f in m.items() if k in have})
            low |= below
    m = _agreed(maps)
    if m:
        bad = r'^VIN\+?$' if module else r'^(P?VIN|IN|SW|LX|PH|BST|BOOT|BS|VOUT)(?!.*-$)'
        gnd = {n.upper() for n, net, _ in pads if net and grounded(net)}
        returns = {n for n, f in m.items() if GND_PIN.match(f)}
        if not any(re.match(bad, m.get(n) or '') for n in gnd) and (module or not gnd or not returns or gnd & returns):
            return m, 'record', set() if module else low
    if ac and not named:
        ret = {n.upper() for n, net, _ in pads if net and grounded(net)}
        out = {net for n, net, _ in pads if net and n.upper() not in ret and fed(net)}
        if ret and len(out) == 1:
            return {n.upper(): 'VOUT-' if n.upper() in ret else 'VOUT+' if net in out else 'AC' for n, net, _ in pads if net}, 'circuit', set()
    return {}, '', set()


def _library_pins(nl: Netlist):
    """A converter whose pads carry no pin names (an Eagle, Altium or KiCad 5 import), or an isolated module whose names say them in
    other words, takes them from converter_pins. A name of its record that the rules here do not read leaves the pin to the rules for unnamed pins
    (unnamed); the board's own pin names always stand."""
    grounded = lambda n: bool(GROUND_NAME.match(nl.nets[n].short.lstrip('/')))

    def fed(net):
        if _unannotated_pin_sem(net) == 'supply':
            return True
        caps = [nl.parts[p.ref] for p in nl.nets[net].pins if re.match(r'C\d', nl.parts[p.ref].refdes or '')]
        return any(grounded(n) for c in caps if len(c.nets) == 2 for n in c.nets if n != net)

    for part in nl.parts.values():
        act = part.active_pins()
        if not 3 <= len(act) <= 64:
            continue
        text = part_number_text(part)
        if any(p.fn and p.fn != p.number for p in act) and not limits(text).get('isolated'):
            continue
        names, whence, low = converter_pins(text, [(p.number, p.net, p.fn) for p in part.pins if p.number], grounded, fed)
        for p in part.pins:
            f = names.get((p.number or '').upper())
            if f:
                p.__dict__.update(fn=f, **(dict(by_record=True, below=(p.number or '').upper() in low) if whence == 'record' else {}))
        # an MC34063's or TL497's switch collector on its current-sense pin is at the supply, behind the sense resistor: its emitter switches
        sense = {p.net for p in part.pins if by_record(p) and re.match(r'^IPK', p.fn)}
        for p in part.pins:
            if by_record(p) and p.fn == 'SWC' and p.net in sense:
                p.__dict__['fn'] = ''
        if whence == 'circuit':
            part.__dict__['pins_told'] = (f"its record's pin map names other pads than the board's: read from the circuit, the output is at "
                                          f"{', '.join(sorted(n for n, f in names.items() if f == 'VOUT+'))}")


def _switching_outputs(nl: Netlist, roles: Roles):
    """An output that a record names OUT and that holds an inductor but no capacitor to ground is the part's switch (LM2574, L7980, BQ24103): the
    pin reads SW from here on. Not a module's, whose inductor is inside, nor one that shares its net with another active part, whose
    transistors are the switch then (L6599)."""
    for part in nl.parts.values():
        for p in part.pins:
            if by_record(p) and OUT_PIN.match(p.fn) and no_supply(roles, p) and roles.parts[part.ref].subtype != 'regulator_module':
                on = {roles.parts[q.ref].kind for q in nl.pins(p.net) if q.ref != p.ref}
                if 'inductor' in on and on <= {'inductor', 'diode', 'capacitor', 'resistor', 'test_point'}:
                    p.__dict__['fn'] = 'SW'


def infer_roles(nl: Netlist, inverting: bool = False) -> Roles:
    """inverting: recognise inverting buck-boost switch nodes (an inductor from the switch node to ground; see
    cells_inverting)."""
    _alias_pins(nl)
    roles = Roles(nl=nl)
    roles.inverting = inverting          # the inverter classes' flags follow it (cells_flag)
    for ref, part in nl.parts.items():
        kind, sub, p, evs, told = identified(part)
        roles.parts[ref] = PartRole(ref=ref, kind=kind, subtype=sub, role=kind, confidence=p, evidence=evs, kind_confidence=p,
                                    told='; '.join(filter(None, (told, part.__dict__.get('pins_told')))))
        if kind == 'ic':
            _, _, sevs = ic_subtype(part)
            if any(e.weight <= 0 for e in sevs):
                # the sources disagree (a name the part's body rules out, or a name against its datasheet): say so in
                # the evidence and in the role's confidence
                roles.parts[ref].evidence = list(evs) + [e for e in sevs if e.fact not in {x.fact for x in evs}]
                roles.parts[ref].confidence = min(p, confidence(sevs, prior=0.0)) if sub else p
    _grounds(nl, roles)
    _unfilled_inductors(nl, roles)
    _number_for_value(nl, roles)
    if inverting:
        _demote_inverter_outputs(nl, roles)
    _caps_index(nl, roles)
    roles.__dict__.pop('_sem', None)      # pin semantics may now read grounds and capacitors (unnamed pins)
    _switching_outputs(nl, roles)
    _switch_nodes(nl, roles, inverting)
    _rails(nl, roles)
    _connector_types(nl, roles)
    _rail_sources(nl, roles)
    _pairs(nl, roles)
    _signal_roles(nl, roles)
    _interface_speeds(nl, roles)
    _edge_roles(nl, roles)
    _part_roles(nl, roles)
    return roles


# ------------------------------------------------------------------------------- how fast an interface runs here
# USB 2.0 parts by what their datasheets offer. A link runs at the speed both ends support, so one full-speed-only part
# on the pair settles it. Families with both kinds of port (LPC43, LPC55S6x, MK66, CH32V30x) are in neither list.
USB_FS_PART = rx(r'\bGD32|\bAPM32|\bAT32F|\bRP2040|\bRP2350|\bRP2354|Raspberry_?Pi_?Pico|\bPico\b|\bnRF52|\bnRF5340|\bNRF52|'
                 r'\b(AT)?SAM(D\d|L2|E5|4S|R21)|\bATMEGA(8|16|32)U|\bAT90USB|\bATTINY|\bESP32-?(S2|S3|C3|C5|C6|H2)|'
                 r'\bCH55\d|\bCH32(V[12]0|X0)|\bPIC1[68]|\bPIC24|\bPIC32M[XM]|\bEFM32|\bMSP430F|\bLPC(11U|13\d\d|17\d\d|51)|'
                 r'\bM?KL2\d|\bM?K20D|\bTM4C|\bCP210\d|\bCP2112|\bCH340|\bCH341|\bCH343|\bCH9102|\bCH9329|\bCH9350|\bPL2303|'
                 r'\bMCP2200|\bMCP2221|\bFT23[01]X|\bFT201X|\bFT232[RB]|\bFT245[RB]|\bFT2232[CD]|\bCY7C652|\bMAX342[01]|\bTUSB20[347]\d|'
                 r'\bTUSB3410|\bPCM270\d|\bPCM290\d')
USB_HS_PART = rx(r'\bUSB33\d\d|\bTUSB121\d|\bUSB25\d\d|\bUSB46\d\d|\bUSB5[57]\d\d|\bUSB2[26]\d\d|\bGL85\d|\bGL82\d|\bFE1\.1|\bFE8\.1|\bMA8601|\bSL2\.1|'
                 r'\bCH33[45]|\bCY7C656|\bCY7C680|\bCYUSB[23]|\bTUSB[48]0\d\d|\bVL81\d|\bFT232H|\bFT2232H|\bFT4232H|\bLAN95\d\d|\bLAN78\d\d|'
                 r'\bRTL815\d|\bAX88\d{3}|\b(AT)?SAM(3U|3X|E70|S70|V7)|\bPIC32MZ|\bM?IMXRT|\bMCIMX|\bESP32-?P4|\bSTM32MP|\bSTM32N6|'
                 r'\bSTM32H7[RS]|\bSTM32U5[9AFG]')
STM32_HS_PHY_PINS = rx(r'\bSTM32F7([23]3|30)')          # OTG_HS PHY on PB14/PB15; PA11/PA12 stay full speed
ETH_100_PHY = rx(r'\bLAN87[1-4]\d|\bLAN9303|\bDP8384\d|\bDP8382\d|\bKSZ80[2-9]\d|\bKSZ88\d\d|\bRTL8201|\bIP101|\bTLK110|\bADIN1200|\bYT8512|\bSR8201')
SDR_DRAM = rx(r'\bMT48|\bIS4[25]S|\bW98|\bK4S\d|\bHY57V|\bAS4C\d+M\d+S|\bEM63\d|\bHYB39S|\bS2[67]K|\bIS66WVH|\bIS67WVH|\bW95\d')
# names that say an interface only to someone who knows the board: a UART's TXD0, an LED string's DIN, a GPIO called IO2
BARE_IFACE = rx(r'^(S?DIN|S?DOUT|SDO|SDI|IO[0-3]|CMD|DAT[0-7]|WS|E?[TR]XD\d+|[TR]X_?(EN|ER|DV|CLK))$')
DDR_DRAM = rx(r'\b(LP)?DDR[2-5]|\bMT4[0167]|\bMT5[23]|\bMT6[02]|\bK4[ABFT]|\bH5[APT]|\bNT[56]C|\bIS4[36]|\bW63\d|\bW97\d')
IFACE_ENDS = {'emmc_sd': ('card',), 'qspi': ('memory',), 'spi': ('memory', 'adc_dac'), 'i2s': ('audio_amp',), 'rgmii': ('phy',)}


def _usb_ends(nl: Netlist, roles: Roles, nets) -> tuple[list, object]:
    """([(part, pin)] of the ICs and modules the USB lines `nets` reach, the 1.5 k pull-up part on them or None). Followed:
    series parts of up to 100 ohm (the 22-33 ohm resistors, ferrites), common-mode chokes, and the two pins of one line of
    an ESD array that breaks the net in two."""
    todo, seen, out, pull = list(nets), set(nets), [], None
    while todo:
        for p in nl.nets[todo.pop()].pins:
            pr, part = roles.parts[p.ref], nl.parts[p.ref]
            if pr.subtype == 'esd_array':
                same = {q.net for q in part.pins if p.fn and q.fn == p.fn and q.net} - seen - set(roles.grounds) - set(roles.rails)
                seen |= same
                todo += sorted(same)
                continue
            if pr.kind in ('ic', 'module'):
                out.append((part, p))
                continue
            others = {n for n in part.nets if n and n not in roles.grounds and n not in roles.rails} - seen
            r = V.resistance(part.value) if pr.kind == 'resistor' else 0.0
            if pr.kind == 'resistor' and len(part.nets) == 2 and 1350.0 <= (r or 0.0) <= 1650.0 and not part.nets & set(roles.grounds):
                pull = part
            if pr.kind not in ('resistor', 'ferrite', 'inductor', 'common_mode_choke') or (r or 0.0) > 100.0 or len(others) > 3:
                continue
            if pr.kind == 'resistor' and len(part.nets) != 2:
                continue
            seen |= others
            todo += sorted(others)
    return out, pull


def usb_speed(nl: Netlist, roles: Roles, nets) -> tuple[str, dict]:
    """('fs' or 'hs', {'why', 'assumed'}) of the USB 2.0 data lines `nets` (a pair), from the parts they reach: full speed as
    soon as one of them is full speed only, or with a 1.5 k pull-up on a line (USB 2.0 spec 7.1.5: how a full-speed device
    says so; a high-speed PHY has it inside); high speed when every one of them is known to have a high-speed port; otherwise the
    faster one is assumed."""
    known, unknown = [], []
    ends, pull = _usb_ends(nl, roles, nets)
    for part, p in ends:
        text = part.text()
        if STM32_HS_PHY_PINS.search(text):
            sp = 'hs' if re.search(r'PB1[45]', p.fn or '', re.I) else 'fs'
        elif USB_HS_PART.search(text):
            sp = 'hs'
        elif USB_FS_PART.search(text) or re.search(r'\bSTM32', text, re.I):
            sp = 'fs'                       # an STM32 without a high-speed PHY needs an external one (ULPI)
        else:
            unknown.append(part.refdes)
            continue
        known.append((sp, f"{part.refdes} {part.value}"))
    fs = [t for sp, t in known if sp == 'fs']
    if fs:
        return 'fs', dict(why=f"full speed: {fs[0]} has no high-speed USB port", assumed=False)
    if pull is not None and not known:
        return 'fs', dict(why=f"full speed: {pull.refdes} {pull.value} pulls the line up", assumed=False)
    if known and not unknown:
        return 'hs', dict(why=f"high speed: {known[0][1]} has a high-speed USB port", assumed=False)
    return 'hs', dict(why="high speed assumed: " + (f"USB speed of {', '.join(sorted(set(unknown))[:3])} not known" if unknown
                                                     else "no USB part on the net, only connectors or passives"), assumed=True)


def _iface_confirmed(nl: Netlist, roles: Roles, nv, iface: str) -> bool:
    """Whether a net with a bare name (BARE_IFACE) belongs to `iface`: a part of that interface sits on it, or a pin
    function that names the interface outright, or (SPI) a chip other than the MCU that has a serial-clock pin."""
    for p in nv.pins:
        pr = roles.parts[p.ref]
        if pr.subtype in IFACE_ENDS.get(iface, ()):
            return True
        if pr.kind not in ('ic', 'module', 'connector'):
            continue
        if any(not BARE_IFACE.match(f) and name_iface(f)[0] == iface for f in re.split(r'[/ ]', (p.fn or '').upper()) if f):
            return True
        if iface == 'spi' and pr.kind == 'ic' and pr.subtype not in ('mcu', 'fpga') and any(
                re.match(r'^(SCK|SCLK|SPC)$', q.fn or '', re.I) for q in nl.parts[p.ref].pins):
            return True
    return False


def _interface_speeds(nl: Netlist, roles: Roles):
    """The speed an interface runs at on this board where the name does not say it, from the parts on the net
    (attrs['speed'], and attrs['speed_source'] {'why', 'assumed'}): USB 2.0 full or high speed; ULPI, SDR SDRAM, HyperBus
    and RMII/MII are slower than the family they are named with; a memory line is confirmed by the memory; a bare name without a part of that interface on the
    net is 'unconfirmed'. The net's role stays as it is."""
    for net, nr in roles.nets.items():
        iface, speed = nr.attrs.get('interface'), nr.attrs.get('speed')
        nv = nl.nets[net]
        s = nv.short
        if speed == 'unconfirmed' and iface == 'ddr' and (re.search(r'SDRAM|DDR[2-5]?_', s) or any(
                DDR_DRAM.search(nl.parts[r].text()) or SDR_DRAM.search(nl.parts[r].text()) for r in nv.refs)):
            speed = nr.attrs['speed'] = 'gbps'          # the memory is on the net, or on the connector the name speaks of
        if speed not in ('gbps', 'hs', 'medium'):
            continue
        if iface == 'usb2':
            if re.search(r'ULPI', s):
                nr.attrs['speed'] = 'medium'
            elif not re.search(r'HSIC', s):
                nr.attrs['speed'], nr.attrs['speed_source'] = usb_speed(
                    nl, roles, [n for n in (net, nr.attrs.get('pair')) if n in nl.nets])
        elif BARE_IFACE.match(s) and not _iface_confirmed(nl, roles, nv, iface):
            nr.attrs['speed'] = 'unconfirmed'
        elif iface == 'ddr':
            sdr = next((r for r in sorted(nv.refs) if SDR_DRAM.search(nl.parts[r].text())), None)
            if sdr or re.search(r'HYPER|^HB_|(^|[^D])SDRAM', s) and 'DDR' not in s:
                nr.attrs['speed'] = 'medium'
                if sdr:
                    nr.attrs['speed_source'] = dict(why=f"{nl.parts[sdr].refdes} {nl.parts[sdr].value}", assumed=False)
        elif iface == 'rgmii':
            if re.search(r'(^|[^GA-Z])R?MII|[^G]RMII', s) or any(ETH_100_PHY.search(nl.parts[r].text()) for r in nv.refs):
                nr.attrs['speed'] = 'medium'
    for dp in roles.pairs:
        nr = roles.nets.get(dp.p)
        if nr is not None and nr.attrs.get('interface') == dp.interface and nr.attrs.get('speed'):
            dp.speed = nr.attrs['speed']


EDGE_ROLES = ('signal', 'clock', 'high_speed', 'reset', 'boot', 'analog', 'rf')


def _edge_roles(nl: Netlist, roles: Roles):
    """'Is this net fast?' as a computation (docs/topics/llm/net-role-classification.md, haslam.circuit.edges): every
    signal net gets its driver's edge in attrs['edge']; a plain signal net whose driver's edge would ring on an
    unterminated route this board is long enough for (t_r/2 shorter than the outline's w + h) becomes high_speed
    ('fast_edge'), so placement keeps it short and power copper keeps away from it. A slow driver on a big board,
    or any driver on a board too small to ring, leaves the net as it is."""
    from . import edges as E
    t_pd = E.board_t_pd(nl)
    for net, nr in roles.nets.items():
        if nr.role not in EDGE_ROLES:
            continue
        d = E.net_edge(nl, roles, net, t_pd)
        nr.attrs['edge'] = d
        if nr.role == 'signal' and d.get('can_ring'):
            why = ev('derived', f"driver {d['driver']} ({d.get('interface') or d['family']}, t_r {d['t_r_ns']:g} ns{', assumed' if d['assumed'] else ''}): "
                                f"an unterminated route over {d['terminate_mm']:.0f} mm rings (t_r/2), and this board spans "
                                f"{d['board_span_mm']:.0f} mm (w + h)", MODERATE)
            evs = [why] + [e for e in nr.evidence if e.kind != 'derived']
            c = confidence(evs, -0.5)
            nr.tags = dict(nr.tags or {}, signal=round(nr.confidence, 3))
            nr.role, nr.subrole, nr.confidence, nr.evidence = 'high_speed', 'fast_edge', c, evs


# ------------------------------------------------------------------------------- grounds
def _negative_pole(nl: Netlist, net: str):
    """The partner net when `net` is the negative terminal of a supply named by its voltage ('405V-' with '405V+',
    '12V-' with '12V+'): its name ends in '-', the rest states a voltage, and the same name ending in '+' is a net
    too. A '-' prefix ('-12V') or a bare 'V-' is a negative rail, not this."""
    s = nl.nets[net].short
    if len(s) < 3 or not s.endswith('-') or s.startswith('-') or not V.net_voltage(s[:-1]):
        return None
    plus = s[:-1] + '+'
    return next((nv.short for n, nv in nl.nets.items() if nv.short == plus), None)


def _grounds(nl: Netlist, roles: Roles):
    cands = {}
    two_pin_other = Counter()
    for part in nl.parts.values():
        if roles.parts[part.ref].kind == 'capacitor':
            t = nl.two_nets(part)
            if t:
                for n in t:
                    two_pin_other[n] += 1
    for net, nv in nl.nets.items():
        s = nv.short
        if nv.nn.unconnected:
            continue
        evs = []
        if GND_NET.search(s):
            evs.append(ev('name', f"name '{s}' matches a ground pattern", STRONG + 0.5))
        elif CHASSIS_NET.search(s):
            evs.append(ev('name', f"chassis/earth/shield name '{s}'", STRONG + 0.5))
        elif GND_ANY.search(s):
            evs.append(ev('name', f"name '{s}' contains GND/VSS/EARTH/CHASSIS", MODERATE + 0.5))
        gpins = [p for p in nv.pins if GND_PIN.match(p.fn) and p.fn not in ('COM', 'SUB')]
        if gpins:
            w = min(2.5, 0.5 + 0.25 * len(gpins))
            evs.append(ev('pinfunction', f"{len(gpins)} pins named like ground ({gpins[0].label})", w))
        pin_in = [p for p in nv.pins if p.ptype == 'power_in' and GND_PIN.match(p.fn)]
        if pin_in:
            evs.append(ev('pintype', f"{len(pin_in)} ground-named pins typed power_in", 0.5))
        if two_pin_other[net] >= 3:
            evs.append(ev('topology', f"{two_pin_other[net]} two-pin capacitors touch it", min(2.0, 0.2 * two_pin_other[net])))
        cls = nv.netclass.upper()
        gnd_cls = bool(GND_CLASS.search(cls)) and not RAIL_CLASS_EXPLICIT.search(cls)    # 'PWR_GND' holds rails too
        if gnd_cls:
            evs.append(ev('netclass', f"net class '{nv.netclass}' names ground", STRONG))
        elif 'GND' in cls:
            evs.append(ev('netclass', f"net class '{nv.netclass}'", MODERATE))
        pole = _negative_pole(nl, net)
        if pole:
            # '405V-' beside '405V+': the two terminals of one supply, the minus one its return (the input module's
            # VIN-, the regulator's GND pin and every bulk capacitor on it), not a rail at 405 V. Read as a 405 V
            # rail, the coil gun's whole power side had no ground, and its solenoid's freewheel loop was a buck
            evs.append(ev('name', f"name '{s}' is the negative terminal of '{pole}'", STRONG))
        elif PWR_NET.search(s) and not GND_ANY.search(s):
            evs.append(ev('name', f"name '{s}' matches a rail pattern", -STRONG))
        elif not GND_ANY.search(s) and V.net_voltage(net):
            # a name that states a rail voltage ('A-2V5', the -2.5 V analog rail its op-amps' V- pins sit on) is a
            # rail, however many ground-like pin names (V-) it carries
            evs.append(ev('name', f"name '{s}' states a voltage ({V.net_voltage(net)[0]:g} V)", -STRONG))
        if not evs:
            continue
        name_ev = any(e.kind == 'name' and e.weight > 0 for e in evs) or gnd_cls
        conf = confidence(evs, prior=-2.5 if name_ev else -4.0)
        if conf >= 0.5:
            cands[net] = (conf, evs)
    if not cands:
        # no ground name: the net with the most capacitor connections and ground-named pins
        best = max(nl.nets, key=lambda n: (two_pin_other[n], len(nl.nets[n].pins)), default=None)
        if best and two_pin_other[best] >= 3:
            evs = [ev('topology', f"no ground name; most capacitor connections ({two_pin_other[best]})", 1.0)]
            cands[best] = (0.6, evs)
    # the negative pole of a battery or power input joined to a ground by a net tie (the star point of a BMS or
    # a supply) is a power ground; Kelvin sense lines tied the same way (SENSE_N, RSENSE-) keep their role
    for part in nl.parts.values():
        t = nl.two_nets(part) if roles.parts[part.ref].kind == 'net_tie' else None
        for a, c in ((t, t[::-1]) if t else ()):
            if a in cands and c not in cands and NEG_PWR_NET.search(nl.nets[c].short):
                cands[c] = (0.85, [ev('topology', f"joined to ground '{nl.nets[a].short}' by net tie {part.refdes}", STRONG),
                                   ev('name', f"name '{nl.nets[c].short}' is the negative pole of a power input", MODERATE)])
    order = sorted(cands, key=lambda n: (-len(nl.nets[n].pins) * (0.3 if CHASSIS_NET.search(nl.nets[n].short) else 1.0), n))
    roles.grounds = order
    roles.gnd = order[0] if order else None
    for n in order:
        conf, evs = cands[n]
        s = nl.nets[n].short
        if CHASSIS_NET.search(s) and not re.search(r'^S?GND$', s):
            subrole = 'chassis'
        elif re.search(r'AGND|GNDA|VSSA|ANA|XADC|ADCGND|AVSS|^AG$|GND_?A$', s):
            subrole = 'analog_ground'
        elif re.search(r'PGND|GNDPWR|PWR_?GND|GND_?PWR|POWER_?GND|GNDP$|GND_?MOT|MGND', s):
            subrole = 'power_ground'
        elif re.search(r'DGND|GNDD|VSSD|DVSS', s):
            subrole = 'digital_ground'
        elif re.search(r'ISO|GND2|GNDB|GND_?B$|GND_?2$|GNDI|IGND', s):
            subrole = 'isolated_ground'
        else:
            subrole = 'ground' if n == roles.gnd else 'ground_secondary'
        roles.nets[n] = NetRole(n, 'ground', subrole, conf, evs, attrs={'primary': n == roles.gnd})


def _demote_inverter_outputs(nl: Netlist, roles: Roles):
    """A ground-named net an inverting buck-boost drives below ground is its output, no ground: a power inductor
    from a switch node to one ground, the switching IC's ground pins all on another ground-named net (VSSA), and a
    rectifier from the switch node (cathode) into that net (anode), as a buck IC wired as an inverter (TPS5430,
    TI's inverting application). The net leaves the grounds, so the cell and the rails see it as the negative
    rail it is."""
    g = set(roles.grounds)
    out = set()
    for ref, part in nl.parts.items():
        ok, _h = _is_power_inductor(part, roles.parts[ref])
        t = nl.two_nets(part) if ok and not part.dnp else None
        if not t or (t[0] in g) == (t[1] in g):
            continue
        n, g1 = (t[1], t[0]) if t[0] in g else (t[0], t[1])
        for p in nl.nets[n].pins:
            if p.ref == ref or not SW_PIN.match(p.fn or '') or roles.parts[p.ref].kind not in ('ic', 'module'):
                continue
            gn = {q.net for q in nl.parts[p.ref].active_pins() if GND_FN.match(q.fn or '')}
            if len(gn) != 1:
                continue
            g2 = next(iter(gn))
            if g2 == g1 or g2 not in g:
                continue
            for q in nl.nets[n].pins:
                if roles.parts[q.ref].kind != 'diode' or q.ref == ref:
                    continue
                cath = terminal(q) == 'K' or (not q.fn and q.number == '1')
                if cath and nl.other_net(nl.parts[q.ref], n) == g2:
                    out.add(g2)
    if not out:
        return
    roles.grounds = [n for n in roles.grounds if n not in out]
    for n in out:
        roles.nets.pop(n, None)
    if roles.gnd in out:
        roles.gnd = roles.grounds[0] if roles.grounds else None


def _caps_index(nl: Netlist, roles: Roles):
    """rail -> [(cap ref, ground net)] for two-pin capacitors from a net to a ground."""
    g = set(roles.grounds)
    idx = defaultdict(list)
    for part in nl.parts.values():
        if roles.parts[part.ref].kind != 'capacitor' or part.dnp:
            continue
        t = nl.two_nets(part)
        if not t:
            continue
        a, b = t
        if a in g and b not in g:
            idx[b].append((part.ref, a))
        elif b in g and a not in g:
            idx[a].append((part.ref, b))
    roles.caps_to = dict(idx)


# ------------------------------------------------------------------------------- switch nodes
def _on_switch_pin(nl: Netlist, roles: Roles, net: str, far: str, ref: str) -> str | None:
    """What of a converter switches the net `net` that `ref` leads away from to `far` (words), or None: a switch-named
    pin of an IC, the unnamed pins of one switching regulator alone on the net, or a transistor with another transistor or
    a rectifier. A net with a capacitor to ground is no switch node."""
    g = set(roles.grounds)

    def capped(n):
        return any(roles.parts[p.ref].kind == 'capacitor' and nl.other_net(nl.parts[p.ref], n) in g for p in nl.nets[n].pins)
    if net in g or capped(net):
        return None
    pins = [p for p in nl.nets[net].pins if p.ref != ref]
    ics = [p for p in pins if roles.parts[p.ref].kind in ('ic', 'module')]
    sw = next((p for p in ics if SW_PIN.match(p.fn or '')), None)
    if sw:
        return f"switch pin {sw.label}"
    if ics and len({p.ref for p in ics}) == 1 and roles.parts[ics[0].ref].subtype in SWITCHER_SUBS and (far in g or capped(far)) \
            and all(p in ics or roles.parts[p.ref].kind == 'capacitor' for p in pins) \
            and not any(not unnamed(p) or p.ptype not in ('', 'passive') for p in ics):
        return f"unnamed pin {ics[0].label} of the switching regulator"
    qs = {p.ref for p in pins if roles.parts[p.ref].kind == 'transistor' and (p.fn or '').upper() not in ('G', 'B', 'GATE', 'BASE')}
    ds = {p.ref for p in pins if roles.parts[p.ref].kind == 'diode'
          and roles.parts[p.ref].subtype not in ('tvs', 'esd_array', 'zener', 'led')}
    if len(qs) >= 2 or qs and ds:
        return f"switches {', '.join(sorted(qs | ds))}"
    return None


def _unfilled_inductors(nl: Netlist, roles: Roles):
    """The inductors whose value field states nothing usable, marked `attrs['L_unstated']` (why): the part stays an inductor of
    unknown value, assumed by the readers and asked for (haslam.circuit.resolve). A converter cannot run into a link, so an
    inductor position valued '0' on its switch pin is an unfilled field, not a link; an inductance of zero ('0nH') is one
    anywhere. A value a part number states in the other fields stands (haslam.excite.models.inductance_of)."""
    from haslam.excite.models import inductance_of
    for ref, part in nl.parts.items():
        pr = roles.parts[ref]
        t = nl.two_nets(part)
        if not t or part.dnp:
            continue
        on = None
        if pr.subtype == 'inductor_link' or pr.kind == 'inductor' and V.zero_inductance(part.value):
            on = _on_switch_pin(nl, roles, t[0], t[1], ref) or _on_switch_pin(nl, roles, t[1], t[0], ref)
        if pr.subtype == 'inductor_link':
            if not on:
                continue
            pr.kind = pr.role = 'inductor'
            pr.subtype = None
            pr.evidence = [ev('topology', f"value '{part.value}' on a converter ({on}): an unfilled value, not a link", STRONG)]
        elif not (pr.kind == 'inductor' and V.zero_inductance(part.value)):
            continue
        if inductance_of(part.value, part.text())[0] is None:
            pr.attrs['L_unstated'] = f"its value field says '{part.value}'" + (f" and it is a converter's inductor ({on})" if on else '')


_QUANTITY = {'capacitor': ('capacitance', 'F'), 'resistor': ('resistance', 'ohm'), 'inductor': ('inductance', 'H'), 'ferrite': ('impedance', 'ohm'),
             'crystal': ('frequency', 'Hz'), 'oscillator': ('frequency', 'Hz')}


def _number_for_value(nl: Netlist, roles: Roles):
    """The parts whose value field holds a part number of digits only ('742792625') or a body size ('1206') where a value belongs
    (haslam.circuit.values.order_number). What another field states is their value (`attrs['value_stated']`), then what the parts library's
    record of that number says (read by haslam.excite.models); else it is unknown: `attrs['value_unstated']` holds the values that boards fit in
    such a body, assumed by the readers and asked for (haslam.circuit.resolve)."""
    from haslam.excite.models import inductance_of
    from haslam.parts.board import passive_path
    from haslam.parts.generic import path_of
    for ref, part in nl.parts.items():
        pr = roles.parts[ref]
        if pr.kind not in _QUANTITY or part.dnp or len({p.net for p in part.active_pins()}) < 2:
            continue
        quantity, unit = _QUANTITY[pr.kind]
        reader = 'inductance' if quantity == 'impedance' else quantity
        if not V.order_number(part.value, reader):
            continue
        if quantity in ('capacitance', 'inductance'):
            said = V.field_value(part.fields, quantity)
            if said:
                pr.attrs['value_stated'] = dict(quantity=quantity, value=said[0], where=said[1])
                continue
            if passive_path(part.text()) or path_of({'capacitance': 'capacitor', 'inductance': 'inductor'}[quantity], part.text()) or quantity == 'inductance' and inductance_of(part.value, part.text())[0]:
                continue
        if quantity == 'resistance' and shunt_ohms(part.text()) is not None or \
                quantity == 'frequency' and V.frequency(' '.join(str(v) for v in part.fields.values())):
            continue
        lo, typ, hi = V.class_value(quantity, part.lib_id)
        t = nl.two_nets(part) if pr.kind == 'inductor' else None
        on = t and (_on_switch_pin(nl, roles, t[0], t[1], ref) or _on_switch_pin(nl, roles, t[1], t[0], ref))
        pr.attrs['value_unstated'] = dict(quantity=quantity, unit=unit, value=typ, lo=lo, hi=hi,
                                          why=f"its value field says '{part.value}', a part number or a body size and no {quantity}"
                                              + (f"; it is a converter's inductor ({on})" if on else ''))


def _is_power_inductor(part: Part, pr: PartRole) -> tuple[bool, float | None]:
    if pr.kind != 'inductor':
        return False, None
    h = V.inductance(part.value)
    pk = part.package
    if h is not None:
        if h < 0.1e-6:
            return False, h               # RF or filter chip inductor
        if pk.size in ('0201', '0402') and h < 1e-6:
            return False, h
        return True, h
    return pk.size not in ('0201', '0402', '0603'), None


SW_NAME = rx(r'(^|[^A-Z])(SW|LX|PH|PHASE|SW_?NODE|SWN|SWITCH_?NODE)\d?([^A-Z]|$)')
SW_NAME_NOT = rx(r'^SW\d+$|KEY|BTN|ROW|COL')
SWITCHER_SUBS = ('regulator_switching', 'pmic', 'charger')


def _sw_name(short: str) -> bool:
    """A net name that calls the net a switch node ('SW', 'LX1', '1V25_SW', 'PHASE_A'), not a key matrix line."""
    return SW_NAME.search(short) is not None and SW_NAME_NOT.search(short) is None
# class-D audio amplifiers switch their outputs; codecs, DACs and class-AB headphone or speaker amps do not
CLASS_D = rx(r'\bMAX9835\d|\bMAX9836\d|\bMAX9837\d|\bmax98357|\bTPA2\d{3}|\bTPA3\d{3}|\bPAM8\d{3}|\bTAS5\d{3}|\bTAS2\d{3}|'
             r'\bSSM2[35]\d{2}|\bNS4168|\bNS4150|\bNS4160|\bTDA8932|\bTDA7491|\bIS31AP|\bclass.?D\b')


def terminal(p) -> str | None:
    """'A' or 'K' where a diode's pin says its terminal: by its name, or, without one, by its pad's number (A and C, A and K)."""
    word = (p.fn or p.number or '').upper()
    return 'A' if word in ('A', 'ANODE', 'A1', 'A2', '+') else 'K' if word in ('K', 'C', 'CATHODE', 'K1', 'K2', '-') else None


def diode_side(part: Part, net: str, *, allow_number=True) -> str | None:
    """Return declared polarity, optionally falling back to KiCad's pad convention."""
    for p in part.pins_on(net):
        side = terminal(p)
        if side:
            return side
        if allow_number and len(part.active_pins()) == 2 and p.number in ('1', '2'):
            return 'K' if p.number == '1' else 'A'
    return None


def _catch_output(nl, roles, net, other, diode, driver):
    """Establish switching at an OUT pin from the freewheel and sense paths."""
    if (roles.parts[driver.ref].subtype != 'regulator_switching' or not OUT_PIN.match(driver.fn)
            or driver.ptype not in ('output', 'power_out')):
        return False
    rectifier = nl.parts[diode.ref]
    ret = nl.other_net(rectifier, net)
    if (ret not in roles.grounds or len(rectifier.active_pins()) != 2
            or diode_side(rectifier, net, allow_number=False) != 'K'
            or diode_side(rectifier, ret, allow_number=False) != 'A'):
        return False

    def decoupled(rail):
        return any(r == ret for _, r in roles.caps_to.get(rail, ()))

    pins = nl.parts[driver.ref].active_pins()
    supply = {p.net for p in pins if IN_PIN.match(p.fn)}
    if (len(supply) != 1 or supply & {net, other, ret} or not decoupled(next(iter(supply)))
            or not decoupled(other) or not any(p.net == ret and GND_PIN.match(p.fn) for p in pins)):
        return False
    sense = {p.net for p in pins if FB_PIN.match(p.fn)}
    return len(sense) == 1 and not sense & (supply | {net, ret}) and (
        other in sense or any(roles.parts[p.ref].kind == 'resistor' and
                              nl.other_net(nl.parts[p.ref], other) in sense for p in nl.pins(other)))


def _switch_nodes(nl: Netlist, roles: Roles, inverting: bool = False):
    g = set(roles.grounds)
    sw = {}

    def score_side(net, other, ind_ref):
        evs = []
        nv = nl.nets[net]
        sw_pins = [p for p in nv.pins if p.ref != ind_ref and SW_PIN.match(p.fn) and roles.parts[p.ref].kind in ('ic', 'module', 'transistor')]
        if sw_pins:
            evs.append(ev('pinfunction', f"switch pin {sw_pins[0].label}", STRONG + 0.5))
        fets = [p for p in nv.pins if roles.parts[p.ref].kind == 'transistor']
        if fets:
            evs.append(ev('topology', f"transistor {fets[0].ref} has a terminal on it", MODERATE + 0.5))
        diodes = [p for p in nv.pins if roles.parts[p.ref].kind == 'diode' and roles.parts[p.ref].subtype not in ('tvs', 'esd_array', 'zener')]
        if diodes:
            evs.append(ev('topology', f"rectifier {diodes[0].ref} has a terminal on it", MODERATE))
        caps = roles.caps_to.get(net, [])
        if caps:
            evs.append(ev('topology', f"{len(caps)} capacitor(s) to ground (a switch node has none)", -1.5 * min(3, len(caps))))
        pin_in = [p for p in nv.pins if roles.sem(p) == 'supply' and roles.parts[p.ref].kind in ('ic', 'module') and not SW_PIN.match(p.fn)]
        if pin_in:
            evs.append(ev('pinfunction', f"supply pin {pin_in[0].label} on it", -2.0))
        alone = [p for p in nv.pins if p.ref != ind_ref]
        # Some asynchronous regulators call their switch pin OUT. A diode
        # alone is weak evidence (clamps also occur on ordinary LC filters).
        if len(diodes) == 1 and len(alone) == 2 and not caps and not sw_pins:
            driver = next(p for p in alone if p is not diodes[0])
            if _catch_output(nl, roles, net, other, diodes[0], driver):
                evs.append(ev('topology', f"{driver.label} drives catch diode {diodes[0].ref}; "
                              f"{driver.ref} senses the filtered winding output", MODERATE))
        # a bootstrap capacitor (to a net that is not ground) rides on every switch node: it does not make the IC's
        # pin less alone with the inductor (unnamed pins: obd-solar FRICTION #45, pad-number-only imports)
        boot = [p for p in alone if roles.parts[p.ref].kind == 'capacitor' and nl.other_net(nl.parts[p.ref], net) not in g]
        rest = [p for p in alone if p not in boot]
        # (several pads of one pin, OUT and OUT of a BQ24103, are one pin)
        alone = rest[:1] if len({(p.ref, p.fn) for p in rest}) == 1 and (len(rest) == 1 or by_record(rest[0])) else alone
        sealed = [p for p in alone if roles.parts[p.ref].kind in ('ic', 'module') and isolated(nl.parts[p.ref])]
        if sealed:
            evs.append(ev('table', f"{sealed[0].label} of an isolated converter, whose switches and transformer are inside", -STRONG))
            alone = []
        if (len(alone) == 1 and roles.parts[alone[0].ref].kind in ('ic', 'module') and not caps and len(roles.caps_to.get(other, ())) >= 2
                and roles.sem(alone[0]) != 'supply'
                and (roles.sem(alone[0]) == 'supply_out' or re.search(r'REG|LX|SW|VOUT|DCDC|SMPS|BUCK', alone[0].fn))):
            evs.append(ev('topology', f"only {alone[0].label} and the inductor on this node; far end decoupled (integrated converter output)",
                          MODERATE + 1.0))
        swname = _sw_name(nv.short)
        if swname:
            evs.append(ev('name', f"name '{nv.short}'", MODERATE))
        if (PWR_NET.search(nv.short) or V.net_voltage(net)) and not swname:
            # '1V25_SW' states its converter's output and is its switch node: the switch word decides
            evs.append(ev('name', f"rail-like name '{nv.short}'", -2.5))
        # without pin names the switcher's node also holds its bootstrap capacitor (to another pin of the same IC)
        # and often a second pad of the same SW pin: neither is a second part on the node
        ics_ = {p.ref for p in alone if roles.parts[p.ref].kind in ('ic', 'module')}
        if len(ics_) == 1 and len(alone) > 1:
            ic_ = next(iter(ics_))
            ic_nets = {q.net for q in nl.parts[ic_].pins if q.net and q.net != net}
            boot = [p for p in alone if p.ref != ic_ and roles.parts[p.ref].kind == 'capacitor'
                    and nl.other_net(nl.parts[p.ref], net) in ic_nets and nl.other_net(nl.parts[p.ref], net) not in g]
            # Timing resistors can return to the switching node, just like
            # bootstrap capacitors. Only discount a local, named timing branch
            # of a recognized regulator, never a load or remote sense path.
            if swname and roles.parts[ic_].subtype in SWITCHER_SUBS:
                for p in alone:
                    if roles.parts[p.ref].kind != 'resistor':
                        continue
                    end = nl.other_net(nl.parts[p.ref], net)
                    if (end in ic_nets and re.fullmatch(r'(?:RT|FREQ|RSET)\d*', nl.nets[end].short, re.I)
                            and {q.ref for q in nl.pins(end)} == {p.ref, ic_}):
                        boot.append(p)
            mine = [p for p in alone if p.ref == ic_]
            if mine and len(mine) + len(boot) == len(alone) and not any(not unnamed(p) or p.ptype not in ('', 'passive')
                                                                        for p in mine):
                alone = mine[:1]
        if (alone and len(alone) == 1 and roles.parts[alone[0].ref].subtype in SWITCHER_SUBS and unnamed(alone[0])
                and alone[0].ptype in ('', 'passive') and not caps and (len(roles.caps_to.get(other, ())) >= 1 or swname)
                and not roles.sem(alone[0])):
            # (a far end with no capacitor of its own, its output behind a load switch, when the node's name says
            # it switches: /S2_SW)
            # an unannotated pin (Eagle, Altium or KiCad 5 import) of a switching regulator alone with the inductor
            evs.append(ev('topology', f"only unnamed pin {alone[0].label} of switching regulator {alone[0].ref} and the inductor on this node",
                          MODERATE + 1.0))
        if (alone and len(alone) == 1 and roles.parts[alone[0].ref].kind in ('ic', 'module') and not caps
                and roles.parts[alone[0].ref].subtype in SWITCHER_SUBS and not roles.sem(alone[0])):
            # a 4-switch buck-boost: the far end is also one pin of the same switching IC (plus its bootstrap cap)
            far = [q for q in nl.nets[other].pins if q.ref != ind_ref and not (roles.parts[q.ref].kind == 'capacitor'
                   and nl.other_net(nl.parts[q.ref], other) not in g)] if other in nl.nets else []
            if len(far) == 1 and far[0].ref == alone[0].ref and not roles.caps_to.get(other):
                evs.append(ev('topology', f"both ends of the inductor are lone pins of switching regulator {alone[0].ref} "
                                          f"({alone[0].label}, {far[0].label}): a 4-switch buck-boost", MODERATE + 1.0))
        reg = sorted({p.ref for p in alone if roles.parts[p.ref].subtype in SWITCHER_SUBS})
        rect = [p for p in diodes if (lambda o: o in g or bool(o and o != other and roles.caps_to.get(o)))(
            nl.other_net(nl.parts[p.ref], net))]
        # A ground clamp on a named output is also consistent with an LC
        # filter. Only the freewheel and feedback test above proves that case.
        named_out = any(p.ref in reg and OUT_PIN.match(p.fn) for p in alone)
        if named_out:
            rect = [p for p in rect if nl.other_net(nl.parts[p.ref], net) not in g]
        if len(reg) == 1 and rect and not caps and not sw_pins:
            # a switching regulator, its rectifier (to ground, or to a decoupled net) and its inductor meet on a net
            # without a capacitor to ground, including unnamed switch pins
            evs.append(ev('topology', f"switching regulator {reg[0]}, rectifier {rect[0].ref} and the inductor meet on it, "
                                      f"no capacitor to ground", MODERATE + 1.0))
        if net in g:
            evs.append(ev('topology', 'ground', -10))
        return sum(e.weight for e in evs), evs

    def low_side_only(net, other, ind_ref):
        """Whether the inductor's node `net` has no way to commutate: no IC or module pin on it (a switcher holds its
        switches inside), and every transistor on it switches to ground with no rectifier out of it (a diode's anode
        on it, its cathode off ground and off the inductor's far end) and no transistor from a supply into it. A
        low-side FET into an inductor (n1kdo's 2N7000 pulling a choked open-drain line, a relay or solenoid driver)
        then has no input path: it is a switched inductive load, not a converter, and its far end no rail."""
        pins = [p for p in nl.nets[net].pins if p.ref != ind_ref]
        if any(roles.parts[p.ref].kind in ('ic', 'module') for p in pins):
            return False
        qs = sorted({p.ref for p in pins if roles.parts[p.ref].kind == 'transistor'})
        if not qs:
            return False
        for q in qs:
            part_q = nl.parts[q]
            by = {p.fn: p.net for p in part_q.active_pins() if p.fn}
            if ('D' in by or 'S' in by) or ('C' in by or 'E' in by):
                mains = {by.get(k) for k in ('D', 'S', 'C', 'E')} - {None, net}
            else:
                ns = set(part_q.nets) - {net}
                mains = {n for n in ns if n in g} if len(ns) == 2 else ns
            if not mains or any(m not in g for m in mains):
                return False
        for p in pins:
            pr_ = roles.parts[p.ref]
            if pr_.kind == 'diode' and pr_.subtype not in ('tvs', 'esd_array', 'zener'):
                o = nl.other_net(nl.parts[p.ref], net)
                side = next((terminal(q) or (('K' if q.number == '1' else 'A') if len(nl.parts[p.ref].active_pins()) == 2 else None)
                             for q in nl.parts[p.ref].pins_on(net)), None)
                if side != 'K' and o is not None and o not in g and o != other:
                    return False
        return True

    for ref, part in nl.parts.items():
        pr = roles.parts[ref]
        ok, h = _is_power_inductor(part, pr)
        if not ok or part.dnp:
            continue
        t = nl.two_nets(part)
        if t and inverting and (t[0] in g) != (t[1] in g):
            # an inverting buck-boost: the inductor runs from the switch node to ground, and the switch IC's own
            # ground pins sit on the negative rail it makes (LMR51430 as -12 V inverter: GND on -12V, L SW-PGND)
            n, o = (t[1], t[0]) if t[0] in g else (t[0], t[1])
            swics = {p.ref for p in nl.nets[n].pins if p.ref != ref and SW_PIN.match(p.fn)
                     and roles.parts[p.ref].kind in ('ic', 'module')}
            ics = {x for x in swics if inverting_ic(nl, roles, x)}
            d_, neg_ = inverting_rectifier(nl, roles, n, ref) if swics and not ics else (None, None)
            dual = None
            if swics and not ics and not d_ and cells_flag("HASLAM_CELLS_DUALRAIL", inverting):
                dual = next(((x, inverting_output(nl, roles, x, n)) for x in sorted(swics)
                             if inverting_output(nl, roles, x, n)), None)
            s, evs = score_side(n, o, ref)
            if (ics or d_ or dual) and s >= 2.0:
                ic = sorted(ics or swics)[0] if not dual else dual[0]
                why = (f"{ic}'s ground pins on '{nl.nets[inverting_ic(nl, roles, ic)].short}', not a ground" if ics else
                       f"rectifier {d_} from the switch node (cathode) to '{nl.nets[neg_].short}' (anode)" if d_ else
                       f"{ic}'s negative output on '{nl.nets[dual[1]].short}' (a dual +/- rail IC's inverting half)")
                evs = [ev('topology', f"one end of power inductor {ref} ({part.value}), the other on ground", 1.0),
                       ev('topology', f"{why}: an inverting buck-boost", MODERATE)] + evs
                sw.setdefault(n, dict(kind='inductor', inductors=[], evidence=evs, score=s, inverting=True))['inductors'].append(ref)
            continue
        if not t or any(n in g for n in t):
            continue
        sa, ea = score_side(t[0], t[1], ref)
        sb, eb = score_side(t[1], t[0], ref)
        (s, evs, net, other) = (sa, ea, t[0], t[1]) if sa >= sb else (sb, eb, t[1], t[0])
        both = min(sa, sb) >= 2.5      # 4-switch buck-boost: both ends switch
        if s >= 2.0 and not both and low_side_only(net, other, ref):
            continue
        if s >= 2.0:
            evs = [ev('topology', f"one end of power inductor {ref} ({part.value})", 1.0)] + evs
            sw.setdefault(net, dict(kind='inductor', inductors=[], evidence=evs, score=s))['inductors'].append(ref)
            if both:
                (s2, e2, n2) = (sb, eb, t[1]) if net == t[0] else (sa, ea, t[0])
                sw.setdefault(n2, dict(kind='inductor', inductors=[], evidence=[ev('topology', f"other end of {ref}, also switched", 1.0)] + e2,
                                       score=s2))['inductors'].append(ref)
    # discrete half-bridge midpoints: two transistors, one to a rail-ish net, one to ground or a low-ohm shunt to ground
    shunt_to_g = {}
    for ref, part in nl.parts.items():
        if roles.parts[ref].kind == 'resistor':
            o = V.resistance(part.value)
            t = nl.two_nets(part)
            if o is not None and 0 < o <= 0.2 and t:
                for k in (0, 1):
                    if t[1 - k] in g:
                        shunt_to_g[t[k]] = ref
    for net, nv in nl.nets.items():
        if net in g or net in sw:
            continue
        # a transistor whose pin on the node is its gate or base only drives from it (coil gun's 2N2222 base on a
        # phototransistor's collector): it switches no current through the node, so it is no leg of a half-bridge
        qs = sorted({p.ref for p in nv.pins if roles.parts[p.ref].kind == 'transistor'
                     and (p.fn or '').upper() not in ('G', 'B', 'GATE', 'BASE')})
        if len(qs) < 2:
            continue
        lo, hi = [], []
        for q in qs:
            others = nl.parts[q].nets - {net}
            if others & g or others & set(shunt_to_g):
                lo.append(q)
            elif any(roles.caps_to.get(o) for o in others):
                hi.append(q)
        if lo and hi:
            # power-stage evidence: an inductor or a connector on the node, a shunt in the return, a driver IC
            # on the gates, or power packages (logic pairs and level shifters have none)
            ind = [p.ref for p in nv.pins if roles.parts[p.ref].kind == 'inductor']
            con = [p.ref for p in nv.pins if roles.parts[p.ref].kind in ('connector',)]
            shunt = any(o in shunt_to_g for q in lo for o in nl.parts[q].nets - {net})
            pkg = all(re.search(r'TO-?220|TO-?252|TO-?263|D2?PAK|PowerPAK|PowerDI|LFPAK|DFN.?5x6|PG-?HSOF|TDSON|SuperSO|SO-?8|SOIC-8|'
                                r'DirectFET|PQFN|VSONP|HSOF|Q5A|DQJ|SON5x6|TOLL', nl.parts[q].lib_id, re.I) for q in hi[:1] + lo[:1])
            # a driver drives a gate: an IC pin on one of the transistors' other nets that is not a ground or supply
            # pin, nor an enable a record names, which is an input (a switching regulator's ground or EN pin on a level shifter's source is no gate drive)
            drv = False
            for q in hi[:1] + lo[:1]:
                for gn in nl.parts[q].nets - {net} - g:
                    for p in nl.pins(gn):
                        if roles.parts[p.ref].kind == 'ic' and roles.parts[p.ref].subtype in ('gate_driver', 'motor_driver', 'regulator_switching') \
                                and roles.sem(p) not in ('ground', 'supply', 'supply_out') and not (by_record(p) and EN_PIN.match(p.fn)):
                            drv = True
            power = ind or shunt or drv or pkg or (con and pkg)
            if not power:
                continue
            evs = [ev('topology', f"{hi[0]} to a decoupled net and {lo[0]} to ground share this node", STRONG)]
            evs.append(ev('topology', 'power stage: ' + ', '.join(x for x, y in (('inductor on the node', ind), ('shunt in the return', shunt),
                                                                                   ('gate driver', drv), ('power packages', pkg)) if y), MODERATE))
            if any(SW_PIN.match(p.fn) or p.fn in ('S', 'D') for p in nv.pins):
                evs.append(ev('pinfunction', 'drain/source pins on the node', 0.5))
            if roles.caps_to.get(net):
                evs.append(ev('topology', 'capacitors to ground on the node', -2.0))
            if (PWR_NET.search(nv.short) or V.net_voltage(net)) and not _sw_name(nv.short):
                evs.append(ev('name', f"rail-like name '{nv.short}' (a supply the transistors switch or shift from, not a midpoint)", -2.5))
            s = sum(e.weight for e in evs)
            if s >= 2.0:
                sw[net] = dict(kind='half_bridge', transistors=qs, high=hi, low=lo, evidence=evs, score=s)
    # integrated half-bridge stages (GaN/Si power stages): a switch pin with no inductor on its net, on an IC
    # that also has a decoupled supply input and a ground
    for ref, part in nl.parts.items():
        pr = roles.parts[ref]
        if pr.kind != 'ic':
            continue
        if pr.subtype in ('fpga', 'mcu', 'memory', 'logic', 'regulator_module', 'interface', 'phy', 'sensor'):
            continue
        for p in part.active_pins():
            if not re.match(r'^(SW\d?|PH|PHASE\d?|VSW|OUT_?SW|SW_?OUT|VPH|HSW|SW_?NODE)$', p.fn) or p.net in g or p.net in sw \
                    or roles.caps_to.get(p.net):
                continue
            if any(roles.parts[q.ref].kind == 'inductor' for q in nl.pins(p.net)):
                continue
            if not any(q.ref != ref for q in nl.pins(p.net)):
                continue          # a module's internal switch node brought out to pads only
            vin = [q for q in part.active_pins() if (IN_PIN.match(q.fn) or re.match(r'^P?VIN', q.fn)) and roles.caps_to.get(q.net)]
            if vin and any(q.net in g for q in part.active_pins()):
                sw[p.net] = dict(kind='bridge_output', ic=ref, evidence=[ev('pinfunction', f"switch pin {p.label} with no inductor; supply {vin[0].label} decoupled (integrated half-bridge)", STRONG)],
                                 score=STRONG)
    # integrated bridges: output pins of motor drivers / class-D amplifiers
    for ref, part in nl.parts.items():
        pr = roles.parts[ref]
        if pr.kind != 'ic' or pr.subtype not in ('motor_driver', 'audio_amp', 'gate_driver'):
            continue
        if pr.subtype == 'audio_amp' and not CLASS_D.search(kind_words(part)):
            continue          # a DAC, codec or class-AB amp: its outputs are linear, there is no commutation
        for p in part.pins:
            if not p.net or p.net in g or p.net in sw:
                continue
            if BRIDGE_OUTPUT.fullmatch(p.fn):
                if pr.subtype == 'gate_driver' and not re.match(r'^(SH|PH)', p.fn):
                    continue
                sw[p.net] = dict(kind='bridge_output', ic=ref, evidence=[ev('pinfunction', f"bridge output pin {p.label} of {pr.subtype}", STRONG)],
                                 score=STRONG)
    # an in-line phase shunt (<= 0.2 ohm) carries the switch node on to its far side
    for net, d in list(sw.items()):
        for p in nl.pins(net):
            if roles.parts[p.ref].kind != 'resistor':
                continue
            o = V.resistance(nl.parts[p.ref].value)
            far = nl.other_net(nl.parts[p.ref], net)
            if o is not None and 0 < o <= 0.2 and far and far not in g and far not in sw and not roles.caps_to.get(far):
                sw[far] = dict(kind=d['kind'] + '_via_shunt', via=p.ref, of=net, ic=d.get('ic'),
                               evidence=[ev('topology', f"far side of in-line shunt {p.ref} from switch node '{nl.nets[net].short}'", STRONG)],
                               score=STRONG)
    roles.switch_nodes = sw
    for net, d in sw.items():
        roles.nets[net] = NetRole(net, 'switch_node', d['kind'], confidence(d['evidence'], prior=-1.0), d['evidence'], attrs={k: v for k, v in d.items() if k not in ('evidence',)})


# ------------------------------------------------------------------------------- rails
INT_OUT_PIN = rx(r'^\d+(\.\d+)?V\d*_?OUT$|^\d+V\d+$|^VREG(_?OUT)?$|^REG\d+$|^V?LDO\d?$|^VCAP\w*|^LDO_?OUT\w*|^REG_?OUT\w*|^VDD_?CORE$|^VCORE$|^DCPL\w*|^VCP$|'
                  r'^CP_?OUT$|^VDD_?OUT$|^V_?REG$|^VREG_VOUT$|^VDD_?(1V\d|1V|2V5|1P\d)\w*_?OUT$|^AVDD_?OUT$|^VINT\w*|^VDD_?INT\w*|^BYP\w*$|^VL$')
# a differential input (VIN+, IN-, SENSE+, CS-) is a measurement pin even where a library types it power_in
DIFF_IN_PIN = rx(r'^(V?IN[+-]|[+-]V?IN|V?IN[PN]|SENSE[+-PN]|[+-]SENSE|CS[+-PN]|RS[+-]|ISENSE[+-PN]?|SNS[+-PN]|I?SNS[PN])$')
# the feed and the returns of a converter module
FEED_PIN = rx(r'^(V_?IN[+-]|[+-]V_?IN)$')
# a rail-like name with a control suffix is a control line: 12V0_OUT_EN, VBUS_DET, 3V3_PG
CTRL_SUFFIX = rx(r'[_-](N?EN|ENABLE|N?PG|PGOOD|PWRGD|POK|OK|GOOD|FAULT|FLT|ALERT|OFF|CTRL|CTL|SEL|DET|STAT|STATUS|INT|IRQ|MON|SENSE|SNS|'
                 r'ADC|DIV|FB|BTN)$')
# a signal or control word as a whole token of a net name, or glued after PWR/POWER or ending a token
# (PWRSTAT, PWRKEY, NETSTAT, SIMRST): the net carries that signal, and a voltage in the same name is its
# level (PWRSTAT_5V, RI_5V, SDA_5V: a level-shifted signal), not a supply. A name led by a supply word
# (VCC_CLK, VDD_TX, 3V3_LED) is a supply of that block; trailing control words are CTRL_SUFFIX's.
SIGNAL_TOKEN = rx(r'^(\w*STAT|STATUS|\w*KEY|N?RI|RING|DTR|DSR|DCD|N?CTS|N?RTS|U?TXD?\d?|U?RXD?\d?|N?RST\w*|\w+RST|'
                  r'N?RESET\w*|PWM\d*|SDA\d*|SCL\d*|MISO|MOSI|SCK|SCLK|N?CS\d?|CLK\w*|IRQ\w*|N?EN|ENABLE|N?PG|PGOOD|ALERT\w*|'
                  r'N?FAULT\w*|DATA\d*|GPIO\w*|IO\d+|BTN\w*|BUTTON\w*|WAKE\w*|SIG|DET|MODE\d?|SEL\d?|DIN|DOUT|SDI|SDO|'
                  r'PWR(EN|ON|OFF|OK|GD|GOOD|BTN|SW|DWN|DN)|POWER(EN|ON|OFF|OK|GOOD|BTN))$')
SUPPLY_LEAD = rx(r'^(\+|-?\d+(\.\d+)?V|\d+V\d|P\d+V|V(CC|DD|BAT|BUS|IN|SYS|IO|CORE|REG|MOT|SUP|AUX|LOGIC|LED|USB|DRV|PP)|[ADP]V(DD|CC)|V_)')


def signal_word(short: str) -> str | None:
    """The signal word a net name carries ('PWRSTAT' in 'PWRSTAT_5V', 'RI' in 'RI_5V'), or None. A name
    led by a supply word is a block's supply (VCC_CLK), not a signal."""
    s = short.rsplit('/', 1)[-1].strip().upper()
    if not s or SUPPLY_LEAD.match(s):
        return None
    for tok in re.split(r'[^A-Z0-9]+', s):
        if tok and SIGNAL_TOKEN.match(tok):
            return tok
    return None
# logic pin names: a power type on one of these is a library error (EN or GPIO typed power_in)
SIGNAL_PIN = rx(r'^(GPIO\w*|IO\d+\w*|P[A-K]\d{1,2}(\W\w*)?|P\d[._]\d+\w*|SDA\w*|SCL\w*|MOSI|MISO|SCK|SCLK|COPI|CIPO|N?CS\d?|NSS|'
                r'TXD?\d?|RXD?\d?|RTS|CTS|INT\w*|IRQ\w*|PWM\w*|D\d{1,2}|A\d|EN\w*|SHDN\w*|N?RST\w*|RESET\w*|MODE\d?|SEL\d?|'
                r'N?PG|PGOOD|POK|N?FAULT\w*|ALERT\w*|STAT\w*|LED\d?|DATA\w*|DIN|DOUT|SDI|SDO|CLK\w*|ADDR\w*|WP|HOLD|DIR|STEP)$')
LOGIC_TYPES = ('input', 'output', 'bidirectional', 'tri_state', 'open_collector', 'open_emitter')
SUPPLY_OUT_SUBS = ('regulator_linear', 'regulator_switching', 'regulator_module', 'pmic', 'charger', 'charge_pump', 'load_switch')


def no_supply(roles, p) -> bool:
    """Whether a pin that a record calls an output is a switch or a drive, not a supply: a supply's output has a capacitor to ground,
    and a net without one that holds an inductor or a rectifier is a switch node (the OUT of an LM2574 or L6599), one with a gate or base on
    it, directly or behind one resistor, a drive (the OUT of a UC3845). A module and a load switch have no switch node:
    their output feeds the diode or the inductor (an OR-ing diode, the next converter). A pad that nothing else is on supplies nothing."""
    nl = roles.nl
    if not by_record(p) or not p.net or p.net in roles.grounds or roles.caps_to.get(p.net):
        return False
    if all(q.ref == p.ref for q in nl.pins(p.net)):
        return True
    if roles.parts[p.ref].subtype not in ('regulator_module', 'load_switch') and any(
            roles.parts[q.ref].kind == 'inductor' or roles.parts[q.ref].kind == 'diode' and roles.parts[q.ref].subtype not in ('tvs', 'esd_array', 'zener', 'led')
            for q in nl.pins(p.net)):
        return True
    nets = {p.net} | {o for q in nl.pins(p.net) if roles.parts[q.ref].kind == 'resistor' and (o := nl.other_net(nl.parts[q.ref], p.net)) and o not in roles.grounds}
    return any(roles.parts[q.ref].kind == 'transistor' and (q.fn or '').upper() in ('G', 'B', 'GATE', 'BASE') for n in nets for q in nl.pins(n))


def own_supply(roles, p) -> bool:
    """Whether a supply pin that a record names (VCC of an LM5116) is one the part makes for itself: the part has an input pin on another
    net, and on this one are only its capacitors, resistors and bootstrap diode. Its volts are the part's, no rail's of the board."""
    if not by_record(p) or not p.net or p.net in roles.grounds or re.match(r'^(P?V_?IN|A?VIN)', p.fn):
        return False
    nl = roles.nl
    return any(re.match(r'^P?VIN\d?$', q.fn) and q.net and q.net != p.net for q in nl.parts[p.ref].active_pins()) and \
        all(q.ref == p.ref or roles.parts[q.ref].kind in ('capacitor', 'resistor', 'diode', 'test_point') for q in nl.pins(p.net))


# a mains module's input pin: AC/L, AC(N), L, NEUTRAL
AC_PIN = rx(r'^~|^(AC|L|N|LINE|LIVE|NEUT\w*)(?![A-Z0-9])|^AC[_-]?(L|N|IN)')


def mains_pin(roles, p) -> bool:
    """Whether a pin takes the alternating mains: an input pin of a module whose record is fed from it."""
    return bool(AC_PIN.match(p.fn or p.number or '') and limits(part_number_text(roles.nl.parts[p.ref])).get('ac_input'))


def _module_side(roles, part) -> tuple[set, set]:
    """({pin functions of an isolated module that are the return of its output}, {those that hold a voltage against it}):
    the common pin of two outputs; else VOUT-, or VOUT+ where that is the one on a ground (a negative rail)."""
    fns = {p.fn for p in part.pins}
    if 'COM' in fns:
        return {'COM'}, {'VOUT+', 'VOUT-'}
    on = {p.fn for p in part.pins if p.net and p.net in (roles.grounds or ())}
    return ({'VOUT+'}, {'VOUT-'}) if 'VOUT+' in on and 'VOUT-' not in on else ({'VOUT-'}, {'VOUT+'})


def module_return(roles, p) -> bool:
    """Whether a pin is the return of an isolated module's output, which is no rail, whatever net it is on."""
    part = roles.nl.parts[p.ref]
    return p.fn in ('VOUT+', 'VOUT-', 'COM') and bool(limits(part_number_text(part)).get('isolated')) and p.fn in _module_side(roles, part)[0]


def module_out(roles, p) -> bool:
    """Whether a pin is an output of an isolated module by its record that holds a voltage against its return."""
    part = roles.nl.parts[p.ref]
    return p.fn in ('VOUT+', 'VOUT-') and bool(limits(part_number_text(part)).get('isolated')) and p.fn in _module_side(roles, part)[1]


def module_vout(roles, p) -> tuple[float, str] | None:
    """(V, data sheet) that an isolated module holds on an output pin by its record's fixed output. A net's volts are to
    ground, so only where the module's own return is on a ground: outputs stacked on one another, or floating, are left open."""
    part = roles.nl.parts[p.ref]
    lim = limits(part_number_text(part)) if p.fn in ('VOUT+', 'VOUT-') else {}
    if not lim.get('isolated') or 'vout_fixed' not in lim:
        return None
    ret, out = _module_side(roles, part)
    if p.fn not in out or not any(q.fn in ret for q in part.pins) or any(q.fn in ret and q.net not in (roles.grounds or ()) for q in part.pins):
        return None
    v, src = lim['vout_fixed']
    return (-(lim.get('vout_negative') or (v,))[0], src) if p.fn == 'VOUT-' else (v, src)


def pin_sem(roles, p) -> str | None:
    """What a pin is, by its name first, its electrical type second, its name's weaker forms last:
    'ground', 'supply', 'supply_out', 'analog', 'signal' or None. Library types are often wrong, so a
    strong name outvotes a contradicting type: VIN typed input is a supply; EN, a GPIO or a VIN+
    differential input typed power_in is not; a power_out pin named TXD is a signal."""
    fn = p.fn
    pr = roles.parts.get(p.ref)
    kind, sub = (pr.kind, pr.subtype) if pr else ('unknown', None)
    if mains_pin(roles, p):
        return None              # neither a DC supply nor a signal
    if GND_PIN.match(fn) and fn not in ('COM', 'SUB', 'PAD', 'EP', 'TAB'):
        if p.net not in roles.grounds and re.match(r'^(V-|-VS|VEE|V_?NEG|[A-Z]{0,2}VSS\w*)$', fn, re.I) and \
                p.ptype in ('power_in', 'passive', ''):
            return 'supply'      # a negative supply pin on a rail (an op-amp's V- on -12 V), not a ground
        return 'ground'
    if FEED_PIN.match(fn) or fn in ('VOUT+', 'VOUT-', 'COM'):
        lim = limits(part_number_text(roles.nl.parts[p.ref]))
        if 'vin' in lim or lim.get('isolated'):
            # a converter by its record: VIN+ is what feeds it, VIN- and its output's return are the grounds of its two sides
            if FEED_PIN.match(fn) and '+' in fn:
                return 'supply'
            if (FEED_PIN.match(fn) or module_return(roles, p)) and (p.net in (roles.grounds or ()) or _unannotated_pin_sem(p.net or '') == 'ground'):
                return 'ground'
            if module_return(roles, p) or FEED_PIN.match(fn):
                return None              # a return on a net that nothing calls a ground (a floating input) is no rail either
            if fn in ('VOUT+', 'VOUT-'):
                return 'supply_out'
    if DIFF_IN_PIN.match(fn) and kind == 'ic' and sub not in POWER_SUBS:
        return 'analog'
    if p.ptype == 'power_out' and kind in ('ic', 'module') and sub in SUPPLY_OUT_SUBS and not re.match(r'^(P?VIN\w*|AVIN|VI|IN\d?)$', fn):
        return 'supply_out'      # a PMIC's or charger's VSYS / VBAT typed power_out is its output, whatever the name says
    if SUPPLY_PIN.match(fn):
        return 'signal' if own_supply(roles, p) and _unannotated_pin_sem(p.net) != 'supply' else 'supply'
    if re.match(r'^\+?\d+V\d*$|^\+?\d+(\.\d+)?V$', fn, re.I):
        # '3V3', '5V', '+1.8V': a module's or IC's supply pin by its voltage; an output only when typed so
        return 'supply_out' if p.ptype == 'power_out' else 'supply'
    if kind in ('ic', 'module') and (INT_OUT_PIN.search(fn) or OUT_PIN.match(fn) and (sub in SUPPLY_OUT_SUBS or by_record(p))):
        return 'signal' if no_supply(roles, p) else 'supply_out'
    if SIGNAL_PIN.match(fn):
        return 'signal'
    if p.ptype == 'power_in':
        return 'ground' if GND_PIN.match(fn) else 'supply'
    if p.ptype == 'power_out':
        return 'supply_out'
    if p.ptype in LOGIC_TYPES:
        return 'signal'
    if PWR_PIN.match(fn) or IN_PIN.match(fn):
        return 'supply'
    if GND_PIN.match(fn):
        return 'ground'
    if unnamed(p) and not p.ptype and kind in ('ic', 'module', 'oscillator') and p.net:
        return _unannotated_pin_sem(p.net) or _unannotated_pin_topology(roles, p.net, sub)
    return None


def _unannotated_pin_topology(roles, net, sub=None) -> str | None:
    """A pin with neither name nor type on a net whose name says nothing (a numbered net, `Net-(U3-Pad5)`): what the
    net does decides. On a ground (roles.grounds, found by topology when names fail) it is a ground pin; on a net with
    two or more capacitors to ground it is a supply pin (decoupled), except on a regulator, charger or driver (POWER_SUBS),
    whose decoupled pins may be outputs. One capacitor alone is left undecided: a
    soft-start, reference or compensation pin looks the same. Needs the ground and capacitor index (infer_roles
    clears the pin-semantics cache once they exist)."""
    if net in (roles.grounds or ()):
        return 'ground'
    if sub in POWER_SUBS:
        # a regulator's, charger's or driver's pin on a decoupled net may be its output or its sense of the output, not a
        # supply input (an MP2322's unnamed VOUT pin on +3V3 made it a load of its own rail, taking its loads' decaps):
        # the converter code finds input and output by topology (structures._vin_pins, _out_pins)
        return None
    caps = (getattr(roles, 'caps_to', None) or {}).get(net) or ()
    if len(caps) >= 2 and net not in (getattr(roles, 'switch_nodes', None) or {}):
        return 'supply'
    return None


def _unannotated_pin_sem(net) -> str | None:
    """A pin with neither name nor type: its board was never updated from a schematic (KiCad 5 boards,
    Eagle and other imports; about 57% of the open-hardware corpus). Its net's name decides, as a designer
    reading the layout would: an IC pad on GND is a ground pin, one on +3V3 or VCC_IO a supply pin. Net
    names only, never rail detection, which itself asks pin semantics."""
    leaf = net.rsplit('/', 1)[-1].strip() or net
    if CHASSIS_NET.search(leaf):
        return None
    if GND_NET.search(leaf):
        return 'ground'
    if PWR_NET.match(leaf) and not CTRL_NET.search(leaf) and not CTRL_SUFFIX.search(leaf) and not _sw_name(leaf.upper()) \
            and not signal_word(leaf):
        return 'supply'          # ('1V25_SW' names its converter's output voltage but is the switch node; PWRSTAT_5V a signal)
    return None


POWER_SUBS = ('regulator_linear', 'regulator_switching', 'regulator_module', 'pmic', 'charger', 'charge_pump', 'load_switch',
              'gate_driver', 'motor_driver', 'audio_amp')
SENSE_NAME = rx(r'SENSE|SNS|KELVIN|(^|[^A-Z])K(ELV)?$|_MON$|MONITOR|MEAS|_DIV$|DIVIDER|_ADC$|ADC_|_FB$|^FB_|VFB|_REF$|REF_')


def _low_ohm(nl, roles, ref):
    """Whether ref is a resistor of at most 1 Ohm, a current's path and no signal's."""
    ohm = V.resistance(nl.parts[ref].value) if roles.parts[ref].kind == 'resistor' else None
    return ohm is not None and ohm <= 1.0


def _to_ground(nl, roles, net, ref, grounds):
    """Whether the fitted part ref ties `net` to ground through at most 1 Ohm."""
    part = nl.parts[ref]
    return not part.dnp and bool(nl.two_nets(part)) and _low_ohm(nl, roles, ref) and nl.other_net(part, net) in grounds


def _rails(nl: Netlist, roles: Roles):
    g = set(roles.grounds)

    def powered_pins(pins):
        return [p for p in pins if roles.parts[p.ref].kind in ('ic', 'module', 'oscillator', 'led') and roles.sem(p) in ('supply', 'supply_out')]
    sw = set(roles.switch_nodes)
    pd_ctrl = any(re.search(r'FUSB30|STUSB|HUSB\d|CYPD|TPS6598|IP2721|CH224|AP33771|PD controller', p.text(), re.I) for p in nl.parts.values())
    for net, nv in nl.nets.items():
        if net in g or net in sw or nv.nn.unconnected:
            continue
        s = nv.short
        evs = []
        # a signal word in the name (PWRSTAT, RI_5V, SDA_5V) voids the name's supply evidence: its 'PWR' or
        # '5V' names the signal's level or subject, not a supply
        sigw = signal_word(s)
        name = bool(PWR_NET.search(s)) and not GND_ANY.search(s) and not sigw
        # a rail name only by its voltage suffix: Adafruit/Antmicro name level-shifted logic '<signal>_3V'
        # (SCK_3V, TFTCS_3V, LCD_DATA1_5V were rails at exactly 0.5, the bare name evidence)
        sfx = PWR_SUFFIX.match(s) if name and not PWR_NET_BASE.search(s) else None
        if sfx and SUPPLY_TOKEN.search(sfx.group(1)):
            sfx = None
        # ... unless the net carries bulk evidence a signal never has (TYPE_C_UART_5V: 5 caps, a pour)
        if sfx and (CTRL_NET.search(sfx.group(1)) or name_iface(sfx.group(1))[0] or CLOCK_NET.search(sfx.group(1))) \
                and not len(roles.caps_to.get(net, [])) >= 2:
            name = False
        sfx = sfx and LOGIC_SUFFIX.search(s)
        weak = bool(PWR_WEAK.search(s)) and not sigw
        vname = V.net_voltage(net)
        if name:
            evs.append(ev('name', f"name '{s}' matches a rail pattern" + (" by its voltage suffix" if sfx else ""),
                          MODERATE if sfx else MODERATE + 1.0))
        elif weak:
            evs.append(ev('name', f"name '{s}' contains a supply word", WEAK))
        if vname and not name and not sigw:
            evs.append(ev('name', f"name '{s}' states a voltage ({vname[1]})", WEAK))
        cls = nv.netclass.upper()
        rail_cls = bool(RAIL_CLASS_EXPLICIT.search(cls))
        if rail_cls:
            evs.append(ev('netclass', f"net class '{nv.netclass}' names power", STRONG))
        elif RAIL_CLASS.search(cls) and 'DEFAULT' != cls:
            evs.append(ev('netclass', f"net class '{nv.netclass}'", MODERATE))
        pins = nv.pins
        # a power_out pin makes a source only on an IC or module: library symbols of connectors, fuses
        # and resistors carry power_out pins too (suite run, docs/topics/physics/suite-physics-results.md)
        p_out = [p for p in pins if p.ptype == 'power_out' and roles.sem(p) == 'supply_out' and roles.parts[p.ref].kind in ('ic', 'module')]
        # nor is one held to ground by a sense resistor a supply (a motor driver's SENSE pin, typed power_out): a rail at
        # any voltage would drive amps into it. The DC plan put 5 V across 0.1 Ohm, 50 A, on five such pins of one board
        if p_out and any(_to_ground(nl, roles, net, p.ref, g) for p in pins):
            p_out = []
        diff_in = [p for p in pins if roles.sem(p) == 'analog' and DIFF_IN_PIN.match(p.fn)]
        p_in = [p for p in pins if p.ptype == 'power_in' and roles.sem(p) == 'supply' and
                roles.parts[p.ref].kind in ('ic', 'module', 'oscillator', 'led', 'crystal')]
        n_in_parts = len({p.ref for p in p_in})
        reg_out = [p for p in pins if OUT_PIN.match(p.fn) and not module_return(roles, p) and (module_out(roles, p) or not no_supply(roles, p) and
                   (by_record(p) or roles.parts[p.ref].subtype in ('regulator_linear', 'regulator_switching', 'regulator_module', 'pmic', 'charger', 'charge_pump')))]
        # (an EN that only a record names, tied to +2V5: the net's name still says a supply where the net also pulls other signals up)
        pulls = len({o for p in pins if roles.parts[p.ref].kind == 'resistor' and (o := nl.other_net(nl.parts[p.ref], net)) and o not in g}) >= 2
        name_pin_in = [p for p in pins if roles.parts[p.ref].kind in ('ic', 'module', 'oscillator') and p.ptype != 'power_in'
                       and (roles.sem(p) == 'supply' or pulls and by_record(p) and _unannotated_pin_sem(net) == 'supply')]
        caps = roles.caps_to.get(net, [])
        int_out = [p for p in pins if roles.parts[p.ref].kind in ('ic', 'module') and INT_OUT_PIN.search(p.fn) and not p_out]
        if int_out and caps:
            evs.append(ev('pinfunction', f"IC supply-output pin {int_out[0].label} with a capacitor (internal regulator)", STRONG))
            p_out = int_out
        if p_out and not int_out:
            evs.append(ev('pintype', f"power_out pin {p_out[0].label}", STRONG))
        if reg_out and not p_out:
            evs.append(ev('pinfunction', f"regulator output pin {reg_out[0].label}", STRONG))
        if p_in:
            evs.append(ev('pintype', f"power_in pins on {n_in_parts} part(s) ({p_in[0].label})", MODERATE + min(1.0, 0.3 * (n_in_parts - 1))))
        elif name_pin_in:
            evs.append(ev('pinfunction', f"supply-named pins ({name_pin_in[0].label})", MODERATE))
        # a converter module has its input capacitor inside: the pin its record names VIN is on a supply without one on the board (behind a filter inductor)
        module_in = [p for p in pins if by_record(p) and roles.parts[p.ref].subtype == 'regulator_module' and IN_PIN.match(p.fn) and
                     any(q.ref != p.ref for q in pins)]
        if module_in and not caps:
            evs.append(ev('pinfunction', f"input pin {module_in[0].label} of a converter module, whose capacitor is inside", STRONG))
        if caps:
            evs.append(ev('topology', f"{len(caps)} capacitor(s) to ground", min(2.4, 0.6 * len(caps))))
        # names absent (pad-number pins on a numbered net): a decoupled net carrying a regulator's pin is its input or
        # its output, a rail either way; a decoupled net on a connector is a power entry (name-audit gate 3)
        reg_pin = [p for p in pins if roles.parts[p.ref].subtype in POWER_SUBS and unnamed(p) and not p.ptype]
        if len(caps) >= 2 and reg_pin and not (p_out or reg_out or p_in or name_pin_in):
            evs.append(ev('topology', f"decoupled pin {reg_pin[0].label} of {roles.parts[reg_pin[0].ref].subtype} "
                                      f"{reg_pin[0].ref} (its input or output)", MODERATE))
        fed_rail = False
        feed = [p for p in pins if (roles.parts[p.ref].kind in ('diode', 'fuse', 'ferrite') or roles.parts[p.ref].subtype in LINKS)
                and roles.parts[p.ref].subtype not in
                ('tvs', 'esd_array', 'zener', 'led') and len(nl.parts[p.ref].nets) == 2]
        if (name or weak) and feed:
            o = nl.other_net(nl.parts[feed[0].ref], net)
            if o and (roles.caps_to.get(o) or PWR_NET.search(nl.nets[o].short)):
                evs.append(ev('topology', f"supply input: feeds '{nl.nets[o].short}' through {roles.parts[feed[0].ref].kind} {feed[0].ref}", MODERATE))
                fed_rail = True
        elif feed and (p_in or name_pin_in) and caps:
            # an unnamed net (Net-(D2-K)) that carries a part's supply pin and a capacitor to ground, behind a series
            # diode, fuse or bead: the supply path of that part (a converter's input behind its reverse or OR-ing
            # diode or its fuse). The circuit says so; whether its copper is tracks or a pour says nothing
            o = nl.other_net(nl.parts[feed[0].ref], net)
            if o and o not in g:
                evs.append(ev('topology', f"supply pin {(p_in or name_pin_in)[0].label} fed from '{nl.nets[o].short}' through "
                                          f"{roles.parts[feed[0].ref].kind} {feed[0].ref}", MODERATE))
                fed_rail = True
        ind_out = [d for d in roles.switch_nodes.values() if d.get('kind') == 'inductor' and any(
            net in nl.parts[i].nets for i in d['inductors'])]
        if ind_out:
            evs.append(ev('topology', f"output side of power inductor {ind_out[0]['inductors'][0]}", STRONG))
        # the other way a converter delivers: through its rectifier. A diode from a recognised switch node to a net
        # with a capacitor to ground is a boost's, flyback's or inverter's output (a buck's catch diode goes to ground,
        # a bootstrap diode to a capacitor on the switch node: neither is this). The net is a converter cell's own
        # power net by the circuit, named or not
        rect_out = [p for p in pins if roles.parts[p.ref].kind == 'diode' and roles.parts[p.ref].subtype not in
                    ('tvs', 'esd_array', 'zener', 'led') and len(nl.parts[p.ref].nets) == 2
                    and nl.other_net(nl.parts[p.ref], net) in roles.switch_nodes] if caps else []
        if rect_out:
            evs.append(ev('topology', f"rectified output of switch node "
                                      f"'{nl.nets[nl.other_net(nl.parts[rect_out[0].ref], net)].short}' through diode "
                                      f"{rect_out[0].ref}", STRONG))
        # no evidence from how the net's copper is drawn (a pour): a net's role is the circuit's, and two layouts of
        # one circuit must read alike. A pour on a converter's input net made it a rail at its source's voltage where
        # the same net in tracks was a signal with none: one cell judged on two bus voltages (3.6x in overshoot bound)
        conns = [p for p in pins if roles.parts[p.ref].kind in ('connector', 'battery')]
        if conns and (name or weak):
            evs.append(ev('topology', f"on connector {conns[0].ref}", 0.5))
        powered = bool(p_out or reg_out or p_in or ind_out or rect_out or name_pin_in or fed_rail)
        own_supply_pins = [p for p in p_in + name_pin_in if p.fn]      # named so by the part, not by this net
        if sigw and not (p_out or reg_out or ind_out or own_supply_pins):
            evs.append(ev('name', f"signal word '{sigw}' in name '{s}' and no supply source or supply pin "
                                  f"(a status, control or level-shifted line)", -4.0))
        elif CTRL_NET.search(s) and not (p_out or reg_out or ind_out or name):
            evs.append(ev('name', f"control/signal name '{s}'", -3.0))
        sig = [p for p in pins if roles.sem(p) == 'signal' and roles.parts[p.ref].kind in ('ic', 'module')]
        if diff_in and not (p_out or reg_out or ind_out or p_in or name_pin_in):
            # a differential sense input on a net named after a rail: the Kelvin line of a shunt (suite run)
            evs.append(ev('pinfunction', f"differential sense input {diff_in[0].label} and no supply pin (a Kelvin or sense line)", -4.0))
        if CTRL_SUFFIX.search(s) and not (p_out or reg_out or ind_out or p_in or name_pin_in):
            evs.append(ev('name', f"rail name with a control suffix '{s}' and no supply pin (an enable, status or sense line)", -4.0))
        if sig and not powered:
            evs.append(ev('pintype', f"{len(sig)} IC pin(s) typed as logic I/O ({sig[0].label}) and none as power", -2.0))
        con_sup = [p for p in conns if re.match(r'^(VBUS|VIN|VCC|VDD|V\+|\+\d+V\w*|\d+V\w*|PWR\w*|POWER|VBAT|BAT\+|\+)$', p.fn)
                   and not CTRL_SUFFIX.search(p.fn)]
        if con_sup:
            evs.append(ev('pinfunction', f"connector supply pin {con_sup[0].label}", MODERATE))
            # a power entry: a connector's or battery's supply pin whose net goes on through a series protection part
            # (a reverse or OR-ing diode, a fuse, a bead; a battery's reverse-polarity transistor). The circuit makes
            # it a supply net; a pour on it was what recognised these before
            ser = feed or [p for p in pins if roles.parts[p.ref].kind == 'transistor'
                           and roles.parts[con_sup[0].ref].kind == 'battery']
            if ser and not fed_rail:
                evs.append(ev('topology', f"power entry: {con_sup[0].label} through series "
                                          f"{roles.parts[ser[0].ref].kind} {ser[0].ref}", MODERATE))
                fed_rail = powered = True
        # a supply pin wired straight to a connector pin: the supply enters there (a module's VDDPA or VDDE on a
        # breakout board's header)
        con_fed = bool(conns) and bool(p_in or name_pin_in) and not (p_out or reg_out) and not CTRL_NET.search(s)
        if con_fed:
            evs.append(ev('topology', f"supply pin {(p_in or name_pin_in)[0].label} fed from connector {conns[0].ref}", MODERATE))
        if len(pins) <= 2 and not fed_rail and not (p_out or reg_out or module_in) and not ((powered_pins(pins) or name or con_sup) and caps) \
                and not (feed and (name or weak)) and not con_fed:
            evs.append(ev('count', f"only {len(pins)} pin(s)", -1.5))
        if SENSE_NAME.search(s) and not (p_out or reg_out or ind_out):
            evs.append(ev('name', f"sense/monitor name '{s}' (a Kelvin or measurement line, not a supply)", -4.0))
        iface_, _ = name_iface(s)
        if iface_ and iface_ not in ('i2c', 'uart') and not name and not weak:
            evs.append(ev('name', f"interface name ({iface_})", -2.5))
        filt = [p for p in pins if (roles.parts[p.ref].kind in ('ferrite', 'inductor') or roles.parts[p.ref].subtype in LINKS)
                and roles.parts[p.ref].ref not in
                {i for d in roles.switch_nodes.values() for i in d.get('inductors', [])}]
        if caps and filt:
            o = nl.other_net(nl.parts[filt[0].ref], net)
            if o and o not in g and (roles.caps_to.get(o) or PWR_NET.search(nl.nets[o].short)):
                evs.append(ev('topology', f"{roles.parts[filt[0].ref].kind} {filt[0].ref} from '{nl.nets[o].short}' with capacitors on both "
                                          f"sides (filtered supply branch)", MODERATE))
                powered = True
        strong = name or powered or len(caps) >= 2 or (vname is not None and len(caps) >= 1)
        if SENSE_NAME.search(s) and not (p_out or reg_out or ind_out):
            strong = False
        if rail_cls:
            strong = True
            evs = _class_overrides(evs)
        if not strong:
            continue
        conf = confidence(evs, prior=-2.5)
        if conf < 0.5:
            continue
        nr = NetRole(net, 'rail', None, conf, evs)
        nr.attrs['volts'] = _rail_voltage(nl, roles, net, vname, pd_ctrl)
        roles.rails[net] = nr
        roles.nets[net] = nr
    _rails_behind(nl, roles)
    # sub-roles
    for net, nr in roles.rails.items():
        s = nl.nets[net].short
        if re.search(r'VBUS|USB_?5V|VUSB|USB_?PWR|USB_?VCC', s):
            nr.subrole = 'usb_vbus'
        elif re.search(r'VBAT|BATT?|CELL|LIPO|LIION', s):
            nr.subrole = 'battery'
        elif any(roles.sem(p) == 'supply_out' and roles.parts[p.ref].kind in ('ic', 'module') for p in nl.nets[net].pins):
            nr.subrole = 'regulated'
        elif re.search(r'VIN|IN$|_IN|RAW|DC_?IN|PWR_?IN|VCC_?IN|EXT', s):
            nr.subrole = 'input'
        elif re.search(r'^-|NEG|VEE', s):
            nr.subrole = 'negative'
        else:
            nr.subrole = 'rail'


def _rails_behind(nl: Netlist, roles: Roles):
    """The net on the far side of a rail's fuse or current-sense shunt is a rail too, whatever its name says ('PACK'
    between a battery's fuse and its terminal): it carries the rail's current at the rail's voltage. A fuse in a data
    line joins no rail; a phase shunt's or a ground shunt's far side is a switch node or ground. A "shunt" into
    nothing but larger resistors, capacitors and an amplifier's inputs carries no current: a damping resistor, or a misread
    value ('3.3m' for 3.3 Mohm)."""
    def low_ohm(ref):
        return _low_ohm(nl, roles, ref)

    def drawn(net, but, up):
        for p in nl.nets[net].pins:
            pr = roles.parts[p.ref]
            if p.ref == but or pr.kind in ('capacitor', 'test_point', 'mounting_hole') or nl.parts[p.ref].dnp:
                continue
            if pr.kind == 'resistor':
                if low_ohm(p.ref) and nl.two_nets(nl.parts[p.ref]) and nl.other_net(nl.parts[p.ref], net) != up:
                    return True                  # a second shunt in series takes the current on
            elif not (pr.subtype in ('opamp', 'comparator') and roles.sem(p) in ('signal', 'analog')):
                return True
        return False
    links = []
    for ref, part in nl.parts.items():
        pr, t = roles.parts[ref], nl.two_nets(part)
        if t and not part.dnp and (pr.kind == 'fuse' or pr.subtype == 'shunt' and low_ohm(ref)):
            links.append((ref, pr.subtype if pr.kind == 'resistor' else pr.kind, *t))
    grew = True
    while grew:
        grew = False
        for ref, what, a, b in links:
            for net, up in ((a, b), (b, a)):
                if up not in roles.rails or net in roles.rails or net in roles.grounds or net in roles.switch_nodes or \
                        nl.nets[net].nn.unconnected or roles.rails[up].confidence < 0.5:
                    continue
                if what == 'shunt' and not drawn(net, ref, up):
                    continue
                conf = min(roles.rails[up].confidence, roles.parts[ref].kind_confidence)
                nr = NetRole(net, 'rail', None, conf, [ev('topology', f"'{nl.nets[up].short}' through {what} {ref}", STRONG)])
                nr.attrs['volts'] = _rail_voltage(nl, roles, net, V.net_voltage(net), False)
                roles.rails[net] = roles.nets[net] = nr
                grew = True


def _below_ground(nl, roles, before):
    """The rails that a record calls an inverter's output are below ground: a name that states no sign (5V0_N) states the size, an unregulated
    charge pump (no feedback pin) gives its input's volts, and of the others the board's bounds are those of the size."""
    for net, nr in roles.rails.items():
        p = next((p for p in nl.nets[net].pins if p.__dict__.get('below')), None)
        vb = nr.attrs.get('volts') or {}
        v, iv = vb.get('value'), vb.get('interval')
        if p is None or nl.nets[net].short.lstrip('/').startswith('+') or vb.get('below_ground') or (v or 0) < 0:
            continue
        pins = nl.parts[p.ref].active_pins()
        pump = any(CP_PIN.match(q.fn) or re.match(r'^CAP[+-]$', q.fn) for q in pins) and not any(FB_PIN.match(q.fn) for q in pins)
        up = next((u for q in pins if IN_PIN.match(q.fn) and q.net != net and (u := (roles.rails[q.net].attrs.get('volts') if q.net in roles.rails else None) or {})
                   and (u.get('value') or 0) > 0), None) if pump and v is None else None
        if up:
            v, iv, why = up['value'], up.get('interval'), f"{p.label} inverts its input"
        else:
            why = f"{vb.get('relative_to') or 'unknown'}; {p.label} is an inverter's output"
        before.setdefault(net, nr.attrs.get('volts'))
        if v is None:           # the size's bounds, and the sign (haslam.circuit.resolve gives such a rail its volts)
            nr.attrs['volts'] = dict(belief(None, 'V', why, *(iv or (None, None)), lineage=list(vb.get('lineage') or [])), below_ground=True)
        else:
            lo, hi = iv or (v, v)
            nr.attrs['volts'] = belief(-v, 'V', why, -hi, -lo, lineage=list(vb.get('lineage') or []))


def _rail_sources(nl: Netlist, roles: Roles, boosts=None):
    """Where each rail comes from: a regulator or converter output, a connector or battery, a series part
    from another rail (derived), an IC's own supply output (internal: core LDO, VCAP), or unknown.
    A rail without a stated voltage inherits one through a series part (fuse, bead, 0 ohm, switch;
    a diode costs ~0.4 V).

    boosts: {switch node: (output rail, the part that delivers it: rectifier, high-side switch or controller)} of the
    converters recognised as boosts. A boost's inductor runs from its input to the switch node, so it never feeds the
    rail at its far end. The topology is known only once the cells are (they are found from these roles), so
    circuit.structures calls this again with them."""
    g = set(roles.grounds)
    # the supply side's nets as the first call saw them: signal nets get their roles after it, and feed no rail
    known = roles.__dict__.setdefault('_supply_nets', frozenset(roles.nets) | frozenset(roles.rails))
    inherited = roles.__dict__.setdefault('_inherited_volts', {})          # {rail: its volts before an earlier call's sources}
    same_node = {}                      # rail -> the voltage it had through a conductor (no diode)
    for net, before in inherited.items():
        nr = roles.rails[net]
        if (nr.attrs.get('source') or {}).get('via') != 'diode' and 'diode' not in ((nr.attrs.get('source') or {}).get('path_via') or []):
            same_node[net] = nr.attrs['volts']
        nr.attrs['volts'] = before
    inherited.clear()
    ind_out = {}
    for net, d in roles.switch_nodes.items():
        if net in (boosts or {}):
            out, by = boosts[net]
            ind_out[out] = (by, net)
            continue
        for L in d.get('inductors', []):
            o = nl.other_net(nl.parts[L], net)
            if o:
                ind_out[o] = (L, net)
    # the drains (collectors) of low-side switches: a diode from one of them to a rail is a flyback clamp across
    # an inductive load, not a supply path into that rail
    low_drains = set()
    for ref, part in nl.parts.items():
        if roles.parts[ref].kind == 'transistor':
            by = {(p.fn or '')[:1].upper(): p.net for p in part.active_pins() if p.fn}
            for hi, lo in (('D', 'S'), ('C', 'E')):
                if by.get(lo) in g and by.get(hi) and by[hi] not in g:
                    low_drains.add(by[hi])
    series = defaultdict(list)          # rail -> [(part, upstream net, kind)]
    unsided = []                        # [(diode, net, net)] whose direction the board does not state
    for ref, part in nl.parts.items():
        pr = roles.parts[ref]
        t = nl.two_nets(part)
        if pr.kind == 'resistor' and pr.subtype == 'shunt' and not t:
            # a four-terminal shunt: the two rails are the current path, the other two nets the Kelvin taps
            power = sorted(n for n in part.nets if n in roles.rails)
            if len(power) == 2:
                series[power[0]].append((ref, power[1], 'shunt'))
                series[power[1]].append((ref, power[0], 'shunt'))
            continue
        if not t or len(part.active_pins()) > 3:
            continue
        a, b = t
        if a in g or b in g:
            continue
        k = pr.kind
        ohm = V.resistance(part.value) if k == 'resistor' else None
        if k == 'jumper' and normally_open(part):
            continue           # a normally-open solder jumper carries nothing until someone bridges it
        if k in ('ferrite', 'fuse', 'jumper', 'net_tie') or (k == 'resistor' and ohm is not None and ohm <= 1.0) or \
                (k == 'inductor' and not any(ref in d.get('inductors', []) for d in roles.switch_nodes.values())):
            series[a].append((ref, b, k))
            series[b].append((ref, a, k))
        elif k == 'diode' and pr.subtype not in ('tvs', 'esd_array', 'zener'):
            # supply flows anode -> cathode on a positive rail; on a negative rail the cathode side is the source
            neg = any((V.net_voltage(n) or (1.0,))[0] < 0 or nl.nets[n].short.startswith('-') for n in (a, b))
            ends = diode_ends(nl, part)
            if ends is None:
                unsided.append((ref, a, b))
            elif neg:
                series[ends[0]].append((ref, ends[1], 'diode'))
            elif ends[0] not in low_drains:
                series[ends[1]].append((ref, ends[0], 'diode'))
    # regulators whose pins carry no names: the rails they make, and from what
    made = {}                           # output net -> (regulator, input net or None, basis)
    for ref in nl.parts:
        if roles.parts[ref].subtype in ('regulator_linear', 'regulator_module') and not nl.parts[ref].dnp:
            e = regulator_ends(nl, roles, ref)
            if e:
                made.setdefault(e[1], (ref, e[0], e[2]))
    # a diode the board gives no direction: it feeds the one of its two rails that no source is on from the other. A source is
    # a battery, a power or USB connector, a regulator's or converter's output; where neither has one, any connector or module,
    # and a regulator whose pins do not say which is its output.
    # With one on both sides, or on neither, its direction is not known, and neither rail's current may be planned through it
    def sourced(n, weak):
        return n in ind_out or n in made or any(
            roles.parts[p.ref].kind in (('connector', 'battery', 'module') if weak else ('battery',)) or roles.sem(p) == 'supply_out' or
            (roles.parts[p.ref].kind == 'connector' and roles.parts[p.ref].subtype in ('power', 'usb')) or
            (weak and (roles.parts[p.ref].subtype or '').startswith('regulator') and unnamed(p) and
             all(p.ref != m[0] for m in made.values())) for p in nl.nets[n].pins)
    unknown_way = defaultdict(list)     # rail -> [(diode, the rail on its other side)]
    for ref, a, b in unsided:
        rails = [n for n in (a, b) if n in roles.rails]
        can = next((c for weak in (False, True) if (c := [n for n in (a, b) if sourced(n, weak)])), [])
        if len(rails) == 1:
            # a net that is no rail feeds the rail through it: a switch node or an inductor's (a boost's rectifier), or, where the rail
            # has no source, one with a source behind it (the input jack's own net, or one a fuse further on)
            mid = b if rails[0] == a else a
            up = _series_path(nl, roles, series, mid)
            if mid in roles.switch_nodes or up and up[0][2] == 'inductor' or not sourced(rails[0], False) and (
                    sourced(mid, False) or up and (up[-1][2] == 'connector' or sourced(up[-1][1], False))):
                series[rails[0]].append((ref, mid, 'diode'))
        elif len(rails) == 2 and len(can) == 1:
            series[b if can[0] == a else a].append((ref, can[0], 'diode'))
        elif len(rails) == 2:
            unknown_way[a].append((ref, b))
            unknown_way[b].append((ref, a))
    for net, nr in roles.rails.items():
        pins = nl.nets[net].pins
        src = None
        reg = [p for p in pins if roles.parts[p.ref].subtype in ('regulator_linear', 'regulator_switching', 'regulator_module', 'pmic',
                                                                    'charger', 'charge_pump', 'load_switch')
               and (OUT_PIN.match(p.fn) and not no_supply(roles, p) or roles.sem(p) == 'supply_out') and not module_return(roles, p) or module_out(roles, p)]
        # a charger's battery pin is its output (MCP73831 VBAT, BQ24075 BAT, TP4056 BAT)
        reg += [p for p in pins if roles.parts[p.ref].subtype == 'charger' and re.match(r'^(V?BAT\w*|BATT?\+?)$', p.fn) and p not in reg]
        # a rail joined by a shunt, fuse or bead to the output inductor of a converter takes its current through that part:
        # a pin the same converter's IC has on it (a charger's BAT or SRN beyond its charge-current shunt) senses it
        behind = [(ref, up, k) for ref, up, k in series.get(net, ()) if k != 'diode' and up in ind_out and net not in ind_out]
        if reg and any(p.net == ind_out[up][1] for _, up, _ in behind for p in nl.parts[reg[0].ref].active_pins()):
            ref, up, k = sorted(behind, key=lambda x: x[0])[0]
            src = {'kind': 'derived', 'ref': ref, 'upstream': up, 'via': k}
        elif reg:
            src = {'kind': 'regulator', 'ref': reg[0].ref, 'pin': reg[0].number}
            if roles.parts[reg[0].ref].subtype == 'load_switch':
                # a load switch passes its input rail through: the output sits at the input's voltage
                up = [p.net for p in nl.parts[reg[0].ref].pins if p.net in roles.rails and p.net != net and
                      (IN_PIN.match(p.fn) or re.match(r'^(P?VIN\w*|VBUS)$', p.fn))]
                if up:
                    src.update(upstream=up[0], via='load_switch')
        elif net in ind_out:
            src = {'kind': 'converter', 'ref': ind_out[net][0], 'switch_node': ind_out[net][1]}
        elif net in made:
            ref, up, why = made[net]
            src = {'kind': 'regulator', 'ref': ref, 'pin': nl.parts[ref].pins_on(net)[0].number, 'note': why}
            if up in roles.rails:
                src['upstream'] = up
            rv = regulator_vout(part_number_text(nl.parts[ref]))
            if rv and (nr.attrs.get('volts') or {}).get('value') is None:
                nr.attrs['volts'] = belief(rv[0], 'V', f"{ref} part number '{rv[1]}'", *_band(rv[0], 0.03))
        else:
            bat = [p for p in pins if roles.parts[p.ref].kind == 'battery']
            con = [p for p in pins if roles.parts[p.ref].kind == 'connector']
            con.sort(key=lambda p: (roles.parts[p.ref].subtype not in ('power', 'usb'), p.ref))
            internal = [p for p in pins if roles.parts[p.ref].kind in ('ic', 'module') and roles.sem(p) == 'supply_out']
            rect = [p for p in pins if roles.parts[p.ref].kind == 'diode' and roles.parts[p.ref].subtype == 'bridge' and
                    re.match(r'^(\+|AC?\+|DC\+|V\+|OUT\+|POS)$', p.fn, re.I)]
            devmod = [p for p in pins if roles.parts[p.ref].kind == 'module' and DEVBOARD.search(nl.parts[p.ref].text())
                      and re.match(r'^\+?3V3(_?OUT)?$|^\+?3\.3V(_?OUT)?$|^V3V3$', p.fn, re.I)]
            act = {p.ref for p in pins if roles.parts[p.ref].kind not in ('capacitor', 'test_point')}
            # an auto-named net ('Net-(U22-VDD)') that only one IC and capacitors touch is that IC's own node;
            # a named rail ('+3V3') in the same state is fed from somewhere the board does not show
            only_ic = len(act) == 1 and roles.parts[next(iter(act))].kind in ('ic', 'module') and nl.nets[net].nn.auto
            # a supply pin of an input jack (barrel jack, USB VBUS, a power connector's +V) is where the rail enters
            jack = [p for p in con if roles.parts[p.ref].subtype in ('power', 'usb') and
                    re.match(r'^(VBUS\w*|PWR|POWER|VIN|V\+|\+|\+?\d+V\w*|DC\+?|VCC|BAT\+?)$', p.fn, re.I) and not CTRL_SUFFIX.search(p.fn)]
            if bat:
                src = {'kind': 'battery', 'ref': bat[0].ref}
            elif devmod:
                src = {'kind': 'module', 'ref': devmod[0].ref, 'pin': devmod[0].number,
                       'note': 'development-board module: its 3V3 pin is its own regulator output'}
            elif jack:
                src = {'kind': 'connector', 'ref': jack[0].ref, 'pin': jack[0].number, 'note': 'supply pin of an input connector'}
            elif internal:
                src = {'kind': 'internal', 'ref': internal[0].ref, 'pin': internal[0].number}
            elif only_ic:
                ic = next(iter(act))
                p0 = next(p for p in pins if p.ref == ic)
                src = {'kind': 'internal', 'ref': ic, 'pin': p0.number,
                       'note': 'only this IC and capacitors on the rail: its own regulator output or bypass node'}
            elif rect:
                src = {'kind': 'rectifier', 'ref': rect[0].ref, 'pin': rect[0].number}
            elif series.get(net):
                # OR-ed inputs (two diodes into one node): prefer an upstream rail whose voltage is known
                up = sorted((x for x in series[net] if x[1] in known),
                            key=lambda x: (((roles.rails.get(x[1]) or roles.nets[x[1]]).attrs.get('volts') or {}).get('value') is None, x[0]))
                if up:
                    ref, upn, k = up[0]
                    src = {'kind': 'derived', 'ref': ref, 'upstream': upn, 'via': k}
                    ored = sorted({x[1] for x in up if x[2] == 'diode'} - {upn}) if k == 'diode' else []
                    if ored:
                        src['ored'] = ored
                else:
                    # through an unnamed middle net (fuse then diode, a fuse then a bead): follow up to 3 parts
                    path = _series_path(nl, roles, series, net)
                    if path and path[-1][2] == 'connector':
                        src = _through(path)
                    elif path:
                        (ref, _, k), upn = path[0], path[-1][1]
                        src = {'kind': 'derived', 'ref': ref, 'upstream': upn, 'via': k, 'path': [x[0] for x in path],
                               'path_via': [x[2] for x in path]}
            if src is None and unknown_way.get(net) and not (con and roles.parts[con[0].ref].subtype in ('power', 'usb')):
                # a signal connector or socket on it is no evidence that the rail enters there when a diode may feed it
                src = {'kind': 'unknown', 'note': 'the board does not say which way ' + ', '.join(
                    f"diode {r} conducts between it and '{nl.nets[o].short}'" for r, o in unknown_way[net])}
            if src is None and con:
                src = {'kind': 'connector', 'ref': con[0].ref, 'note': 'source or export, undecided'}
            if src is None:
                src = {'kind': 'unknown'}
        nr.attrs['source'] = src
    # two rails joined by a fuse or a bead each name the other upstream: the one that a diode feeds and nothing on it draws from, else
    # the one with a connector pin, else the one that
    # another way in reaches (the input's diode: J1 -> D1 -> +12V -> F1 -> +12VA), else the one whose name states its voltage
    # is where the supply enters. A USB socket comes before any
    # other connector: a programming header takes the rail as often as it gives it
    def ancestors(n):
        out = []
        while n in roles.rails and n not in out:
            out.append(n)
            n = (roles.rails[n].attrs.get('source') or {}).get('upstream')
        return out

    def way_in(n, other):
        """The source of rail n if not the rail `other` beside it: another rail through a series part, or an input connector behind some; else None."""
        up = [x for x in series.get(n, ()) if x[1] in known and x[1] != other and n not in ancestors(x[1])]
        if up:
            ref, upn, k = min(up, key=lambda x: (((roles.rails.get(x[1]) or roles.nets[x[1]]).attrs.get('volts') or {}).get('value') is None, x[0]))
            return {'kind': 'derived', 'ref': ref, 'upstream': upn, 'via': k}
        path = _series_path(nl, roles, {a: [x for x in b if x[1] not in roles.rails] for a, b in series.items()}, n)
        return _through(path) if path and path[-1][2] == 'connector' else None

    def root_key(n, other):
        on = [roles.parts[p.ref] for p in nl.nets[n].pins if roles.parts[p.ref].kind in ('connector', 'battery')]
        way = way_in(n, other)
        # n carries current only onwards where a diode feeds it and nothing on it draws: from the other side the diode blocks
        onwards = way is not None and way.get('via') == 'diode' and all(
            p.ref == way['ref'] or roles.parts[p.ref].kind in ('capacitor', 'test_point') or other in nl.parts[p.ref].nets for p in nl.nets[n].pins)
        return (onwards, any(x.subtype == 'usb' for x in on), bool(on), way is not None,
                V.net_voltage(nl.nets[n].short) is not None)
    for net, nr in sorted(roles.rails.items()):
        src = nr.attrs.get('source') or {}
        up = src.get('upstream')
        usrc = (roles.rails[up].attrs.get('source') or {}) if up in roles.rails else {}
        if src.get('kind') == 'derived' and usrc.get('kind') == 'derived' and usrc.get('upstream') == net:
            a, b = root_key(up, net), root_key(net, up)
            root = up if a > b else net if b > a else min(net, up)
            con = sorted((p for p in nl.nets[root].pins if roles.parts[p.ref].kind in ('connector', 'battery')),
                         key=lambda p: (roles.parts[p.ref].subtype not in ('power', 'usb'), p.ref))
            roles.rails[root].attrs['source'] = ({'kind': 'connector', 'ref': con[0].ref, 'note': 'source or export, undecided'} if con
                                                 else way_in(root, net if root == up else up) or {'kind': 'unknown'})
    # voltage through series parts
    for _ in range(3):
        _below_ground(nl, roles, inherited)
        for net, nr in roles.rails.items():
            vb = nr.attrs.get('volts')
            if vb and vb.get('value') is not None:
                continue
            src = nr.attrs.get('source') or {}
            up = src.get('upstream')
            if (src.get('kind') == 'derived' or src.get('via') == 'load_switch') and up in roles.rails:
                ub = roles.rails[up].attrs.get('volts') or {}
                if ub.get('value') is not None:
                    n_d = (src.get('path_via') or [src.get('via')]).count('diode')
                    v = ub['value'] - 0.4 * n_d * (1 if ub['value'] >= 0 else -1)
                    # from 10 % under v up to the upstream rail's far end (signed: a negative rail's is its lowest)
                    far = max(ub['interval'], key=abs) if ub.get('interval') else v * 1.05
                    lo, hi = sorted((round(v * 0.9, 3), round(far, 3)))
                    inherited[net] = vb
                    nr.attrs['volts'] = belief(round(v, 3), 'V', f"inherited from '{nl.nets[up].short}' through {src['ref']} ({src['via']})",
                                               lo, hi, lineage=[ub.get('relative_to', '')])
    # a converter's own output whose volts nothing states has those of the rail behind its shunt, bead or fuse
    for net, nr in sorted(roles.rails.items()):
        if (nr.attrs.get('source') or {}).get('kind') in ('regulator', 'internal') and (nr.attrs.get('volts') or {}).get('value') is None and \
                any(by_record(p) and not p.__dict__.get('below') for p in nl.nets[net].pins):
            for ref, on, k in sorted(series.get(net, ())):
                v = (roles.rails[on].attrs.get('volts') or {}) if k != 'diode' and on in roles.rails else {}
                if v.get('value') is not None:
                    inherited[net] = nr.attrs.get('volts')
                    nr.attrs['volts'] = belief(v['value'], 'V', f"the volts of '{nl.nets[on].short}' behind {ref} ({k})",
                                               *(v.get('interval') or (v['value'], v['value'])), lineage=[v.get('relative_to', '')])
                    break
    # a fuse, bead or closed jumper holds both its rails at one voltage whichever way the current runs: a rail whose
    # source turned out to be on the other side of it keeps the voltage it had from there
    for net, v in same_node.items():
        if (roles.rails[net].attrs.get('volts') or {}).get('value') is None:
            inherited[net] = roles.rails[net].attrs.get('volts')
            roles.rails[net].attrs['volts'] = v


DEVBOARD = rx(r'breakout|\bPico|XIAO|Arduino|DevKit|\bnano\b|_nano|nano_|WeMos|ProMicro|Pro_?Micro|RP2040.?Zero|SUPERMINI|nice_nano|'
              r'\bBlue_?Pill|\bBlack_?Pill|Feather|ItsyBitsy|QT_?Py|Teensy')


def _through(path):
    """The source of a rail that an input connector feeds through series parts (path: _series_path)."""
    return {'kind': 'connector', 'ref': path[-1][0], 'note': 'input connector through series parts',
            'path': [x[0] for x in path[:-1]], 'path_via': [x[2] for x in path[:-1]]}


def _series_path(nl, roles, series, net, depth=3):
    """[(part, net reached, kind), ...] from `net` up through series parts and middle nets to a rail or to the
    supply pin of an input connector (barrel jack -> fuse -> LC filter -> rail). A middle net may carry shunt
    parts (capacitors, clamp diodes, test points) besides the two series parts."""
    seen = {net}
    frontier = [(net, [])]
    for _ in range(depth):
        nxt = []
        for n, path in frontier:
            for ref, up, k in sorted(series.get(n, []), key=lambda x: (x[2] == 'diode', x[0])):    # diodes last: a clamp across the input is no path
                if up in seen or up in roles.grounds:
                    continue
                p2 = path + [(ref, up, k)]
                if up in roles.rails:
                    return p2
                jack = [p for p in nl.nets[up].pins if roles.parts[p.ref].kind == 'battery' or
                        (roles.parts[p.ref].kind == 'connector' and roles.parts[p.ref].subtype in ('power', 'usb'))]
                if jack:
                    return p2 + [(jack[0].ref, up, 'connector')]
                through = {p.ref for p in nl.nets[up].pins if roles.parts[p.ref].kind not in ('capacitor', 'test_point', 'varistor') and
                           not (roles.parts[p.ref].kind == 'diode' and p.ref != ref and not any(x[0] == p.ref for x in series.get(up, [])))}
                if len(through) <= 3:
                    seen.add(up)
                    nxt.append((up, p2))
        frontier = nxt
    return None


def belief(value, unit, src, lo=None, hi=None, exactness='E5', lineage=()):
    """A prior as JSON in the shape of physics-core-v2-api `Belief` (value, unit, exactness, relative_to, interval)."""
    d = {'value': value, 'unit': unit, 'exactness': exactness, 'relative_to': src}
    if lo is not None and hi is not None:
        d['interval'] = [lo, hi]
    if lineage:
        d['lineage'] = list(lineage)
    return d


# core-regulator outputs of common MCUs: (part pattern, pin pattern, volts), datasheet defaults
INT_VOUT_TABLE = [(r'RP2040|RP2350', r'^(VREG_?VOUT|VREG_?OUT|DVDD)$', 1.1), (r'STM32', r'^VCAP\w*$', 1.2),
                  (r'ATSAM[DLCE]|SAM[DLCE]\d', r'^VDDCORE$', 1.2), (r'nRF52', r'^DEC1$', 0.9), (r'ESP32', r'^VDD_?SDIO$', 3.3)]


COIN_CELL = rx(r'(?<![A-Z0-9])(CR|BR|BC|DL|CH|ML|LIR)[-_ ]?(1[0-9]|2[0-9]|3[0-9])(\d\d)(?!\d)|\bcoin\b|\bbutton.?cell|'
               r'Keystone_?10[0-9](?!\d)|1x(12|16|20|24)mm|CoinCell|Coin_?Cell')
LIION_CELL = rx(r'(?<!\d)(18650|21700|14500|26650|16340)(?!\d)|\bLi-?Po\b|LiPo|Li-?ion|LIION|\bLiPol|\b1S\b')
AA_CELL = rx(r'(?:(\d)\s*x\s*|(?<![A-Z0-9]))(AAA?)(?![A-Z0-9])(?:\s*x\s*(\d))?')


def battery_volts(nl, roles, net):
    """('battery', V, why, lo, hi) for a battery-named rail from what the board says about the battery: the
    cell on the rail (or one series part away: a diode or resistor to an RTC's VBAT), a Li-ion charger on
    the rail, or the name ('LIPO', 'VBAT_4S'); None when nothing says (the caller leaves it unknown)."""
    s = nl.nets[net].short
    m = re.search(r'(?<![0-9A-Z])(\d{1,2})S(\d?P)?(?![A-Z0-9])', s)
    if m and 1 <= int(m.group(1)) <= 24 and re.search(r'BAT|CELL|PACK|LIPO|LIION', s):
        n = int(m.group(1))
        return ('battery', round(3.7 * n, 2), f"net name '{s}': {n} Li-ion cell(s) in series", round(3.0 * n, 2), round(4.2 * n, 2))
    near = [p.ref for p in nl.nets[net].pins]
    for p in nl.nets[net].pins:
        part = nl.parts[p.ref]
        if roles.parts[p.ref].kind == 'jumper' and normally_open(part):
            continue
        if roles.parts[p.ref].kind in ('resistor', 'diode', 'fuse', 'jumper') and len(part.nets) == 2:
            o = nl.other_net(part, net)
            if o and o not in roles.grounds:
                near += [q.ref for q in nl.nets[o].pins]
    for ref in dict.fromkeys(near):
        if roles.parts[ref].kind != 'battery':
            continue
        part = nl.parts[ref]
        t = f"{part.value} {part.lib_id} {part.description}"
        rv = V.rated_voltage(part.value)
        if rv and 1.0 <= rv <= 100:
            return ('battery', rv, f"battery {part.refdes} value '{part.value}'", round(rv * 0.8, 2), round(rv * 1.15, 2))
        m = COIN_CELL.search(t)
        if m:
            chem = (m.group(1) or '').upper()
            if chem == 'LIR':
                return ('battery', 3.6, f"battery {part.refdes} '{m.group(0)}': rechargeable Li-ion coin cell", 3.0, 4.2)
            return ('battery', 3.0, f"battery {part.refdes} '{m.group(0)}': lithium coin cell", 2.0, 3.3)
        m = AA_CELL.search(part.value) or AA_CELL.search(part.lib_id)
        if m:
            n = int(m.group(1) or m.group(3) or 1)
            return ('battery', 1.5 * n, f"battery {part.refdes} '{m.group(0)}': {n} alkaline cell(s)", round(0.9 * n, 2), round(1.65 * n, 2))
        if LIION_CELL.search(t):
            return ('battery', 3.7, f"battery {part.refdes} '{part.value}': one Li-ion cell", 3.0, 4.2)
    for p in nl.nets[net].pins:
        # a charger on the rail, or a PMIC's battery pin (AXP209 BAT): these charge one Li-ion cell
        if roles.parts[p.ref].subtype == 'charger' or (roles.parts[p.ref].subtype == 'pmic' and re.match(r'^V?BAT', p.fn or '', re.I)):
            return ('battery', 3.7, f"{roles.parts[p.ref].subtype} {nl.parts[p.ref].refdes} on the rail: one Li-ion cell assumed", 3.0, 4.2)
    if LIION_CELL.search(s):
        return ('battery', 3.7, f"net name '{s}': one Li-ion cell", 3.0, 4.2)
    return None


def _band(v, rel):
    """(lo, hi) of v +/- rel, ordered: a negative rail's interval holds its signed value (abs(v) gave -5 V
    the interval [4.75, 5.25])."""
    return tuple(sorted((v * (1 - rel), v * (1 + rel))))


def _rail_voltage(nl, roles, net, vname, pd_ctrl):
    s = nl.nets[net].short
    srcs = []
    if vname:
        v = vname[0]
        srcs.append(('name', v, f"net name '{s}' ({vname[1]})", *_band(v, 0.05)))
    for p in nl.nets[net].pins:
        if roles.parts[p.ref].kind in ('ic', 'module') and not vname:
            for prx, pin_rx, v in INT_VOUT_TABLE:
                if re.match(pin_rx, p.fn, re.I) and re.search(prx, nl.parts[p.ref].text(), re.I):
                    srcs.append(('internal', v, f"{p.ref} {p.fn}: core regulator of {prx.split('|')[0]} ({v:g} V default)", v * 0.95, v * 1.05))
                    break
            if srcs:
                break
    for p in nl.nets[net].pins:
        pr = roles.parts.get(p.ref)
        if pr and pr.subtype in ('regulator_linear', 'regulator_switching', 'regulator_module') and (OUT_PIN.match(p.fn) or roles.sem(p) == 'supply_out') or module_out(roles, p):
            made = module_vout(roles, p)
            rv = None if made else part_vout(nl.parts[p.ref])
            if made:
                srcs.append(('regulator', made[0], f"{p.ref} {p.fn}: its fixed output ({made[1]})", *_band(made[0], 0.03)))
            elif rv and not module_return(roles, p):
                srcs.append(('regulator', rv[0], f"{p.ref} part number '{rv[1]}'", *_band(rv[0], 0.03)))
    if re.search(r'VBUS|USB_?5V|VUSB', s) and not vname:
        if pd_ctrl:
            srcs.append(('usb', 5.0, 'USB VBUS with a power-delivery controller on the board', 4.4, 20.0))
        else:
            srcs.append(('usb', 5.0, 'USB VBUS (5 V nominal)', 4.4, 5.5))
    bat_unsettled = False
    if re.search(r'VBAT|BATT|LIPO|LIION|LI_?ION', s) and not vname and not srcs:
        bv = battery_volts(nl, roles, net)
        if bv:
            srcs.append(bv)
        else:
            bat_unsettled = True
    if not srcs:
        for p in nl.nets[net].pins:
            if roles.parts[p.ref].kind in ('connector', 'battery'):
                part = nl.parts[p.ref]
                cv = V.net_voltage(part.value) or V.net_voltage(part.refdes)
                if cv and abs(cv[0]) <= 60:
                    srcs.append(('connector', cv[0], f"connector {part.refdes} value '{part.value}'", *_band(cv[0], 0.1)))
                    break
    ratings = []
    for cref, _ in roles.caps_to.get(net, []):
        part = nl.parts[cref]
        r = V.rated_voltage(part.fields.get('Voltage') or '') or V.rated_voltage(part.value)
        if r:
            ratings.append((r, cref))
    cap_hi = min(ratings) if ratings else None
    if not srcs:
        if bat_unsettled:
            # a battery of unknown chemistry and cell count: a coin cell, one Li-ion cell or a 12S pack all fit
            hi = cap_hi[0] if cap_hi else 60.0
            return belief(None, 'V', 'battery rail: no cell, charger or name states its chemistry or cell count (voltage unknown)',
                          min(2.0, hi), hi, lineage=['battery rail, unknown pack'] +
                          ([f"capacitor {cap_hi[1]} rated {cap_hi[0]:g} V bounds it"] if cap_hi else []))
        if cap_hi:
            # a rating bounds the rail from above and says little more: 50 V ceramics sit on 1.8 V rails and
            # 6.3 V ones on 5 V rails, so rating/1.6 gave voltages no rail has (31.25 V, 3.94 V)
            return belief(None, 'V', f"estimate: unknown, at most the lowest capacitor rating on the rail ({cap_hi[1]}, {cap_hi[0]:g} V)",
                          min(0.8, cap_hi[0]), cap_hi[0], lineage=['capacitor-rating bound'])
        return None
    best = srcs[0]
    lineage = [x[2] for x in srcs]
    lo, hi = best[3], best[4]
    for x in srcs[1:]:
        if abs(abs(x[1]) - abs(best[1])) > 0.1 * abs(best[1]):
            lo, hi = min(lo, x[3]), max(hi, x[4])
            lineage.append(f"conflict: {x[0]} says {x[1]:g} V")
    if cap_hi:
        lineage.append(f"capacitor {cap_hi[1]} rated {cap_hi[0]:g} V")
        if cap_hi[0] < abs(best[1]):
            lineage.append('capacitor rating below the nominal voltage: check the name')
    return belief(best[1], 'V', best[2], round(lo, 3), round(hi, 3), lineage=lineage)


# ------------------------------------------------------------------------------- connectors
def connector_type(nl: Netlist, roles: Roles, part: Part) -> tuple[str, list]:
    t = f"{part.lib_id} {part.value} {part.description}"
    fns = {p.fn for p in part.pins}
    nets = [nl.nets[p.net].short for p in part.pins if p.net and p.net in nl.nets]
    evs = []

    def r(pat):
        return re.search(pat, t, re.I)
    rules = [
        ('rf', r'Coax|(^|[_: ])SMA\b|SMA_|U\.?FL|IPEX|MMCX|BNC|SMPM|SMP_|subclick|Conn_Coaxial|MHF\d|W\.FL'),
        ('usb', r'USB|TYPE-?C|Type_?C|USB4105|HRO.?TYPE|MINI-USB|Micro_?B'),
        ('ethernet', r'RJ45|MagJack|LPJ\d|MTJ-\d|TRJ\d|RJ-45|8P8C|ARJ\d|J0011'),
        ('hdmi', r'HDMI|DisplayPort|\bDVI\b'),
        ('power', r'BarrelJack|Barrel_Jack|DC_?Jack|JACK_ALIM|Power_Jack|PowerJack|XT30|XT60|XT90|ATX12V|PCIE_PWR|PWR_?IN|Eurorack_Power|'
                  r'EURO_?PWR|Euro.?Power|powertab|PowerOne|MiniFit.*PWR|\bDC IN\b|DC_IN|\bPOWER\b|PWR\b|\bBATT?\b|Battery|Solar'),
        ('audio', r'AudioJack|Jack_3\.5|Jack_6\.35|\bTRRS\b|\bTRS\b|XLR|Audio|Phone_?Jack|SJ-\d{4}|PJ-3\d\d|MIDI|DIN5'),
        ('card', r'microSD|Micro_?SD|SD_?Card|SDCARD|\bSIM\b|SIM_|TF_?Card'),
        ('debug', r'SWD|JTAG|Tag-?Connect|TC20[35]0|Cortex|DEBUG|\bPROG|ICSP|UPDI|STDC14|SOICBite|ESP-?Prog|FTSH-1\d\d|SHF-1'),
        ('board_to_board', r'FMC|Samtec_ASP|DF40|M\.2|PCIe|PCI_?Express|PCBEdge|PCB-Edge|SODIMM|CardEdge|Mezzanine|Board_[AB]|B2B|Bus_PCI'),
        ('ffc_fpc', r'FFC|FPC'),
        ('sfp', r'SFP|QSFP'),
        ('header', r'PinHeader|PinSocket|Pin_Header|Socket_Strip|IDC-Header|IDC_Header|HDR-|Conn_0[12]x|CONN_0[12]X|Header|PinHd'),
        ('wire_to_board', r'JST|Molex|TerminalBlock|Terminal_?Block|Screw|Phoenix|Wuerth_6|WJ\d{3}|KF\d{3}|Micro-Fit|PicoBlade|Pico-Lock|wire2board|'
                          r'SolderWirePad|Wire_Pads|WirePad|Solderpad|Pad_D'),
    ]
    for typ, pat in rules:
        m = r(pat)
        if m:
            evs.append(ev('lib_id', f"'{m.group(0)}' in footprint/value", MODERATE))
            ctype = typ
            break
    else:
        ctype = None
    # pins and nets refine or decide
    if {'VBUS', 'CC1', 'CC2'} & fns or ({'D+', 'D-'} <= fns) or ({'DP', 'DM'} <= fns):
        evs.append(ev('pinfunction', 'USB pin functions (VBUS/CC/D+/D-)', STRONG))
        ctype = 'usb'
    if any(re.search(r'^(TD|RD|TX|RX|TRD|MDI)\d?[+-]', f) for f in fns) and ctype in (None, 'header', 'ethernet'):
        evs.append(ev('pinfunction', 'Ethernet pair pin functions', MODERATE))
        ctype = 'ethernet'
    sw_nets = [n for n in nets if re.search(r'SWDIO|SWCLK|^TCK$|^TMS$|^TDI$|^TDO$|JTAG|SWD|UPDI', n)]
    n_sig = len({p.net for p in part.pins if p.net and p.net not in roles.grounds and p.net not in roles.rails}) or 1
    if len(sw_nets) >= 2 and len(sw_nets) >= 0.3 * n_sig and ctype in (None, 'header', 'wire_to_board'):
        evs.append(ev('name', f"debug nets ({', '.join(sw_nets[:3])})", MODERATE))
        ctype = 'debug'
    can = [n for n in nets if re.search(r'CAN_?[HL]$|CANH|CANL|CAN.*[_.](H|L|DP|DN|P|N)$', n)]
    if len(can) >= 2 and ctype in (None, 'header', 'wire_to_board'):
        evs.append(ev('name', 'CAN_H/CAN_L nets', MODERATE))
        ctype = 'can'
    act = [p for p in part.pins if p.net and not p.nc]
    fed = {n for n in {p.net for p in act} if n in roles.rails or any(mains_pin(roles, q) for q in nl.pins(n))}
    pw = [p for p in act if p.net in fed or p.net in roles.grounds]
    rails_on = {p.net for p in act if p.net in fed}
    if act and rails_on and len(pw) >= 0.6 * len(act) and len({p.net for p in act}) <= 6 and ctype in (None, 'header', 'wire_to_board'):
        evs.append(ev('topology', f"{len(pw)}/{len(act)} pins on {'rails' if rails_on & roles.rails.keys() else 'the mains'} or ground ({', '.join(sorted(nl.nets[n].short for n in rails_on))[:60]})", MODERATE))
        ctype = 'power'
    if ctype is None:
        ctype = 'header' if part.npads >= 3 else 'wire_to_board'
        evs.append(ev('count', f"{part.npads} pads, no type keyword", 0.0))
    return ctype, evs


def _connector_types(nl: Netlist, roles: Roles):
    for ref, part in nl.parts.items():
        pr = roles.parts[ref]
        if pr.kind == 'connector':
            ct, evs = connector_type(nl, roles, part)
            pr.subtype = ct
            pr.evidence = pr.evidence + evs


# ------------------------------------------------------------------------------- differential pairs
def _pairs(nl: Netlist, roles: Roles):
    by_key = defaultdict(list)
    for net, nv in nl.nets.items():
        if net in roles.rails or net in roles.grounds or nv.nn.unconnected:
            continue
        s = nv.short
        if not s or nv.nn.auto:
            continue
        for i, ch in enumerate(s):
            if ch in POLARITY:
                by_key[(s[:i], s[i + 1:])].append((ch, net))
    seen = set()
    pairs = []
    for (pre, post), lst in by_key.items():
        chars = {c: n for c, n in lst}
        for c, o in COMPLEMENTS:
            if c not in chars or o not in chars:
                continue
            n, m = chars[c], chars[o]
            key = tuple(sorted((n, m)))
            if key in seen or n == m:
                continue
            base = (pre + '*' + post)
            evs = []
            ok_pol = True
            # these gates hold under a diff class too: in a class 'DIFF_90', USB-DPA/USB-DPB are the A and B ports' D+ lines
            if c in 'HL' and not re.search(r'CAN', base):
                ok_pol = False
            if c in 'AB' and not re.search(r'485|RS_?$|MODBUS|DMX', base):
                ok_pol = False
            if c in 'TC' and not re.search(r'CLK|CK', base):
                ok_pol = False
            if o == 'M' and not re.search(r'D\*|USB', base):
                ok_pol = False
            if re.search(r'XTAL|XIN|XOUT|OSC_?(IN|OUT)|^X[12]?\*', base):
                ok_pol = False          # a crystal's two terminals (XTALP/XTALN) are a resonator loop, not a pair
            if c == 'P':
                # the polarity letter must be a token of its own (_P, P$, DP, TXP), not inside a word
                left = pre[-1:] if pre else ''
                right = post[:1] if post else ''
                if right and right.isalpha():
                    ok_pol = False
                if left and left.isalpha() and left not in 'DXTKRSL' and not re.search(r'(TX|RX|CLK|CK|DQS|REFCLK|D|DAT|DATA|LANE)$', pre):
                    ok_pol = False
            if not ok_pol:
                continue
            seen.add(key)
            evs.append(ev('name', f"names '{nl.nets[n].short}'/'{nl.nets[m].short}' differ only in polarity", MODERATE))
            pa, pb = nl.nets[n], nl.nets[m]
            common = (pa.refs & pb.refs)
            ics = [r for r in common if roles.parts[r].kind in ('ic', 'module', 'connector')]
            if ics:
                evs.append(ev('topology', f"both nets reach {', '.join(sorted(ics)[:3])}", MODERATE))
            else:
                evs.append(ev('topology', 'no common IC or connector', -1.0))
            cl = (pa.netclass + ' ' + pb.netclass).upper()
            if HS_CLASS.search(pa.netclass.upper()) and HS_CLASS.search(pb.netclass.upper()):
                evs.append(ev('netclass', f"both nets in net class '{pa.netclass}'", STRONG))
            elif re.search(r'DIFF|ZDIFF|90R|100R|85R|USB|LVDS|PCIE|MDI|HDMI|TMDS|CLK DIFF|DDR DIFF|MGT|SERDES', cl):
                evs.append(ev('netclass', f"net class '{pa.netclass}'", MODERATE))
            pfa = {p.fn for p in pa.pins}
            pfb = {p.fn for p in pb.pins}
            if any(re.search(r'[+PN-]$|D[PMN]$', f) for f in pfa) and any(re.search(r'[+PN-]$|D[PMN]$', f) for f in pfb):
                evs.append(ev('pinfunction', 'complementary pin functions on the pair', WEAK))
            if any((roles.parts[r].kind in ('resistor', 'led', 'diode') and len(nl.parts[r].nets) == 2 or roles.parts[r].kind == 'optocoupler')
                   and {n, m} <= nl.parts[r].nets for r in common):
                if not any(roles.parts[r].kind == 'resistor' and 80 <= (V.resistance(nl.parts[r].value) or 0) <= 150 for r in common):
                    evs.append(ev('topology', 'a two-pin part spans the pair (LED or load, not a pair)', -1.5))
            iface, speed = name_iface(pa.short)
            if iface is None:
                iface, speed = name_iface(base.replace('*', 'P'))
            iface, speed = iface or 'unknown', speed or 'unknown'
            if iface == 'unknown' and cl.strip():
                iface, speed = name_iface(cl, skip=('i2c', 'uart', 'debug', 'spi', 'mdio'))
                iface, speed = iface or 'unknown', speed or 'unknown'
                if iface == 'unknown' and 'CAN' in cl:
                    iface, speed = 'can', 'ls'
            if iface in ('i2c', 'uart', 'debug', 'spi', 'mdio'):
                continue
            if iface == 'unknown' and any(roles.parts[r].kind == 'connector' and
                                          re.search(r'CSI|DSI|MIPI|CAMERA|CAM\b', nl.parts[r].text(), re.I) for r in common):
                iface, speed = 'mipi', 'hs'      # D0P/D0N, CLKP/CLKN on a camera or display FPC (RPI_CSI)
            if iface == 'unknown':
                if re.search(r'CLK|CK', base):
                    iface, speed = 'clock', 'hs'
                elif any(OPAMP_IN_PIN.match(f) or ANALOG_PIN.match(f) for f in pfa | pfb) or ANALOG_NET.search(base):
                    iface, speed = 'analog', 'analog'
            if iface == 'unknown':
                evs.append(ev('name', 'no interface keyword', -0.5))
            conf = confidence(evs, prior=-0.5)
            if conf < 0.5:
                continue
            kp, ren = _kicad_pair(n, m, pre, post, c, o)
            pairs.append(DiffPair(p=n, n=m, interface=iface, speed=speed, confidence=conf, evidence=evs, kicad_pair=kp, rename=ren))
    roles.pairs = pairs


def _kicad_pair(net_p: str, net_n: str, pre: str, post: str, c: str, o: str) -> tuple[bool, dict | None]:
    """Whether KiCad pairs the two net names itself (a +/- or P/N suffix followed only by digits or '_', upper case,
    haslam.route.rules.complement_net), and if not, names it would pair. net-role-classification.md: propose renames to
    _P/_N when a detected pair uses A/B, H/L, T/C, P/M or a polarity mark inside the name; never rely on them silently."""
    from haslam.route.rules import complement_net
    if complement_net(net_p) == net_n:
        return True, None
    tail = net_p.rsplit('/', 1)[-1]
    path = net_p[:len(net_p) - len(tail)]
    i = len(pre)
    if tail.upper() == pre + c + post and len(tail) == len(pre) + 1 + len(post):     # keep the designer's case
        pre, post = tail[:i], tail[i + 1:]
    stem = '_'.join(x.strip('_-. ') for x in (pre, post) if x.strip('_-. ')) or 'DIFF'
    ren = {'p': f"{path}{stem}_P", 'n': f"{path}{stem}_N", 'from': f"{c}/{o}"}
    if c == 'A':
        ren['note'] = "RS-485 A/B polarity differs between vendors: check which line is non-inverting before renaming"
    return False, ren


# ------------------------------------------------------------------------------- clocks, high speed, analog, rf, reset, signal
IFACE_CONN = {'usb3': ('usb',), 'hdmi': ('hdmi',), 'displayport': ('hdmi',), 'serdes': ('sfp', 'ethernet'), 'mipi': ('ffc_fpc',),
              'lvds': ('ffc_fpc',), 'pcie': ('card', 'board_to_board'), 'sata': (), 'ddr': ()}


def _iface_second_fact(roles: Roles, nv, iface: str):
    """Evidence beyond the net name that a net belongs to a gigabit interface, or None: an IC or module pin whose own
    function names the interface, or a connector of that interface."""
    for p in nv.pins:
        pr = roles.parts[p.ref]
        if pr.kind in ('ic', 'module') and p.fn and name_iface(p.fn) == (iface, 'gbps'):
            return ev('pinfunction', f"{iface} pin function {p.label}", MODERATE)
        if pr.kind == 'connector' and pr.subtype in IFACE_CONN.get(iface, ()):
            return ev('topology', f"{pr.subtype} connector {p.ref}", MODERATE)
    return None


def _signal_roles(nl: Netlist, roles: Roles):
    g = set(roles.grounds)
    pair_of = {}
    for dp in roles.pairs:
        pair_of[dp.p] = dp
        pair_of[dp.n] = dp
    xtal_nets = {}
    osc_out = {}
    for ref, part in nl.parts.items():
        pr = roles.parts[ref]
        if pr.kind == 'crystal':
            for p in part.active_pins():
                if p.net not in g:
                    xtal_nets[p.net] = ref
        if pr.kind == 'oscillator':
            for p in part.active_pins():
                if p.net not in g and p.net not in roles.rails and re.match(r'^(OUT\w*|CLK\w*|OUTPUT|3|Q|FOUT)$', p.fn or p.number):
                    osc_out[p.net] = ref
    opamp_in = {}
    for ref, part in nl.parts.items():
        pr = roles.parts[ref]
        # an IC known only by its pins: '+' and '-' (or IN+/IN-) make it an amplifier (THAT1512, INA-style parts)
        amp_pins = pr.kind == 'ic' and pr.subtype in (None, 'sensor') and (
            {'+', '-'} <= {p.fn for p in part.pins} or sum(bool(re.match(r'^(IN[+-]|[+-]IN)$', p.fn)) for p in part.pins) >= 2)
        if pr.kind == 'ic' and pr.subtype == 'battery_monitor':
            for p in part.active_pins():
                if p.net not in g and p.net not in roles.rails and re.match(r'^(VC\d+[A-Z]?|C\d+|S\d+|SR[PN]|BAT|TS\d)$', p.fn):
                    opamp_in[p.net] = (ref, p)
        if pr.kind == 'ic' and (pr.subtype in ('opamp', 'adc_dac', 'current_sense') or amp_pins):
            for p in part.active_pins():
                if p.net in g or p.net in roles.rails:
                    continue
                if OPAMP_IN_PIN.match(p.fn) or (pr.subtype != 'opamp' and ANALOG_PIN.match(p.fn)):
                    opamp_in[p.net] = (ref, p)
    for net, nv in nl.nets.items():
        if net in roles.nets:          # ground, rail, switch node
            continue
        s = nv.short
        cands = {}

        def add(role, sub, evs, prior=-1.0, **attrs):
            c = confidence(evs, prior)
            if c >= 0.5 and (role not in cands or c > cands[role][0]):
                cands[role] = (c, sub, evs, attrs)
        if nv.nn.unconnected or (len(nv.pins) <= 1 and not nv.netclass):
            roles.nets[net] = NetRole(net, 'no_connect', 'single_pin', 0.95, [ev('count', f"{len(nv.pins)} pin(s)", 3.0)])
            continue
        pins = nv.pins
        fns = [p.fn for p in pins]
        # RF
        evs = []
        if RF_NET.search(s):
            evs.append(ev('name', f"name '{s}'", MODERATE))
        rfp = [p for p in pins if RF_PIN.search(p.fn) and roles.parts[p.ref].kind in ('ic', 'module')]
        if rfp:
            evs.append(ev('pinfunction', f"RF pin {rfp[0].label}", STRONG))
        ant = [p for p in pins if roles.parts[p.ref].kind == 'antenna' or (roles.parts[p.ref].kind == 'connector' and roles.parts[p.ref].subtype == 'rf')]
        if ant:
            evs.append(ev('topology', f"{roles.parts[ant[0].ref].kind} {ant[0].ref}", STRONG))
        if evs:
            add('rf', 'rf', evs, prior=-1.5)
        # clocks
        evs = []
        if net in xtal_nets:
            evs.append(ev('topology', f"crystal {xtal_nets[net]} terminal", STRONG + 1))
        if net in osc_out:
            evs.append(ev('topology', f"oscillator {osc_out[net]} output", STRONG + 1))
        xp = [p for p in pins if XTAL_PIN.search(p.fn) and not re.search(r'SWCLK|TCK|JTAG', p.fn) and roles.parts[p.ref].kind in ('ic', 'module')]
        if xp:
            evs.append(ev('pinfunction', f"clock pin {xp[0].label}", MODERATE if (net in xtal_nets or net in osc_out) else WEAK))
        if CLOCK_NET.search(s) and not re.search(r'SCL|I2C|SWCLK|SWDCLK|TCK|JTAG|SWD', s):
            evs.append(ev('name', f"name '{s}'", MODERATE))
        if evs:
            sub = 'xtal' if net in xtal_nets else 'oscillator_out' if net in osc_out else (
                'diff_clock' if net in pair_of else 'bus_clock' if re.search(r'SCK|SCLK|SPI|QSPI|SD|MMC|BCLK|LRCLK|MCLK', s) else 'clock')
            add('clock', sub, evs, prior=-1.0, source=xtal_nets.get(net) or osc_out.get(net))
        # high-speed interfaces and pairs
        evs = []
        iface, speed = name_iface(s)
        named = bool(iface and speed in ('gbps', 'hs', 'medium'))
        dp = pair_of.get(net)
        if dp and dp.interface not in ('analog',):
            iface, speed = dp.interface if dp.interface != 'unknown' else iface, dp.speed if dp.speed != 'unknown' else speed
            evs.append(ev('topology', f"member of differential pair {dp.p}/{dp.n}", MODERATE))
        cl = nv.netclass.upper()
        # a high-speed or diff class makes a net fast by itself, except a sideband line the class sweeps in (HDMI_HPD in 'HDMI')
        hs_cls = bool(HS_CLASS.search(cl)) and speed != 'ls' and not SIDEBAND.search(s)
        if hs_cls and not (iface and speed in ('gbps', 'hs', 'medium')):
            ci, cs = name_iface(cl, skip=('i2c', 'uart', 'debug', 'spi', 'mdio'))
            iface, speed = (ci, cs) if ci and cs in ('gbps', 'hs', 'medium') else ('unknown', 'hs')
        if iface and speed in ('gbps', 'hs', 'medium'):
            if named:
                evs.append(ev('name', f"interface keyword in '{s}' ({iface})", MODERATE))
            if hs_cls:
                evs.append(ev('netclass', f"net class '{nv.netclass}' names a high-speed or diff-pair class", STRONG))
            elif HS_CLASS_ANY.search(cl):
                evs.append(ev('netclass', f"net class '{nv.netclass}'", MODERATE))
            if speed == 'gbps' and not dp and not any(e.kind == 'netclass' for e in evs):
                # a gigabit name needs a second fact: a pair (above), a net class (above), or a pin function or a
                # connector of that interface; a name alone ('PCIE_3V3', 'ROM_A13') is not a fast net
                second = _iface_second_fact(roles, nv, iface)
                evs.append(second or ev('name', f"only the name says {iface}: no pair, net class, {iface} pin function "
                                                f"or {iface} connector", -1.5))
            if iface == 'usb2' and not any(roles.parts[p.ref].subtype == 'usb' or re.search(r'USB|D[+-PMN]$|DP|DM', p.fn) for p in pins):
                evs.append(ev('topology', 'no USB connector or USB-named pin on the net', -1.0))
            add('high_speed', iface, evs, prior=-0.5, interface=iface, speed=speed)
        # analog-sensitive
        evs = []
        # KiCad's generated name ('Net-(FB1-Pad1)', 'Net-(U4-RSET)') is no designer's word: its reference is a part kind
        # (FB1 is a ferrite, not feedback), so only its pin name is read, and a pad number says nothing
        sa = s
        if nv.nn.auto:
            m = re.match(r'^NET-\((.+?)-(.+)\)$', s)
            sa = '' if not m or re.fullmatch(r'(PAD|PIN)?_?\d+', m.group(2)) else m.group(2)
        if sa and ANALOG_NET.search(sa) and not re.search(r'REFCLK|SCK|CLK', sa):
            if ANALOG_CTRL_SUFFIX.search(sa):
                evs.append(ev('name', f"analog word with a control suffix in '{s}' (an enable, alert, detect or select line)", -STRONG))
            else:
                evs.append(ev('name', f"name '{s}'", MODERATE))
        no_ana = ('logic', 'memory', 'motor_driver', 'gate_driver', 'load_switch')    # AIN1/BIN2 on a bridge driver are logic inputs
        ap = [p for p in pins if ANALOG_PIN.match(p.fn) and roles.parts[p.ref].kind in ('ic', 'module') and p.fn not in ('-', '+')
              and roles.parts[p.ref].subtype not in no_ana]
        alt = [p for p in pins if '/' in p.fn and any(ANALOG_PIN.match(x) for x in p.fn.split('/')) and roles.parts[p.ref].kind in ('ic', 'module')
               and roles.parts[p.ref].subtype not in no_ana]
        # a converter's or charger's programming pin (LTC4054 PROG: its voltage reads the charge current; ISET, ILIM, RSET
        # take a resistor that sets a current): an analog node, not the MCU boot pin of the same name
        prog = [p for p in pins if PROG_PIN.match(p.fn) and roles.parts[p.ref].kind == 'ic' and roles.parts[p.ref].subtype in PROG_SUBS]
        # an MCU pin whose symbol names only its GPIO ('IO35' on an ESP32) but that the vendor's pin table lists as an ADC
        # input (haslam.circuit.mcu_pins): the same weight as a named analog alternate, so an analog name on it (ADC_BAT)
        # has the second fact, and the pin alone (IO32 as I2C) does not make a net analog
        adc = [(p, ch) for p in pins if roles.parts[p.ref].kind in ('ic', 'module') and roles.parts[p.ref].subtype not in no_ana
               for ch in [adc_channel(nl.parts[p.ref].text(), p.fn)] if ch]
        if ap:
            evs.append(ev('pinfunction', f"analog pin {ap[0].label}", MODERATE))
        elif prog:
            evs.append(ev('pinfunction', f"current-setting pin {prog[0].label} of {roles.parts[prog[0].ref].subtype} {prog[0].ref}", MODERATE))
        elif alt:
            evs.append(ev('pinfunction', f"pin with an analog alternate function {alt[0].label}", WEAK))
        elif adc:
            (p, (ch, src)), = adc[:1]
            evs.append(ev('table', f"{p.label} of {nl.parts[p.ref].value} is ADC input {ch} ({src.split(' http')[0]})", WEAK))
        if net in opamp_in:
            ref, p = opamp_in[net]
            evs.append(ev('topology', f"input of {roles.parts[ref].subtype} {ref} ({p.label})", STRONG))
        if net in xtal_nets:
            evs.append(ev('topology', 'crystal terminal (high impedance)', MODERATE))
        if evs and roles.caps_to.get(net) and any(roles.parts[p.ref].kind == 'resistor' for p in pins):
            # a series resistor and a capacitor to ground: an RC filter, the usual front end of an ADC or sense input;
            # the topology layer that lifts an analog name above the gate (ADC_IN0 with its anti-alias RC)
            evs.append(ev('topology', f"RC filter: resistor and capacitor {roles.caps_to[net][0][0]} to ground", WEAK))
        if evs:
            sub = 'adc_input' if re.search(r'ADC|AIN|AN\d', s + ' '.join(fns)) else 'reference' if re.search(r'REF', s + ' '.join(fns)) else (
                'feedback' if re.search(r'(^|[^A-Z])V?FB|COMP', s + ' ' + ' '.join(fns)) else 'sense' if re.search(r'SENSE|SNS|CS[PN+-]|ISNS|IMON|SHUNT|CURR|SR[PN]\b', s + ' ' + ' '.join(fns))
                or (net in opamp_in and roles.parts[opamp_in[net][0]].subtype == 'current_sense')
                else 'audio' if re.search(r'AUDIO|MIC|LINE|HP|SPDIF|DRY|WET|MIX|VOL|PREAMP', s)
                else ('cell_sense' if roles.parts[opamp_in[net][0]].subtype == 'battery_monitor' else 'opamp_input') if net in opamp_in else 'analog')
            # names are the lowest layer: a name alone stays below the 0.5 gate (prior -1.6 + MODERATE -> 0.48) where the
            # pin layer could have spoken and did not. Where it cannot speak (no IC or module pin on the net, or only pins
            # without a name or type: an unannotated KiCad 5 or imported board), silence is missing data, not evidence
            # against, and the name decides at the old prior (0.5): Vref, AUDIO_IN, STACK-CURRENT on such boards
            icp = [p for p in pins if roles.parts[p.ref].kind in ('ic', 'module')]
            mute = all(unnamed(p) and not p.ptype for p in icp)
            named = any(e.kind == 'name' and e.weight > 0 for e in evs)
            if named and mute:
                evs.append(ev('pinfunction', 'no named or typed IC pin on the net: the name is the only layer', 0.0))
            add('analog', sub, evs, prior=-1.5 if any(e.weight > 0 and e.kind != 'name' for e in evs) or (named and mute) else -1.6)
        # reset / boot
        evs = []
        if RESET_NET.search(s):
            evs.append(ev('name', f"name '{s}'", MODERATE))
        rp = [p for p in pins if RESET_PIN.match(p.fn) and roles.parts[p.ref].kind in ('ic', 'module') and roles.parts[p.ref].subtype not in ('regulator_linear', 'regulator_switching', 'regulator_module', 'load_switch', 'charger', 'pmic')
              and not (re.match(r'^(EN|RUN)$', p.fn, re.I) and not (roles.parts[p.ref].kind == 'module' or roles.parts[p.ref].subtype in ('mcu', 'rf', 'fpga')))]
        if rp:
            evs.append(ev('pinfunction', f"reset pin {rp[0].label}", MODERATE))
        if evs:
            add('reset', 'reset', evs, prior=-1.0)
        evs = []
        bst = [p for p in pins if BOOT_PIN.match(p.fn) and roles.parts[p.ref].subtype in POWER_SUBS + ('regulator_switching', None)
               and roles.parts[p.ref].kind == 'ic' and any(roles.parts[q.ref].kind == 'capacitor' for q in pins)]
        if bst:
            # a converter's bootstrap node (BST/BOOT to a capacitor): it rides on the switch node, it is no boot strap
            roles.nets[net] = NetRole(net, 'signal', 'bootstrap', 0.8, [ev('pinfunction', f"bootstrap pin {bst[0].label} with a capacitor", STRONG)])
            continue
        if BOOT_NET.search(s):
            evs.append(ev('name', f"name '{s}'", MODERATE))
        bp = [p for p in pins if BOOTSEL_PIN.match(p.fn) and roles.parts[p.ref].kind in ('ic', 'module') and roles.parts[p.ref].subtype in ('mcu', 'fpga', None)
              and (not re.match(r'^(IO0|GPIO0)$', p.fn, re.I) or re.search(r'ESP32|ESP8266|ESP-|WROOM|WROVER', nl.parts[p.ref].text(), re.I))]
        if bp:
            evs.append(ev('pinfunction', f"boot-strap pin {bp[0].label}", WEAK + 0.3))
        if evs:
            add('boot', 'boot', evs, prior=-1.0)
        order = ('rf', 'clock', 'high_speed', 'analog', 'reset', 'boot')
        best = next((r for r in order if r in cands), None)
        if best is None:
            sub, sp = name_iface(s)
            if sub is None:
                sub = 'auto' if nv.nn.auto else 'signal'
            roles.nets[net] = NetRole(net, 'signal', sub, 0.6, [ev('derived', 'no specific role matched', 0.0)],
                                      # a fast name that did not pass the high-speed gate above ('ROM_A13') is no
                                      # evidence of the interface's edge either
                                      attrs={'interface': sub, 'speed': sp if sp == 'ls' else 'unconfirmed'}
                                      if sub not in ('auto', 'signal') else {})
            continue
        c, sub, evs, attrs = cands[best]
        nr = NetRole(net, best, sub, c, evs, attrs=dict(attrs))
        nr.tags = {r: round(cands[r][0], 3) for r in cands if r != best}
        if best == 'clock' and 'high_speed' in cands and sub not in ('xtal', 'oscillator_out'):
            for k, x in cands['high_speed'][3].items():      # a bus's clock line is part of the bus (SPI_SCK, SD_CLK)
                nr.attrs.setdefault(k, x)
        if net in pair_of:
            dp = pair_of[net]
            nr.attrs['pair'] = dp.n if net == dp.p else dp.p
        roles.nets[net] = nr
    # pairs: tag rails/grounds never; record interface on pair members already roled as clock etc.
    for dp in roles.pairs:
        for n in (dp.p, dp.n):
            nr = roles.nets.get(n)
            if nr and 'pair' not in nr.attrs:
                nr.attrs['pair'] = dp.n if n == dp.p else dp.p


# ------------------------------------------------------------------------------- local part roles
# How a rail capacitor is classed for high-frequency decoupling (docs/topics/rules/decoupling-pdn.md, rule 1:
# "lowest mounting inductance closest"). 'package': a small non-polarized chip (HF_CHIP_SIZES) is HF-capable at
# any value, because an MLCC's ESL is set by its body and mounting, not its capacitance (Bogatin, Smith & Sandler
# 2020: a 10 uF and a 0.1 uF MLCC in one body have "exactly the same high frequency impedance"; Archambeault 2009:
# 0402 < 0603 < 0805 connection inductance at every via depth); larger bodies, through-hole and unknown packages
# fall back to the value classes. 'value': the value classes alone (<= 1 uF HF, >= 4.7 uF bulk), as before.
# 0805 is in: at equal mounting it costs 0.3 nH over an 0402 (Archambeault's 10 mil row: 1.2 vs 0.9 nH), less than a
# 50 mil pad-to-via trace adds (+0.5 nH) or 10 mil more via depth; KYOCERA AVX measures 0.1 uF at 0.87 / 1.05 / 1.20 nH
# for 0603 / 0805 / 1206 with ESL independent of value within +-10 %; AMD UG483 calls its 4.7 uF 0805 the "PCB
# high-frequency" capacitor (ESL <= 0.5 nH, Table 2-5). 1206 and larger stay with the value classes.
CAP_CLASS = 'package'
HF_CHIP_SIZES = ('01005', '0201', '0402', '0603', '0805')


def cap_class(part: Part, mode: str | None = None) -> tuple[str, float | None, list]:
    """('hf' | 'mid' | 'bulk', farads, evidence) for a rail capacitor, from body and value (`mode`, default
    CAP_CLASS). 'value' answers a different question: how much charge it holds (a converter's loop and a bias
    pin take capacitors by value), not how fast it delivers it (a load's pins take low-inductance bodies)."""
    c = V.capacitance(part.value)
    if c is None:
        c = V.capacitance(str(part.fields.get('Capacitance') or part.fields.get('Val') or ''))
    pk = part.package
    evs = []
    if part.capacitor.polarized:
        evs.append(ev('footprint', f"polarized body '{pk.text}' ({part.capacitor.tech}: '{part.capacitor.why}')", STRONG))
        return 'bulk', c, evs
    if (mode or CAP_CLASS) == 'package' and pk.size in HF_CHIP_SIZES and not pk.through_hole:
        # the body, not the value, sets an MLCC's inductance: a 10 uF 0402 decouples as well as a 100 nF 0402
        evs.append(ev('footprint', f"non-polarized {pk.size} chip ({V.si(c, 'F')}): low-inductance body", MODERATE))
        return 'hf', c, evs
    if c is not None:
        if c <= 1.0e-6 + 1e-12:
            evs.append(ev('value', f"{V.si(c, 'F')} (<= 1 uF)", MODERATE))
            return 'hf', c, evs
        if c >= 4.7e-6 - 1e-12:
            evs.append(ev('value', f"{V.si(c, 'F')} (>= 4.7 uF)", MODERATE))
            return 'bulk', c, evs
        evs.append(ev('value', f"{V.si(c, 'F')} (between 1 and 4.7 uF)", WEAK))
        return 'mid', c, evs
    if pk.size in ('01005', '0201', '0402', '0603'):
        evs.append(ev('footprint', f"value unreadable; {pk.size} body", WEAK))
        return 'hf', None, evs
    if pk.size in ('1206', '1210', '1812', '2220') or pk.through_hole:
        evs.append(ev('footprint', f"value unreadable; large body '{pk.text}'", WEAK))
        return 'bulk', None, evs
    evs.append(ev('value', 'value and body unreadable', 0.0))
    return 'mid', None, evs


def _part_roles(nl: Netlist, roles: Roles):
    g = set(roles.grounds)
    rails = set(roles.rails)
    for ref, part in nl.parts.items():
        pr = roles.parts[ref]
        k = pr.kind
        t = nl.two_nets(part)
        evs = []
        role = k
        if k == 'capacitor' and t:
            a, b = t
            if (a in g) != (b in g):
                other = b if a in g else a
                cls, farads, cevs = cap_class(part)
                pr.attrs['farads'] = farads
                pr.attrs['class'] = cls
                if other in rails or roles.caps_to.get(other) and len(roles.caps_to[other]) >= 1 and other not in roles.switch_nodes:
                    if other in rails:
                        role = 'bulk' if cls == 'bulk' else 'decoupling'
                        evs = [ev('topology', f"between rail '{nl.nets[other].short}' and ground '{nl.nets[b if a == other else a].short}'", STRONG)] + cevs
                    else:
                        role = 'filter_to_ground'
                        evs = [ev('topology', f"from signal net '{nl.nets[other].short}' to ground", MODERATE)] + cevs
                if roles.nets.get(other) and roles.nets[other].role == 'clock' and roles.nets[other].subrole == 'xtal':
                    role = 'crystal_load'
                    evs = [ev('topology', f"from crystal net '{nl.nets[other].short}' to ground", STRONG)] + cevs
                if a in g and b in g:
                    role = 'ground_tie'
            elif a in g and b in g:
                role = 'ground_tie'
                evs = [ev('topology', 'between two ground nets', STRONG)]
            elif a in rails and b in rails:
                role = 'rail_to_rail'
                evs = [ev('topology', 'between two rails', MODERATE)]
            else:
                role = 'series_or_coupling'
                if a in roles.switch_nodes or b in roles.switch_nodes:
                    role = 'bootstrap_or_snubber'
                evs = [ev('topology', 'between two non-ground nets', WEAK)]
        elif k == 'resistor' and t and len(part.active_pins()) <= 2:
            ohm = V.resistance(part.value)
            if ohm is None:
                ohm = shunt_ohms(part.text())
            pr.attrs['ohms'] = ohm
            a, b = t
            if ohm is not None and 0 < ohm <= 0.2:
                role = 'shunt'
                evs = [ev('value', f"{V.si(ohm, 'Ω')} (<= 0.2 ohm)", STRONG)]
            elif ohm == 0:
                role = 'zero_ohm'
                evs = [ev('value', '0 ohm', STRONG)]
            elif (a in rails or b in rails) and not (a in g or b in g):
                sig = b if a in rails else a
                if sig in rails:
                    role = 'series_power'
                    evs = [ev('topology', 'between two rails', MODERATE)]
                else:
                    role = 'pull_up'
                    evs = [ev('topology', f"from rail to '{nl.nets[sig].short}'", MODERATE)]
            elif (a in g) != (b in g):
                sig = b if a in g else a
                role = 'pull_down'
                evs = [ev('topology', f"from '{nl.nets[sig].short}' to ground", WEAK)]
                if sig in roles.nets and roles.nets[sig].role == 'switch_node':
                    role = 'snubber'
            else:
                role = 'series'
                evs = [ev('topology', 'between two signal nets', WEAK)]
                sa, sb = roles.nets.get(a), roles.nets.get(b)
                if ohm is not None and 80 <= ohm <= 150 and any(dp for dp in roles.pairs if {dp.p, dp.n} == {a, b}):
                    role = 'termination'
                    evs = [ev('topology', 'across a differential pair', STRONG)]
                elif any(x and x.role == 'high_speed' for x in (sa, sb)) and ohm is not None and ohm <= 100:
                    role = 'series_termination'
                    evs.append(ev('value', f"{V.si(ohm, 'Ω')} on a high-speed net", MODERATE))
        elif k == 'resistor' and len(part.active_pins()) >= 3:
            ohm = V.resistance(part.value)
            if ohm is None:
                ohm = shunt_ohms(part.text())
            if ohm is not None and ohm <= 0.2:
                role = 'shunt'
                pr.attrs['ohms'] = ohm
                evs = [ev('value', f"{V.si(ohm, 'Ω')}, four terminals (Kelvin)", STRONG)]
        elif k == 'ic':
            sub = pr.subtype or 'ic'
            role = {'regulator_linear': 'regulator', 'regulator_switching': 'regulator', 'regulator_module': 'regulator',
                    'charge_pump': 'regulator', 'pmic': 'regulator', 'charger': 'charger'}.get(sub, sub)
            if sub in ('regulator_linear', 'regulator_switching', 'regulator_module', 'charge_pump', 'pmic'):
                pr.attrs['regulator'] = {'regulator_linear': 'linear', 'regulator_switching': 'switching', 'regulator_module': 'module',
                                         'charge_pump': 'charge_pump', 'pmic': 'pmic'}[sub]
                rv = part_vout(part)
                if rv:
                    pr.attrs['vout'] = belief(rv[0], 'V', f"part number '{rv[1]}'", rv[0] * 0.97, rv[0] * 1.03)
            elif sub is None and _looks_like_regulator(part, roles):
                role = 'regulator'
                pr.subtype = _looks_like_regulator(part, roles)
                pr.attrs['regulator'] = 'switching' if pr.subtype == 'regulator_switching' else 'linear'
                evs = [ev('pinfunction', 'regulator pin set (VIN/VOUT/GND, SW/FB)', MODERATE)]
        elif k == 'diode':
            role = pr.subtype or 'diode'
        elif k == 'transistor':
            role = 'transistor'
        elif k == 'connector':
            role = f"connector_{pr.subtype}"
        pr.role = role
        if evs:
            pr.evidence = list(pr.evidence) + evs
        if role != k:
            pr.confidence = min(pr.confidence, confidence(evs, prior=0.0)) if evs else pr.confidence


def _looks_like_regulator(part: Part, roles: Roles) -> str | None:
    fns = {p.fn for p in part.pins}
    n = len(part.active_pins())
    if n > 16:
        return None
    if any(SW_PIN.match(f) for f in fns) and any(IN_PIN.match(f) for f in fns) and (any(FB_PIN.match(f) for f in fns) or n <= 8):
        return 'regulator_switching'
    has_in = any(IN_PIN.match(f) for f in fns)
    has_out = any(OUT_PIN.match(f) for f in fns) or any(p.ptype == 'power_out' for p in part.pins)
    has_g = any(GND_PIN.match(f) for f in fns)
    if has_in and has_out and has_g and n <= 8:
        return 'regulator_linear'
    return None
