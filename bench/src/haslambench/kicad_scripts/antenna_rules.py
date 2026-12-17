# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Which board copper is an antenna's radiator, and so given by the task (task spec 12).

A task starts from the circuit and the outline: prepare strips the human's net-carrying copper pours
and copper graphics with the routing (pcbnew_ops._given_copper). An antenna's radiator is the
exception. Its geometry is tuned (length to the wavelength, the feed and the ground clearance as the
designer drew them), so it is part of the design the task states, like the outline, not copper a
method should redraw.

Pure Python (no pcbnew): pcbnew_ops.py feeds it the footprints' facts and the copper's nets, and the
unit tests call it directly. The rules follow the placer's antenna model (haslam.place.antenna, branch
fix/placer-courtyard-cover; reimplemented here so the benchmark depends on neither that module nor
haslam): the patterns mirror haslam.circuit.roles (PREFIX, TEXT_RULES, LIB_RULES, RF_NET, GND_NET).

A part is an antenna when its reference prefix (AE, ANT), value or library says so, or its footprint
name starts with ANT or Antenna as a word (easyeda2kicad:ANT-SMD_L3.2-W1.6 under reference U6), and
it is no connector (mech_rules: an SMA or U.FL jack carries RF but radiates nothing).

A net carries RF when its name says so (RF_NET; ground and supply rails never: a ground pour is the
method's plane, and a supply rail is DC, decoupled to ground, so it radiates nothing even when an antenna
part's pad is on it (an active antenna's bias) or its name carries RF (3.3V_RF, a radio's supply)), or it is named after an antenna part's pin (Net-(AE1-Pad1)), or it reaches an
antenna part's pad.

Board copper on an RF net is the radiator when it has an open end: it joins at most one pad. Copper
between two pads is a conductor (a feed line, a matching network's pour), which the method routes.
"""
import re

# haslam.circuit.roles.PREFIX: reference prefixes whose strongest kind is antenna
ANTENNA_PREFIXES = ("AE", "ANT")
# haslam.circuit.roles.TEXT_RULES (antenna): value, description or part number
ANTENNA_TEXT = re.compile(r'\bantenna\b|\bANT[-_ ]\w|\b2450AT|\bW3\d{3}\b|\bAH316|\bchip ant|\bPCB_?ant|\bRF_Antenna',
                          re.I)
# haslam.circuit.roles.LIB_RULES (antenna), case-sensitive: library id
ANTENNA_LIB = re.compile(r'RF_Antenna|Antenna|(^|[_:])ANT_|_ANT(_|$)|PCB_Antenna')
# haslam.place.antenna._NAME: a footprint name (after the library) that starts with an antenna word
ANTENNA_NAME = re.compile(r'^(ANT|Antenna|ANTENNA)([-_ .]|\d|$)')
# haslam.circuit.roles.RF_NET and GND_NET (case-insensitive)
RF_NET = re.compile(r'(^|[^A-Z])(RF|ANT|ANTENNA|RFIN|RFOUT|RF_?IN|RF_?OUT|LNA|PA_?OUT|2G4|GNSS|GPS|LORA|SUBGHZ|915|868|433|'
                    r'BLE_?ANT|WIFI_?ANT|RFIO|U\.?FL|SMA|COAX|50R|50OHM)([^A-Z]|$)', re.I)
GND_NET = re.compile(r'(^|[^A-Z])(A|D|P|S|C|E)?GND|^VSS|^0V$|^GND|GND$|GROUND', re.I)
# haslam.circuit.roles.PWR_NET and NEG_PWR_NET (case-insensitive): the rail-name evidence of roles._rails
PWR_NET = re.compile(r'^(\+?\d+(\.\d+)?V\d*\w*|\+[A-Z0-9_.]+|V(CC|DD|BUS|IN|SYS|BAT|MOT|M|PP|REG|CORE|CAP|S|IO|LOGIC|AUX|LED|DRV|SUP)\w*|'
                     r'[AD]V(DD|CC)\w*|P\d+V\d*\w*|\d+V\d+\w*|[0-9]+V[0-9]*_?\w*|-\d+(\.\d+)?V\w*|V_?\d+V\d*|VDD_?\w+|VCC_?\w+|'
                     r'BATT?\+?|VBATT?\w*|PWR\w*|POWER\w*|SUPPLY\w*|RAW|VUSB\w*|USB_?5V|USB_?VBUS|VIN_?\w*|VOUT\w*|V_\w+|'
                     r'\w+_(3V3|5V|1V8|12V|24V|3V|VCC|VDD))$', re.I)
NEG_PWR_NET = re.compile(r'(^|[^A-Z])(BAT\w?|BATT\w*|PACK|CELL|PWR|POWER|DC|MAINS|CHG|SUPPLY|LOAD|B|P)\s*_?\s*(-|NEG|MINUS)$|^-$',
                         re.I)
# KiCad's generated name of a net named after one pin: Net-(<ref>-Pad<n>), Net-(<ref>-<pin name>)
AUTO_NET = re.compile(r'(?:^|/)(?:Net|unconnected)-\(([A-Za-z_#]+\d*)-')


def ref_prefix(ref):
    m = re.match(r'[A-Za-z_#]+', ref or "")
    return m.group(0).upper().rstrip("_") if m else ""


def antenna_part(fp, connector=False):
    """Why footprint fp (dict: ref, lib, name, value, desc) is an antenna ('' when it is not). connector: the
    place-fixed classifier calls it a connector (mech_rules), which no antenna is."""
    if connector:
        return ""
    ref, lib, name = fp.get("ref") or "", fp.get("lib") or "", fp.get("name") or ""
    if ref_prefix(ref) in ANTENNA_PREFIXES:
        return f"reference {ref}"
    text = " ".join(fp.get(k) or "" for k in ("value", "desc"))
    m = ANTENNA_TEXT.search(text)
    if m:
        return f"value or description {m.group(0)!r}"
    lib_id = f"{lib}:{name}" if lib else name
    m = ANTENNA_LIB.search(lib_id)
    if m:
        return f"library {lib_id}"
    if ANTENNA_NAME.match(name):
        return f"footprint {name} names an antenna"
    return ""


def _short(net):
    return (net or "").rsplit("/", 1)[-1]


def rail(net):
    """A ground or supply rail by name (haslam.circuit.roles: GND_NET, PWR_NET, NEG_PWR_NET): DC copper, never a
    radiator."""
    s = _short(net)
    return bool(GND_NET.search(s) or PWR_NET.search(s) or NEG_PWR_NET.search(s))


def rf_net(net, antenna_refs=(), antenna_nets=()):
    """Why net carries RF ('' when it does not): its name, the antenna whose pin it is named after, or an antenna
    part's pad on it. antenna_refs: references of antenna parts; antenna_nets: nets their pads are on."""
    if not net or rail(net):
        return ""
    if RF_NET.search(_short(net)):
        return f"RF net {net}"
    m = AUTO_NET.search(net)
    if m and (m.group(1) in antenna_refs or ref_prefix(m.group(1)) in ANTENNA_PREFIXES):
        return f"net {net} named after antenna {m.group(1)}"
    if net in antenna_nets:
        return f"net {net} of an antenna's pad"
    return ""


def radiator(net, pads_joined, antenna_refs=(), antenna_nets=()):
    """Why copper on `net` that touches `pads_joined` pads is an antenna's radiator ('' when it is not): an RF net,
    and an open end (it joins at most one pad; copper between two pads is a conductor the method routes)."""
    why = rf_net(net, antenna_refs, antenna_nets)
    if not why or pads_joined > 1:
        return ""
    return f"{why}, open end (joins {pads_joined} pad{'s' if pads_joined != 1 else ''})"
