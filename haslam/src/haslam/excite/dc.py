# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The DC band: where each rail's current flows in the copper, and what it costs there.

Power flow. Every rail of the brief has a source part; its loads are the parts that draw supply
current from it (an IC only through its supply pins) and return it at their own ground pads,
with class-prior currents (haslam.route.critical_rails.load_current, E5) as intervals x/3 .. x3, or
the intent file's. Each load's current is walked back to the board's input through the chain of
parts that feed its rail, so every copper island balances (KCL) and the ground copper carries
each return to where it really goes (a do-not-populate part takes no part in it):

    external source (connector, battery)  delivers I at its rail pads, takes it back at its ground pads; a
                                           rail with no source part whose voltage the facts state is fed
                                           at the connector on it
    linear (LDO, charger, load switch)     takes I from its input rail, delivers it to its output; also any
                                           part the facts give as the rail's source from another rail
                                           (nets.<rail>.from, a load switch transistor)
    switching regulator (no cell found)    takes I Vout / (eta Vin) from its input, the rest to ground
    commutation cell (haslam.circuit)         its inductor and rectifier conduct (lumped into the copper);
                                           the switches are injected: boost: the switch takes I_L - I_out
                                           to ground, I_L = I_in = I_out / (1 - D) with D = 1 - V_in eta /
                                           V_out; buck: the input gives I_in = D I_out / eta (the power
                                           balance), the high side D I_out, the cell's losses return through
                                           its ground; synchronous rectifiers likewise (haslam.physics.converter);
                                           a 4-switch buck-boost drives I_L out of SW1, takes it back at SW2
                                           and delivers I_out at its output pins. With the facts' eta,
                                           I_in = I_out Vout / (eta Vin); an input with no feed of its own
                                           enters at the controller

Every load draws its own current (the facts' I_A, the part table's supply current, for a motor driver with its own
output transistors added once to its motor's class current, on the pin that feeds them, else a class prior:
a sense, monitor or data-converter IC microamperes to milliamperes; a connector's export the facts do not state,
EXPORT_SHARE of its rating, and the evaluation asks for it), whatever feeds its rail. A rail fed by a cell carries the sum of its loads' currents
(and of the regulators it feeds, through their ratios); the cell's I_A interval (the AC ledger's, the
operating range the switching harms use) only bounds it from above.

What the parts are rated for bounds both ends (haslam.circuit.part_limits.limits): a feed gives no more than its rated output
in place of the rating of its class, and the class current of a converter that the plan knows no output of is no more than it takes at full
load (its input current there, else its output power over its efficiency and the rail's voltage). A stated current is not bounded. The notes and the ledger's basis tell each. The mains input of a module (vin_ac_min_V) is no part of the plan.

Observers (requirements: the intent file's, else these priors):

    loss     copper dissipation (sum of J V over the pads, less the lumped parts' own) against
             LOSS_SHARE of the power the loads take
    drop     per load, rail plus ground drop from its rail's source (rail-side minus load-side, plus
             load ground minus source ground, at least 0) against DROP_SHARE of the rail voltage
    heating  per track, the temperature rise by IPC-2221 (outer layers) of the current through its cross-section,
             against DT_MAX. IPC-2221 is not the conservative formula for wide outer tracks: the
             Brooks-Adam fit of IPC-2152 (ipc2152_dT; no plane under the track) reads hotter wherever
             a 10 K track on 35 um is wider than 0.41 mm (above 1.25 A; 1.5-1.9x on 3 mm at 5-10 A)
             and cooler below (docs/research/physics/anchors-2611.md, check 3); inner layers use
             IPC-2152's inner fit (haslam.physics.ipc2152)
"""
from __future__ import annotations

import math
import re

import numpy as np

from haslam.circuit import cellid
from haslam.physics import converter as CV
from haslam.physics import ipc2152

from haslam.intent.facts import part_name, part_text
from haslam.circuit.part_limits import limits
from haslam.circuit.roles import AC_PIN, converter_pins
from haslam.circuit.values import resistance

from . import loads as LD
from .beliefs import Param
from .beliefs import lookup as lookup_part

# a motor driver's supply pin for its output transistors (VM, VMA, VM12, VMOT, VBB1, VS, VPWR, PVDD), not its logic supply
MOTOR_PIN = re.compile(r"^(P?VM([ABM]|\d*)|VBB\d?|VS\d?|VPWR|PVDD|V_?MOT(OR)?|MOTOR_?V(CC|DD|IN)?)(_\d+)?$")
GATE_PIN = re.compile(r"^G(ATE)?(\d|_|$)", re.I)     # a transistor pair's gate, where the part is of no known kind
LOSS_SHARE = 0.01       # copper may dissipate 1 % of the delivered power (prior requirement)
DROP_SHARE = 0.02       # rail + ground drop: 2 % of the rail voltage (as haslam.route.critical_rails)
DT_MAX = 10.0           # K, track temperature rise (the common IPC design point)
ETA = (0.75, 0.85, 0.95)   # efficiency of a switching regulator without a cell model (lo, typ, hi)
DC_KINDS = ("R", "L", "FB", "D_on", "short")     # circuit elements that conduct at DC
LUMP_HEAT_KINDS = ("R", "L", "FB")     # those whose own DC loss is heat at their pads, from the current the copper solve puts
                                        # through them (haslam.excite.heat; a diode's is V_f I in part_heat; a 'short' is a jumper)
SERIES = ("transistor", "diode", "fuse", "ferrite", "resistor", "jumper", "inductor")   # a part in a rail's path
EPS = 1e-9              # float rounding, as a share of the largest injection: a plan's flow balances to this or is wrong
LINEAR = ("regulator_linear", "charger", "load_switch", "battery_monitor", "usb_pd")
SWITCHING = ("regulator_switching", "pmic", "regulator_module")
REGULATORS = ("regulator_linear", "regulator_switching", "regulator_module", "charger", "load_switch")
# parts that consume power as well as supply a rail: a module (an MCU board of its own: Teensy, XIAO, Pico, ESP32
# modules) whose regulator feeds the carrier's 3V3 while its own MCU draws from its input; an MCU, FPGA or radio
# whose internal regulator feeds a core rail. Their own draw is a load on their input (or, fed from their own
# connector, heat with no DC flow in the carrier's copper). A regulator's own draw is its quiescent current.
CONSUMER_SUB = ("mcu", "fpga", "processor", "soc", "rf", "phy", "memory", "logic", "adc_dac", "interface", "sensor",
                "audio_amp")
# what a part with a supply and a ground pad draws (A) where haslam.route.critical_rails has no class prior
LOAD_PRIOR = {"optocoupler": 0.01, "oscillator": 0.01}
# an LED with a pad on a rail and one on ground draws from the rail (an addressable LED's VDD and GND pins; a plain
# LED returning to ground beside its series resistor's rail end is not on the rail and is not a load here)
LOAD_KINDS = ("ic", "module", "connector", "led") + tuple(LOAD_PRIOR)
# sense, monitor and data-converter ICs: what they draw from a rail (A, lo .. hi; typical the geometric mean). A
# coulomb counter sleeps under 1 uA (LTC2959), a DAC channel takes 35 uA (DAC63002), a sensor or ADC converting
# up to a few mA; the copper-sizing priors (haslam.route.critical_rails.IC_A, 2-10 mA) are deliberately high
MONITOR_SUB = ("adc_dac", "sensor", "current_sense", "battery_monitor", "reference")
MONITOR_A = (1e-6, 1e-2)
# A processor's whole supply current (A: lo, typ, hi), split over its rails by supply pads, where the part table has
# no datasheet value: class values from the datasheet library's verified active supply currents
# (tools/research/power/ic_supply_prior.py, Dec 2026; typical the geometric mean, lo/hi its 5/95 % log-normal):
# - mcu: microcontrollers, CPLDs and FPGAs of at most 144 pins (20 parts, ATmega328 5.2 mA .. ESP32 100 mA);
# - processor: application processors, SoCs and FPGAs of more than 144 pins (6 parts: ECP5 static 77-212 mA, i.MX6UL
#   500 mA max, Compute Module 4 / 5 0.4 / 0.9 A).
# The pin-count prior it replaces (haslam.physics.priors.ic_current_prior, a transient-current class for copper
# sizing: 50 mA .. 1 A) was drawn in full from EACH of a part's rails: an AllWinner A20 drew 1 A from six rails, an
# STM32 0.3 A from 3V3 and from VDDA.
COMPUTE_A = {"mcu": (0.0015, 0.0193, 0.244), "processor": (0.057, 0.264, 1.22)}
COMPUTE_SUB = ("mcu", "fpga")
COMPUTE_PINS = 144              # more pins: a processor (an unclassified IC too: ball-grid SoCs the roles do not name)


def compute_class(kind, sub, npins):
    """'mcu', 'processor' or None: which COMPUTE_A class an IC's supply current takes."""
    if kind != "ic":
        return None
    if npins > COMPUTE_PINS and sub in COMPUTE_SUB + (None,):
        return "processor"
    return "mcu" if sub in COMPUTE_SUB else None


# A connector on a fed rail with a ground pad exports the rail. Where the facts do not state its current, it draws
# 1 % of its class rating (0.01 x: 10 mA through a 1 A header pin, 30 mA through a 3 A USB receptacle): most
# such pins feed a sensor, a programmer or nothing on the bench, and a signal line through the same connector
# carries microamperes. The band is x/10 .. x10 around it (0.1 % .. 10 % of the rating): its top is the old
# typical guess (a tenth of the rating), so the DC band still checks drop and track heating at that current, and
# the load never leaves the plan (a board whose only loads are exports keeps its DC band; dropping unstated
# exports emptied sbarabe's and qubik's). The evaluation lists every such export in `questions` (kind
# "export_current") so the board's author states the real current or confirms it is signal-level.
EXPORT_SHARE = 0.01
EXPORT_BAND = (0.1, 10.0)       # lo, hi as factors of the assumed current
# A rail whose only loads are such exports takes what its feed delivers instead (plan): "stated" only where the facts
# state that current (cells.<id>.I_A or I_out_A, a charger's parts.<ref>.I_A), "all" also a ledger prior, "band" keeps
# the 1 % typical and raises the band's top to the feed's (stated or prior), "off" never
EXPORT_FROM_FEED = "band"
CHARGE_SINKS = True             # a charger with no load charges the external source one series part away (plan)
CELL_PIN = re.compile(r"^V?BAT(T|TERY)?[+P]?\d*$", re.I)                 # a charger's pin to the cell it charges
PROG_PIN = re.compile(r"^(R?PROG1?|R?ISET1?|R?ICHG|ICHGSET)$", re.I)     # and the one whose resistor to ground sets that current
CHARGE_PATH = ("transistor", "diode")   # the blocking parts such a path runs through (any SERIES part for a charger IC)
SUPPLY_PIN = re.compile(r"^(V(CC|DD|IN|BAT|BUS|S|M|PP|IO|CORE|DDA|DDIO|USB|SYS|P|\+)\w*|AVDD|DVDD|IOVDD|PVDD|PVIN|"
                        r"AVCC|DVCC|VIN\d*|PWR|POWER|\+V\w*|V\+|VREG_IN|IN)$", re.I)
VOLT_PIN = re.compile(r"^\+?\d+V\d*$|^\+?\d+(\.\d+)?V$", re.I)     # '3V3', '5V', '+1.8V': a supply pin by its voltage


def fact_interval(v, what="value"):
    """(typ, lo, hi) of an operating fact's value: haslam.intent.facts.interval, the reader of every form the
    facts' checker accepts (a number, [lo, hi], [lo, typ, hi])."""
    from haslam.intent.facts import interval
    return interval(v, what)


def _eta(v, what):
    """(typ, lo, hi) of a stated efficiency, None when absent or outside (0, 1]. A [lo, typ, hi] eta was ignored
    (only [lo, hi] was read) and the regulator fell back to its class prior."""
    if v is None:
        return None
    t = fact_interval(v, what)
    return t if 0 < t[1] <= t[2] <= 1 else None


def draws_from(pp, net, rails):
    """Whether an IC or module with pads pp [(number, net, pintype, pinfunction)] takes supply current
    from rail `net`: a pad on it typed power_in or named as a supply (VCC, VDD, 3V3...), or, on a board
    whose pads carry neither name nor type (KiCad 5, Eagle and other imports: about half the corpus), a
    pad on a net the brief classed as a rail or whose name says supply (haslam.circuit.roles' rule)."""
    from haslam.circuit.roles import _unannotated_pin_sem
    for _, nt, pt, fn in pp:
        if nt != net:
            continue
        f = (fn or "").split("/")[0].strip()
        if pt == "power_in" or (pt != "power_out" and (SUPPLY_PIN.match(f) or VOLT_PIN.match(f))):
            return True
        if not f and not pt and (net in rails or _unannotated_pin_sem(net) == "supply"):
            return True
    return False


SIGNAL_PINS = ("input", "output", "bidirectional", "tri_state", "open_collector", "open_emitter")
GND_FN = re.compile(r"^(A|D|P|S)?(GND|VSS|VEE|EP|EPAD|PAD|THERMAL|SGND|PGND|AGND|DGND|GNDA|GNDD|0V|COM)\d*([_-].*)?$")
OUT_PIN = re.compile(r"^(V?OUT\w*|VO|VREG|LDO\w*|BAT\w*|VSYS|SYS|CHG\w*)$", re.I)
K_IPC = 0.048                            # IPC-2221, outer layers: I = k dT^0.44 A^0.725 (A in mil^2)


def ipc_dT(I, w_mm, t_mm, external=True):
    """Temperature rise (K) of a track of width w and thickness t carrying I: IPC-2221 on an outer layer, IPC-2152's
    inner fit (haslam.physics.ipc2152) on an inner one."""
    if not external:
        return ipc2152.inner_dT(I, w_mm, t_mm)
    A = (w_mm / 0.0254) * (t_mm / 0.0254)
    if I <= 0 or A <= 0:
        return 0.0
    return (I / (K_IPC * A ** 0.725)) ** (1 / 0.44)


def ipc2152_dT(I, w_mm, t_mm):
    """Temperature rise (K) of an outer track of width w and thickness t carrying I by the Brooks-Adam fit
    of IPC-2152's external chart, dT = 215.3 I^2 W^-1.15 Th^-1 (mils; no plane under the track):
    haslam.route.critical_physics.ipc2152_dT, the one definition. The heating observer reports IPC-2221
    (ipc_dT); this is the second opinion beside it (docs/research/physics/anchors-2611.md, check 3)."""
    from haslam.route.critical_physics import ipc2152_dT as fit
    return fit(abs(I), w_mm, t_mm)


class Plan:
    """The DC power flow of one board: feeds per rail, loads, their current parameters."""

    def __init__(self):
        self.feeds = {}         # rail -> dict(kind, ...)
        self.loads = []         # dict(ref, rail, sup, gnd, key, prior, part_share): each draws its own current (key)
        self.params = []        # Params of the DC band (load currents, efficiencies)
        self.volt_params = []   # Params of assumed source voltages the plan had to raise (_lower_rails): asked for, never sampled
        self.notes = []
        self.series_limits = []   # conditional linear-regulator limits outside modelled DC paths
        self.dc_pads = set()
        self.self_loads = []    # dict(ref, rail, key, pads): parts that power themselves from off the board (heat only)
        self.exports_assumed = []   # dict(ref, rail, key, rating_A, assumed_A, lo_A, hi_A, only_load): unstated exports
        self.piece = {}         # pad token -> its piece of the DC circuit (a net, with the nets DC parts join to it)
        self.offboard = {}      # piece -> connector ground pads: a ground piece the board joins to the others only off it


def export_questions(pl):
    """{(subject, name): fields} for each connector export the plan assumed at EXPORT_SHARE of its rating: the
    push-back to the board's author (haslam.excite.evaluate adds them to its `questions`, haslam.intent status lists
    them first). Machine-readable: the fact to state (`field`), the value used, and why it might differ."""
    out = {}
    for ex in pl.exports_assumed:
        why = []
        if ex.get("only_load"):
            why.append("it is its rail's only load: the assumption is the rail's whole current")
        if ex["rating_A"] >= 3.0:
            why.append(f"a {ex['rating_A']:g} A connector is likely a power connector")
        f = pl.feeds.get(ex["rail"]) or {}
        if f.get("kind") == "cell":
            why.append(f"its rail is fed by {f['cell']['id']}, whose operating current follows its loads")
        if ex.get("feed_top_A"):
            why.append(f"its rail's only loads are exports: their band reaches the {ex['feed_top_A']:.3g} A its feed delivers")
        if ex.get("feed_prior_A"):
            why.append(f"its rail's only loads are exports and its feed's prior current is {ex['feed_prior_A']:.3g} A")
        ref, r, a = ex["ref"], ex["rail"], ex["assumed_A"]
        how = (f"what its rail's feed {ex['from_feed']} delivers (its only loads are exports)" if ex.get("from_feed")
               else f"{EXPORT_SHARE * 100:g} % of its {ex['rating_A']:g} A rating")
        out[ex["key"]] = dict(
            kind="export_current", ref=ref, rail=r, rating_A=ex["rating_A"], assumed_A=a,
            assumed_share=None if ex.get("from_feed") else EXPORT_SHARE, from_feed=ex.get("from_feed"),
            band_A=[ex["lo_A"], ex["hi_A"]], field=f"parts.{ref}.I_A",
            also=f"parts.{ref}.I_sustained_A", might_differ=why, priority="high" if why else "normal",
            ask=(f"{ref} exports {r} off the board and the facts do not state its current; assumed "
                 f"{a * 1e3:.3g} mA ({how}). What does it carry? "
                 f"State parts.{ref}.I_A in A (a value or [lo, hi]; I_sustained_A for the typical draw), "
                 f"or 0 if only signals or nothing draw from it."))
    for p in pl.volt_params:
        net = p.subject[len("dc:"):]
        out[p.subject, p.name] = dict(kind="source_voltage", rail=net, assumed_V=p.typ, field=f"nets.{net}.V_V", priority="high",
                                      ask=f"What is the voltage of {net}? It is {p.basis}.")
    return out


def _pads(board):
    """{ref: [(number, net, pintype, pinfunction)]}. Footprints that share a reference are one part (a module's
    edge pins and its back pins, a split symbol): their pads are merged, as the copper model's pad tokens (REF.NUM,
    haslam.em.kicad) merge them. Keeping only the last footprint lost a Teensy's supply and ground pins.

    One pin is one entry: pads that share a number and net (a SOT-223's or DPAK's tab beside its pin, an exposed pad
    drawn as several pads, a THT pin on two layers) are one terminal of the copper model (REF.NUM, its copper on
    every pad: the field solve splits the pin's current over them by their conductance), so they are listed once.
    Listed twice, every token list built from them named the pin twice: a regulator's output `[U4.2, U4.2]` summed
    its injection twice in its heat (2x the loss of a SOT-223 LDO), and a part's supply pads were over-counted in its
    rails' shares. The entry keeps the first non-empty pin type and function among the pads. A pad without a number
    is no pin (no entry)."""
    out, at = {}, {}
    for f in board.footprints:
        out.setdefault(f.ref, [])            # a part with no pad on a net is still a part (no copper of its own)
        for p in f.pads:
            if not p.net or not p.number:
                # a pad without a number is no pin of the part (a copper shape of the footprint: tinysniff's gas
                # sensors' heater and electrode pads on VCC, GND and CH4): its token REF. named all of them, so a
                # load's supply and return pads were one token on several nets and its current balanced on none
                continue
            e = (p.number, p.net, p.pintype or "", (p.pinfunction or "").split("/")[0].strip())
            k = (f.ref, p.number, p.net)
            if k in at:
                lst, i = at[k]
                n0, nt0, pt0, fn0 = lst[i]
                lst[i] = (n0, nt0, pt0 or e[2], fn0 or e[3])
                continue
            lst = out[f.ref]
            at[k] = (lst, len(lst))
            lst.append(e)
    return out


def ground_terminals(entries):
    """IDs of actual package returns from (ID, pin type, function) on ground.

    An explicitly named ground can be typed as an input. Conversely,
    grounded controls remain controls even on symbols without pin types.
    Preserve parallel returns and fall back to untyped lands only when
    the symbol identifies no return. Shared by the AC and DC models.
    """
    from haslam.circuit.roles import BOOTSEL_PIN, EN_PIN, FB_PIN, GND_PIN
    known, other = [], []
    for token, typ, raw in entries:
        fn = (raw or "").split("/", 1)[0].strip().strip("~{}").upper()
        if (EN_PIN.match(fn) or FB_PIN.match(fn) or BOOTSEL_PIN.match(fn)
                or re.search(r"(?:^|_)SENSE[+-]?$", fn)):
            continue
        if GND_PIN.match(fn) or GND_FN.match(fn) or typ == "power_in":
            known.append(token)
        elif typ not in SIGNAL_PINS:
            other.append(token)
    return known or other


def _path_pads(pads, ref, nets, role):
    """Power terminals on a known path, excluding control and voltage sense.

    Preserve parallel power pins and unlabeled imports. A logic input tied
    to ground does not become a return, nor is FB an output on a fixed
    converter. Match pin functions after stripping KiCad inversion markup.
    """
    from haslam.circuit.roles import EN_PIN, FB_PIN, SW_PIN
    if role == "ground":
        return ground_terminals((f"{ref}.{n}", pt, fn) for n, net, pt, fn in pads.get(ref, ()) if net in nets)
    known, other = [], []
    for n, net, pt, raw in pads.get(ref, ()):
        if net not in nets:
            continue
        fn = (raw or "").strip("~{}")
        if EN_PIN.match(fn) or FB_PIN.match(fn) or re.search(r"(?:^|_)SENSE[+-]?$", fn, re.I):
            continue
        token = f"{ref}.{n}"
        if role == "input":
            power = SUPPLY_PIN.match(fn) or VOLT_PIN.match(fn) or pt == "power_in"
        elif role == "switch":
            power = SW_PIN.match(fn) or OUT_PIN.match(fn) or pt == "power_out"
        else:
            power = OUT_PIN.match(fn) or pt == "power_out"
        if power:
            known.append(token)
        else:
            other.append(token)
    return known or other


def _name_pins(pl, board, pads, texts, rated, grounds, rails):
    """Give the pads of the converters their record's pin functions where the board has none (haslam.circuit.roles.converter_pins, as the brief reads
    them), in place: what feeds an isolated module is VIN, its output VOUT, the returns of both sides GND. The pads on no
    net (a status output left open) are not in `pads`, but the pin map must find them on the part."""
    open_pads = {}
    for f in board.footprints:
        open_pads.setdefault(f.ref, []).extend((p.number, "", "") for p in f.pads if p.number and not p.net)
    for ref in sorted(r for r in rated if rated[r]):
        names, whence, _ = converter_pins(texts[ref], [(n, net, fn) for n, net, _, fn in pads[ref]] + open_pads.get(ref, []), lambda net: net in grounds, lambda net: net in rails)
        if not names:
            continue
        if rated[ref].get("isolated"):
            at = {names.get(str(n).upper()) for n, net, _, _ in pads[ref] if net in grounds}
            back = "COM" if "COM" in names.values() else "VOUT+" if "VOUT+" in at and "VOUT-" not in at else "VOUT-"
            names = {n: {"VIN+": "VIN", "VIN-": "GND", "VOUT+": "VOUT", "VOUT-": "VOUT", back: "GND"}.get(f, f) for n, f in names.items()}
        pads[ref] = [(n, net, pt, names.get(str(n).upper()) or fn) for n, net, pt, fn in pads[ref]]
        if whence == "circuit":
            pl.notes.append(f"{ref}: its record's pin map names other pads than the board's; its output is read from the circuit: "
                            f"{', '.join(f'{ref}.{n}' for n, _, _, fn in pads[ref] if fn == 'VOUT')}")


AC_PASS = ("fuse", "ferrite", "inductor", "common_mode_choke", "jumper", "thermistor")      # what a mains line runs through to a module


def _mains(pl, pads, parts, uuid_of, rated, grounds, facts):
    """({parts fed from the mains}, {nets that carry AC}): a module whose record gives a mains input (vin_ac_min_V) is a DC source of the board; its input
    is no DC. Its input pads (_name_pins) leave `pads`; their nets, on through the fuses and chokes before them, are no DC rails, unless the facts state one."""
    kind = lambda ref: (parts.get(uuid_of.get(ref)) or {}).get("kind")
    mains, ac = set(), set()
    for ref in sorted(r for r, x in rated.items() if x.get("ac_input")):
        mains.add(ref)
        mine = [q for q in pads[ref]]
        hot = [q for q in mine if AC_PIN.match(q[3]) or AC_PIN.match(str(q[0]))]
        pads[ref] = [q for q in mine if q not in hot]
        ac |= {q[1] for q in hot} - set(grounds) - {q[1] for q in pads[ref]}
        if hot:
            pl.notes.append(f"{ref}: its record ({parts[uuid_of[ref]].get('mpn') or parts[uuid_of[ref]].get('value')}) takes AC from the mains at {', '.join(sorted({f'{ref}.{q[0]}' for q in hot}))}: "
                            f"no DC there")
    spread = True
    while spread:
        spread = False
        for ref, pp in pads.items():
            nets = {q[1] for q in pp}
            if nets & ac and not nets <= ac and kind(ref) in AC_PASS and not nets & set(grounds):
                ac |= nets
                spread = True
    return mains, {n for n in ac if n not in facts}


def merge_buckboost(cells):
    """A 4-switch buck-boost (LTC3130, TPS63xxx) as one cell, in place. haslam.circuit finds a buck cell (the input
    switches, SW1) and a boost cell (the output switches, SW2) on one controller and one inductor between the two
    switch nodes. At DC it is one converter: the inductor current leaves the controller at SW1 and comes back at
    SW2 (the inductor joins the two, not SW1 to the output), and the output switches deliver the output current at
    the controller's output pins. Taken as two cells, the buck's current entered SW1 and had no way out."""
    for a in list(cells.values()):
        bst = next((c for c in cells.values() if a["cls"] == "buck" and c["cls"] == "boost" and c["ctrl"] == a["ctrl"]
                    and c.get("ind") and c.get("ind") == a.get("ind") and c["sw"] != a["sw"]
                    and (c["vin"], c["vout"]) == (a["vin"], a["vout"])), None)
        if bst is not None and a["id"] in cells and bst["id"] in cells:
            a.update(cls="buckboost", sw2=bst["sw"], src2=bst["src"], rect=None)
            a["parts"] |= bst["parts"]
            del cells[bst["id"]]
    return cells


def terminal_bias(table, pads, rail, linear_input=False):
    """Match I_pin_<name>_A once per distinct supply, even with repeated pads.

    Tied supplies add. If no named supply is recognizable, retain the
    ordinary load inference instead of suppressing an unknown load.
    """
    if linear_input and "I_ground_A" in table:
        return table["I_ground_A"], False
    by_pin = {k[6:-2]:v for k,v in table.items() if k.startswith("I_pin_") and k.endswith("_A")}
    if not by_pin:
        return None, False
    known = {(net,(fn or "").upper()) for _,net,_,fn in pads if (fn or "").upper() in by_pin}
    selected = [by_pin[fn] for net,fn in sorted(known,key=str) if net == rail]
    if not selected:
        return None, bool(known)
    return (*[sum(x[i] for x in selected) for i in range(3)],
            " + ".join(x[3] for x in selected)), True


def series_loads(pads, parts, rails, grounds, occupied):
    """Unbranched positive-rail strings of resistors and one LED, optionally NMOS switched.

    Follow numbered pad connections, including the intermediate copper. Never
    infer polarity from footprint order or treat a gate as a power terminal.
    """
    from collections import defaultdict
    from haslam.circuit.values import resistance
    nodes = defaultdict(list)
    for ref, pins in pads.items():
        for pin in pins:
            if pin[1]:
                nodes[pin[1]].append((ref, pin))
    for rail in sorted(rails):
        for first, entering in nodes[rail]:
            ref, seen, led, switch = first, set(), None, None
            links, resistors = [], {}
            start = first + "." + entering[0]
            while ref not in seen and ref not in occupied:
                seen.add(ref)
                part, pins = parts.get(ref, {}), pads[ref]
                kind = part.get("kind")
                def role(pin):
                    return re.sub(r"_\d+$", "", (pin[3] or "").upper())
                if kind == "resistor" and len(pins) == 2:
                    ohms = resistance(part.get("value") or "")
                    if not ohms or ohms <= 0:
                        break
                    resistors[ref] = ohms
                    other = pins[1] if pins[0] == entering else pins[0]
                elif kind == "led" and not led and len(pins) == 2 and role(entering) in ("A", "ANODE"):
                    led = ref
                    other = next((p for p in pins if role(p) in ("K", "CATHODE")), None)
                elif part.get("subtype") == "nmos" and not switch and len(pins) == 3 and role(entering) == "D":
                    switch = ref
                    other = next((p for p in pins if role(p) == "S" and p[1] in grounds), None)
                else:
                    break
                if not other or not other[1] or other[1] == entering[1]:
                    break
                end = ref + "." + other[0]
                net = other[1]
                if net in grounds:
                    if led and resistors:
                        yield dict(ref=led, rail=rail, sup=[start], gnd=[end], links=links,
                                   series_R=resistors, series_switch=switch)
                    break
                if net in rails or len(nodes[net]) != 2:
                    break
                nxt = [(r, p) for r, p in nodes[net] if r != ref]
                if len(nxt) != 1:
                    break
                ref, entering = nxt[0]
                links.append((end, ref + "." + entering[0]))


def _floating_load(st, c, pads, kinds, conducting, intent, params):
    """Identify a two-terminal export. No virtual sink to board ground."""
    sid=c["id"]
    pos,neg=c["vout"],st.get("output_return")
    facts=cellid.entry(intent, sid)
    if not pos or not neg or len({pos,neg,c["vin"],c["sw"]})!=4:
        raise ValueError(f"{sid}: invalid floating output pair")
    if any(k not in facts for k in ("I_out_A","V_out_V")):
        raise ValueError(f"{sid}: floating load requires cells.{sid}.I_out_A and differential V_out_V")
    voltage=fact_interval(facts["V_out_V"])
    current=fact_interval(facts["I_out_A"])
    actual=params["I"]
    if (actual.typ,actual.lo,actual.hi)!=current:
        raise ValueError(f"{sid}: commutated current must agree with floating buck I_out_A")
    if (voltage[1]<=0 or current[1]<0 or params["D"].source=="prior"
            or voltage[2]>=params["V"].lo or params["V"].lo<=0):
        raise ValueError(f"{sid}: require positive input above differential output over the operating range")
    if not 0<c["eta"]<=1:
        raise ValueError(f"{sid}: invalid floating buck efficiency")
    def on(ref,net):
        return [f"{ref}.{n}" for n,nt,_,_ in pads.get(ref,[]) if nt==net]
    candidates=[]
    selected=[]
    for ref in pads:
        if not (on(ref,pos) and on(ref,neg)):
            continue
        if ref in conducting:
            raise ValueError(f"{sid}: {ref} conducts across floating output, check connector or jumper state")
        if kinds.get(ref) not in ("connector","led","unknown"):
            continue
        candidates.append(ref)
        by=(((intent or {}).get("parts") or {}).get(ref) or {}).get("I_A_by_rail") or {}
        if pos in by:
            if fact_interval(by[pos])!=current:
                raise ValueError(f"{sid}: {ref} current disagrees with I_out_A")
            selected.append(ref)
    choices=selected or candidates
    if len(choices)!=1 or (not selected and kinds[choices[0]] not in ("connector","led")):
        raise ValueError(f"{sid}: choose one floating load among {sorted(candidates)} with parts.<ref>.I_A_by_rail.{pos}")
    ref=choices[0]
    if not c["shunts"] or not {c["ind"],c["rect"],*c["shunts"]} <= conducting:
        raise ValueError(f"{sid}: missing conducting shunt, inductor or rectifier")
    c["positive"]=[pad for r in c["shunts"] for pad in on(r,pos)]
    c["negative"]=on(c["ind"],neg)
    if not c["positive"] or not c["negative"]:
        raise ValueError(f"{sid}: incomplete floating load terminals")
    return dict(ref=ref,rail=pos,sup=on(ref,pos),gnd=on(ref,neg),differential_V=voltage[0],
                key=(c["src"],"I_A"),floating_src=c["src"],prior=False,part_share=1.)


def plan(board, brief, bd, P, srcs, intent=None):
    """The DC plan from the brief (rails, sources, cells), the circuit model's ground set and the AC
    ledger P ({source name: {param: Param}}) for the cells' operating points."""
    from haslam.route.critical_modules import Ctx
    from haslam.route.critical_rails import load_current, source_rating, source_rating_basis
    ctx = Ctx(None, None, brief, board)
    pl = Plan()
    nets = brief.get("nets") or {}
    parts = brief.get("parts") or {}
    ref_of = {u: p["ref"] for u, p in parts.items()}
    uuid_of = {p["ref"]: u for u, p in parts.items()}
    pads = _pads(board)
    pl.bridge_legs = {}
    for st in brief.get("structures",[]):
        if st.get("bridge_leg"):
            ref = ref_of.get(st.get("controller"))
            if ref:
                pl.bridge_legs["cell:"+st["id"]] = (ref,st["rail"])
    # a part marked do-not-populate (the footprint's dnp attribute, as haslam.circuit reads it) is not on the
    # assembled board: it neither loads, feeds nor returns current (solar-small's J301 'DNP' header was a
    # 0.3 A connector export, heated as a load to 213 C)
    dnp = {p["ref"] for p in parts.values() if p.get("dnp")} | {f.ref for f in board.footprints if "dnp" in (f.attrs or [])}
    for ref in sorted(dnp & set(pads)):
        del pads[ref]
        pl.notes.append(f"{ref}: do not populate; not in the DC band")
    grounds = bd.grounds
    rails = {n for n, d in nets.items() if (d or {}).get("role") == "rail"}
    # Both bridge buses carry DC even when an unnamed pin's net was
    # initially classified as a signal by the per-net recognizer.
    rails.update(s["rail"] for s in brief.get("structures",())
                 if s.get("topology")=="buck_boost_4switch" and s.get("rail") in nets)
    # the intent's operating facts may name rails the brief did not classify, with their voltage and
    # their regulator: nets.<rail> = {"source": ref, "from": input net, "kind": "linear"|"switching",
    # "eta": [lo, hi], "V_V": volts}
    facts = {n: d for n, d in ((intent or {}).get("nets") or {}).items() if isinstance(d, dict)}
    pad_nets = {p.net for fp in board.footprints for p in fp.pads if p.net}
    rails |= {n for n, d in facts.items() if d.get("source") and n in pad_nets and n not in grounds}
    req = (intent or {}).get("requirements") or {}
    pl.loss_share = float(req.get("copper_loss_share", LOSS_SHARE))
    pl.drop_share = float(req.get("drop_share", DROP_SHARE))
    pl.dT_max = float(req.get("dT_max_K", DT_MAX))

    def tok(ref, nums):
        return [f"{ref}.{n}" for n in nums]

    def gnd_pads(ref):
        return _path_pads(pads, ref, grounds, "ground")

    def on(ref, net, sel=None):
        return tok(ref, [n for n, nt, pt, fn in pads.get(ref, []) if nt == net and (sel is None or sel(pt, fn))])

    def supply(ref, net):
        return _path_pads(pads, ref, {net}, "input")

    def volts(net):
        """The rail's voltage with its sign (the operating facts', else the brief's), None unknown."""
        fv = (facts.get(net) or {}).get("V_V")
        if isinstance(fv, (int, float)) and fv != 0:
            return float(fv)
        v = (nets.get(net) or {}).get("volts")
        return float(v) if v else None

    def sgn(net):
        return -1.0 if (volts(net) or 0.0) < 0 else 1.0

    def connector_candidates(net):
        return [(-sum(1 for _, nt, _, _ in pp if nt == net), ref) for ref, pp in pads.items()
                if (parts.get(uuid_of.get(ref)) or {}).get("kind") == "connector"
                and any(nt == net for _, nt, _, _ in pp) and gnd_pads(ref)]

    def input_connector(r):
        """Where a rail without a source part is fed: the facts state its voltage (V_V or range_V, an input the
        design expects) and a populated connector with a ground pad has a pad on it (the one with the most
        pads on the rail, then by reference), or on the far side of a series part on it (a reverse-polarity
        transistor or diode, a fuse: solar-small's panel J101 -> PV_RAW -> Q101 -> PV_IN). Returns (connector,
        None) or (connector, (series part, its far net)), else None."""
        fd = facts.get(r) or {}
        if not (isinstance(fd.get("V_V"), (int, float)) or isinstance(fd.get("range_V"), list)):
            return None

        def conn_on(net):
            c = connector_candidates(net)
            return min(c)[1] if c else None
        if conn_on(r):
            return conn_on(r), None
        for ref, pp in sorted(pads.items()):
            if (parts.get(uuid_of.get(ref)) or {}).get("subtype")=="normally_open":
                continue
            if (parts.get(uuid_of.get(ref)) or {}).get("kind") not in SERIES or not any(nt == r for _, nt, _, _ in pp):
                continue
            for n2 in sorted({nt for _, nt, _, _ in pp} - {r} - set(grounds) - rails):
                if conn_on(n2):
                    return conn_on(n2), (ref, n2)
        return None

    def channel(ref):
        """The two nets a transistor's channel joins (drain and source, collector and emitter), or None."""
        by = {}
        for _, nt, _, fn in pads.get(ref, []):
            by.setdefault((fn or " ")[0].upper(), set()).add(nt)
        for a, b in (("D", "S"), ("C", "E")):
            if len(by.get(a, ())) == 1 and len(by.get(b, ())) == 1 and by[a] != by[b]:
                return next(iter(by[a])), next(iter(by[b]))
        return None

    def far_rail(ref, r):
        """The rail on the other side of series part ref from rail r, or None: a transistor's is its channel's other end
        (its gate may sit on a rail too)."""
        if (parts.get(uuid_of.get(ref)) or {}).get("kind") == "transistor":
            ch = channel(ref)
            return next((n for n in ch if n != r and n in rails), None) if ch and r in ch else None
        return next((net for _, net, _, _ in pads[ref] if net != r and net in rails), None)

    def pass_transistor(r):
        """(transistor, upstream rail) of a rail without a source part that one other rail reaches through transistors'
        channels (a converter's input behind its reverse-blocking FET), else None. A cell's own switches are none."""
        up = {}
        for ref in sorted(pads):
            if ref in cell_parts or (parts.get(uuid_of.get(ref)) or {}).get("kind") != "transistor":
                continue
            r2 = far_rail(ref, r)
            if r2 and r2 not in grounds and sgn(r2) == sgn(r):
                up.setdefault(r2, ref)
        return next(((ref, r2) for r2, ref in up.items()), None) if len(up) == 1 else None

    # what the converters are rated for: the most current each gives and takes, and the pads of a mains input
    texts = {ref: name for ref in pads for p in [parts.get(uuid_of.get(ref)) or {}]
             if p.get("kind") in ("ic", "module", "unknown", None) and (name := part_name(p, intent))}
    rated = {ref: limits(name) for ref, name in texts.items()}
    _name_pins(pl, board, pads, texts, rated, grounds, rails)
    mains, ac = _mains(pl, pads, parts, uuid_of, rated, grounds, facts)
    rails -= ac

    # parts the copper model conducts through at DC (haslam.excite.circuit elements of DC_KINDS)
    conducting = {e.name.split(":")[0] for e in (getattr(getattr(bd, "circuit", None), "elems", None) or [])
                  if e.kind in DC_KINDS}
    extra_v = {}                    # a connector's net behind a series part: {net: the rail whose voltage it has}

    # a FET that circuit recognises as a reverse-polarity or ideal diode: {the rail behind it: (FET, the net it takes its current from)}
    blocking = {p["rail_out"]: (ref_of.get(p["switches"][0]), p["rail_in"]) for p in brief.get("structures") or [] if p.get("kind") == "power_path"
                and p.get("class") in ("reverse_polarity", "ideal_diode") and len(p.get("switches") or []) == 1 and not p.get("group")
                and p.get("rail_in") not in grounds and p.get("rail_out") not in grounds}

    def behind_input(r, path, conn=None):
        """The feeds of a rail r that an input connector (or, without conn, another rail) supplies through a diode or a blocking FET: path is the
        series parts from the rail outwards. Its current then runs through the part, whose drop lowers the rail and heats it (haslam.excite.heat); the
        other parts of the path must conduct in the copper model. False where the board does not have the path; nothing is changed then."""
        cur, hops = r, []
        for q in path:
            ends = channel(q) if q in {f for f, _ in blocking.values()} else {nt for _, nt, _, _ in pads.get(q, [])}
            far = [n for n in ends or () if n != cur]
            if len(far) != 1 or cur not in ends or far[0] in grounds:
                return False
            hops.append((q, cur, far[0]))
            cur = far[0]
        drops = [h for h in hops if (parts.get(uuid_of.get(h[0])) or {}).get("kind") in ("diode", "transistor")]
        if not drops or any(h[2] in _switched(pads, {p["ref"]: p for p in parts.values()}, grounds, brief) for h in drops) or \
                any(h[0] not in conducting for h in hops if h not in drops) or not (on(conn, cur) if conn else cur in rails):
            return False
        for q, near, far in hops:
            pl.feeds[near] = dict(kind="linear", ref=q, rin=far, out=on(q, near), inp=on(q, far), gnd=[])
            if q not in {h[0] for h in drops}:
                pl.feeds[near]["conducts"] = True               # the copper model carries the current through it
            if conn or far != cur:
                extra_v[far] = r
        if conn:
            pl.feeds[cur] = dict(kind="external", ref=conn, out=on(conn, cur), gnd=gnd_pads(conn))
        pl.notes.append(f"{r}: fed at {conn or cur} through {', '.join(h[0] for h in drops)}, whose drop lowers it")
        return True

    # commutation cells: their parts, rails and operating points
    cells = {}
    floating = {}
    src_of_cell = {s.meta.get("cell"): s.name for s in srcs if s.kind == "cell"}
    for st in brief.get("structures") or []:
        if st.get("kind") != "commutation_cell" or st.get("class") not in ("boost", "buck", "inverting"):
            continue
        sname = src_of_cell.get(st["id"])
        if sname is None or sname not in P:
            if st.get("topology")=="floating_buck":
                raise ValueError(f"{st['id']}: missing floating buck excitation")
            continue
        sw = st.get("switches") or {}
        src_ = next((x for x in srcs if x.name == sname), None)
        eta = (src_.meta.get("eta") if src_ is not None else None) or CV.ETA[1]      # typical (haslam.excite.params)
        vin_, vout_ = st.get("vin"), st.get("vout")
        if st.get("topology") == "buck_boost_4switch" and not (vin_ and vout_):
            # an integrated 4-switch buck-boost: haslam.circuit emits its two legs with their own rail only. The
            # converter's input is the buck leg's rail and its output the boost leg's; without them the legs never
            # merged into the one buckboost cell and the rail fell back to a generic switching feed (no current
            # in the inductor's copper, the class eta 0.85 for the cell's)
            sib = next((x for x in brief.get("structures") or [] if x.get("topology") == "buck_boost_4switch"
                        and x.get("id") != st["id"] and x.get("controller") == st.get("controller")
                        and x.get("inductor") == st.get("inductor")), None)
            if sib is not None:
                vin_, vout_ = (st.get("rail"), sib.get("rail")) if st["class"] == "buck" else (sib.get("rail"), st.get("rail"))
        c = dict(id=st["id"], cls=st["class"], src=sname, vin=vin_, vout=vout_, sw=st.get("sw"),
                 ind=ref_of.get(st.get("inductor")),
                 top=cell_topology(st, nets), eta=float(eta),
                 ron=(src_.meta.get("switch_R_on") if src_ is not None else None) or {},
                 qg=(src_.meta.get("switch_Q_g") if src_ is not None else None) or {},
                 ctrl=ref_of.get(st.get("controller")), rect=ref_of.get(sw.get("rectifier")),
                 high=ref_of.get(sw.get("high")), low=ref_of.get(sw.get("low")),
                 parts={ref_of.get(u) for u, _ in st.get("loop") or []} | {ref_of.get(st.get("controller")),
                                                                         ref_of.get(st.get("inductor"))})
        c["parts"] |= {ref_of.get(u) for u in st.get("caps") or []}
        ret = getattr(bd, "switch_returns", {}).get((c["ctrl"], c["sw"]))
        if ret and c["cls"] == "boost":
            c["switch_return"] = [f"{c['ctrl']}.{n}" for n in ret[2]]
        if sw.get("in_high") and sw.get("out_high"):
            # a 4-switch buck-boost with external FETs: its DC flow enters and leaves at its high-side FETs' drains
            c["ext"] = {k: ref_of.get(sw.get(k)) for k in ("in_high", "in_low", "out_high", "out_low", "shunt")}
        c["parts"].discard(None)
        if not c["ctrl"] and not (c["high"] and (c["low"] or c["rect"])) and not c.get("ext") and c["cls"] != "boost":
            # a lone transistor on an inductor (half of a class-D output): no part its freewheel current returns by
            pl.notes.append(f"{c['id']}: neither a controller nor both switches of its leg found; not planned as a converter")
            continue
        high, low = _fet_leg(c)
        if high or low:
            limit = "; near dropout its input current is held to the output's" if high and _top(c) == "buck" else ""
            pl.notes.append(f"{c['id']}: average external switch currents from input/output balance, "
                            f"including conversion losses; the controller's own draw heats it but is not in this current{limit}")
        if c["top"]=="floating_buck":
            # Keep both terminals out of grounded rail inference and add
            # the paired load after ordinary board feeds have been built.
            pair={vout_,st.get("output_return")}
            if pair.intersection(grounds) or any(pair & {x["rail"],x["negative_net"]} for x in floating.values()):
                raise ValueError(f"{st['id']}: shared or grounded floating terminal")
            c["shunts"]=[ref_of.get(u) for u in st.get("series_shunt",[])]
            ld=_floating_load(st,c,pads,{v["ref"]:v.get("kind") for v in parts.values()},conducting,intent,P[sname])
            ld["negative_net"]=st["output_return"]
            floating[st["id"]]=ld
            rails.difference_update(pair)
            rails.add(vin_)
        cells[st["id"]] = c
    merge_buckboost(cells)
    cell_parts = set().union(*[c["parts"] for c in cells.values()]) if cells else set()
    def fed_on_board(n):
        """Whether rail n's current comes from a converter on the board: a cell's output, a rail whose source part
        (the facts', else the brief's) is an IC or module, or one the facts give as fed from another rail."""
        if any(c["vout"] == n for c in cells.values()) or (facts.get(n) or {}).get("from"):
            return True
        sr = over.get(n) or ref_of.get(((nets.get(n) or {}).get("source") or {}).get("part"))
        return (parts.get(uuid_of.get(sr)) or {}).get("kind") in ("ic", "module")

    def link_of(ref, r):
        """The other rail of connector ref when it is a series link into rail r (no ground pad, its pads on r and
        on exactly one other rail, which an on-board converter feeds), else None."""
        ns = {nt for _, nt, _, _ in pads.get(ref, [])}
        if gnd_pads(ref) or r not in ns or len(ns) != 2:
            return None
        (r2,) = ns - {r}
        return r2 if r2 in rails and r2 not in grounds and fed_on_board(r2) else None
    # feeds: what delivers each rail's current
    over = {n: (d or {}).get("source") for n, d in ((intent or {}).get("nets") or {}).items() if (d or {}).get("source")}
    for r in sorted(rails):
        d = nets.get(r) or {}
        cell = next((c for c in cells.values() if c["vout"] == r), None)
        src_ref = over.get(r) or ref_of.get((d.get("source") or {}).get("part"))
        if r in blocking and r not in over and cell is None and blocking[r][1] not in rails and \
                ((d.get("source") or {}).get("kind") in (None, "unknown") or "undecided" in (d.get("source") or {}).get("note", "")):
            q, far = blocking[r]
            c_ = connector_candidates(far)
            if c_ and behind_input(r, [q], min(c_)[1]):
                continue
        # The recirculating diode also feeds the high bus, but is not an
        # external supply. Resolve this before assigning connector loads.
        sinks=[cells[key] for key in floating if cells[key]["vin"]==r]
        if sinks and cell is None and (not src_ref or any(src_ref in c["parts"] for c in sinks)):
            matches=connector_candidates(r)
            if over.get(r) or len(matches)!=1:
                raise ValueError(f"{r}: need a unique floating buck input source")
            ref=matches[0][1]
            pl.feeds[r]=dict(kind="external",ref=ref,out=on(ref,r),gnd=gnd_pads(ref))
            continue
        if cell is not None:
            pl.feeds[r] = dict(kind="cell", cell=cell, ref=cell["ctrl"])
            # the cell's stated or prior current is its operating range: the most it carries (an upper bound on
            # what its loads can draw through it), not a current its loads must take
            # (a 4-switch cell's range is its switching leg's: the buck leg's ledger current is 0 in the boost region)
            pi = max((p for s2 in (cell["src"], cell.get("src2")) for p in (P.get(s2) or {}).values()
                      if getattr(p, "name", "") == "I_A"), key=lambda p: p.hi, default=None)
            # a rail several cells feed (phases, ORed converters): its cap is the cells' ranges together (the
            # first cell's alone delivered 2 A of a stated 3 A from two 2 A phases); the flow itself is still
            # taken through the first cell
            others = [c2 for c2 in cells.values() if c2["vout"] == r and c2 is not cell]
            tops = [p for c2 in others for p in (P.get(c2["src"]) or {}).values()
                    if getattr(p, "name", "") == "I_A" and p.hi > 0]
            if pi is not None and pi.hi > 0:
                pl.feeds[r]["I_hi"] = float(pi.hi + sum(p.hi for p in tops))
                pl.feeds[r]["rating_assumed"] = any(p.source != "intent" for p in [pi] + tops)
                pl.feeds[r]["rating_basis"] = f"the top of its cell's current range, which the facts do not state: {pi.basis}"
                pl.feeds[r]["I_stated"] = pi.source == "intent" or bool(others)       # the facts' own, or several converters' together
            # a stage at an assumed load is limited by its weakest part's rating, not by the assumption's top
            ds = [(s2.meta or {}).get("default_load") for s2 in srcs if s2.name in {c2["src"] for c2 in [cell, *others]}]
            if all(d and d["source"] != "intent" for d in ds):
                pl.feeds[r]["I_assumed_max"] = sum(d["R_hi"] for d in ds)
                pl.feeds[r]["rating_basis"] = "; ".join(dict.fromkeys(str(d["R_basis"]) for d in ds))
            if others:
                pl.notes.append(f"{r}: fed by {len(others) + 1} cells; its DC flow is taken through {cell['id']} alone")
            # the facts' efficiency: the rail's (nets.<rail>.eta), else the cell's own (cells.<id>.eta, which the
            # facts compiler writes). The cell's own was read only as its typical (the ledger's D), so a buck's input
            # current held it at every corner and its heat ignored it (class R_on and C_sw priors instead)
            fe = _eta((facts.get(r) or {}).get("eta"), f"facts.nets.{r}.eta") or \
                _eta(cellid.entry(intent, cell["id"]).get("eta"), f"facts.cells.{cell['id']}.eta")
            if fe:
                # the input takes P_out / eta (without it the cell's duty, lossless)
                pl.feeds[r]["eta"] = Param(f"dc:{cell['ctrl']}", "eta", *fe, "", "intent", "the intent file")
                pl.params.append(pl.feeds[r]["eta"])
            continue
        # The brief's undirected winding heuristic can call the far end of
        # any switch node the converter output. On a boost the inductor
        # takes current FROM vin. Injecting an external source at its pad
        # would cancel that current while treating the real input as a load.
        if src_ref and any(c["vin"] == r and c["ind"] == src_ref and _top(c) in ("boost", "boost_led")
                           for c in cells.values()):
            if r in over:
                raise ValueError(f"facts.nets.{r}.source: {src_ref} is the boost winding, not its source")
            candidates = connector_candidates(r)
            if len(candidates) != 1:
                pl.notes.append(f"{r}: {src_ref} consumes the boost input; no unique grounded input connector; "
                                f"input path unresolved (state nets.{r}.source)")
                continue
            src_ref = candidates[0][1]
            pl.notes.append(f"{r}: boost input assumed at {src_ref}, the only grounded connector on this rail "
                            f"(state nets.{r}.source)")
        if src_ref is None or src_ref not in pads:
            fed = input_connector(r)
            thru = pass_transistor(r) if fed is None else None
            if thru is not None:
                q, r2 = thru
                pl.feeds[r] = dict(kind="linear", ref=q, rin=r2, out=on(q, r), inp=on(q, r2), gnd=[])
                pl.notes.append(f"{r}: no source part; fed from {r2} through {q}'s channel")
                continue
            if fed is None:
                why = (d.get("source") or {}).get("note")
                pl.notes.append(f"{r}: no source part{f' ({why})' if why else ''}; its loads are not in the DC band")
                continue
            # a rail the facts give a voltage (V_V or range_V) and no source part: the power arrives on the
            # board through a connector on it, or behind a series part (solar-small's panel on J101, through
            # Q101 to PV_IN, whose copper carried no DC while its converter's input current entered at the
            # controller)
            conn, via = fed
            if via and behind_input(r, [via[0]], conn):
                continue
            if via is None or via[0] in conducting:
                # on the rail, or behind a part the copper model conducts through (a fuse, a ferrite)
                pl.feeds[r] = dict(kind="external", ref=conn, out=on(conn, via[1] if via else r), gnd=gnd_pads(conn))
            else:
                ser, n2 = via
                pl.feeds[n2] = dict(kind="external", ref=conn, out=on(conn, n2), gnd=gnd_pads(conn))
                pl.feeds[r] = dict(kind="linear", ref=ser, rin=n2, out=on(ser, r), inp=on(ser, n2), gnd=[])
                extra_v[n2] = r
            pl.notes.append(f"{r}: no source part; the facts give its voltage, so it is fed at connector {conn}"
                            + (f" through {via[0]} ({via[1]})" if via else ""))
            continue
        kind, sub = (parts.get(uuid_of.get(src_ref)) or {}).get("kind"), (parts.get(uuid_of.get(src_ref)) or {}).get("subtype")
        fr, fk = (facts.get(r) or {}).get("from"), (facts.get(r) or {}).get("kind")
        ins = [(n, net) for n, net, pt, fn in pads[src_ref] if net in rails and net != r and
               (pt == "power_in" or SUPPLY_PIN.match(fn))] if kind in ("ic", "module") else []
        if kind in ("ic", "module") and fr and fr != r and any(net == fr for _, net, _, _ in pads[src_ref]):
            ins = [(n, net) for n, net, _, _ in pads[src_ref] if net == fr]      # the facts' input net
        elif kind == "ic" and not ins and ref_of.get((d.get("source") or {}).get("part")) == src_ref:
            # a regulator whose pins carry no names: the brief's input net (haslam.circuit.directions)
            up = (d.get("source") or {}).get("upstream")
            ins = [(n, net) for n, net, _, _ in pads[src_ref] if net == up and up in rails]
        if kind in ("ic", "module") and ins:
            # an IC that supplies this rail from another one converts: switching by its record (an isolated module, a switching
            # charger) or its class, else linear
            rin, lim = ins[0][1], rated.get(src_ref) or {}
            switches = not lim.get("linear") and (sub in SWITCHING or bool(lim.get("isolated") or lim.get("switching") or lim.get("topologies")))
            outs = _path_pads(pads, src_ref, {r}, "output")
            fk = (facts.get(r) or {}).get("kind")
            f = dict(kind=fk if fk in ("linear", "switching") else ("switching" if switches else "linear"),
                     ref=src_ref, rin=rin, out=outs,
                     inp=supply(src_ref, rin), gnd=gnd_pads(src_ref))
            if f["kind"] == "switching":
                fe = _eta((facts.get(r) or {}).get("eta"), f"facts.nets.{r}.eta")
                if fe:
                    f["eta"] = Param(f"dc:{src_ref}", "eta", *fe, "", "intent", "the intent file")
                else:
                    f["eta"] = Param(f"dc:{src_ref}", "eta", ETA[1], ETA[0], ETA[2], "", "prior",
                                     "efficiency of a switching regulator without a cell model (class range)")
                pl.params.append(f["eta"])
            pl.feeds[r] = f
        elif kind not in ("ic", "module") and fr and fr != r and fk in (None, "linear") and on(src_ref, fr) and on(src_ref, r):
            # the facts give the rail as fed from another one through this part (a load switch, a series pass
            # transistor): its current comes from that rail through the part's channel. Taken as external, a
            # switched rail's loads never reached the rail and regulator upstream (solar-small's +3V3_SW via Q301)
            pl.feeds[r] = dict(kind="linear", ref=src_ref, rin=fr, out=on(src_ref, r), inp=on(src_ref, fr), gnd=[])
        elif kind == "connector" and fk != "external" and link_of(src_ref, r):
            # a connector with no ground pad whose pins land on this rail and one other on-board rail fed by a
            # converter (duanestorey's J10, a 2-pin jumper header from 12V_OUT to 12V) links the two: its current
            # comes from the other rail through it. Read as an external source, the rail's 0.35 A appeared from
            # nowhere and the converter upstream (U7) carried only its own rail's load. The facts say otherwise with
            # nets.<rail>.kind "external" (a cable really brings the rail in on that header)
            other = link_of(src_ref, r)
            pl.feeds[r] = dict(kind="linear", ref=src_ref, rin=other, out=on(src_ref, r), inp=on(src_ref, other), gnd=[])
            pl.notes.append(f"{r}: source {src_ref} is a connector with no ground pad between {r} and {other}, which "
                            f"an on-board converter feeds: a series link from {other}, not the board's input")
        elif kind in ("diode", "inductor", "ferrite", "resistor", "jumper") or \
                (kind in ("fuse", "net_tie", "transistor") and fk != "external"):
            # a series part: its current comes from the rail on its other side (a fuse or a transistor's channel as
            # much as a bead; taken as the board's input, the copper ahead of a fuse carried nothing)
            other = far_rail(src_ref, r)
            if other is None:
                bs = d.get("source") or {}
                far = {nt for _, nt, _, _ in pads[src_ref]} - {r}
                c_ = connector_candidates(next(iter(far))) if len(far) == 1 else []
                if (bs.get("path_ref") or [None])[0] == src_ref and behind_input(r, bs["path_ref"]) or \
                        kind in ("diode", "transistor") and c_ and behind_input(r, [src_ref], min(c_)[1]):
                    continue
            if other is None:
                pl.notes.append(f"{r}: series source {src_ref} has no rail on its other side; taken as external")
                pl.feeds[r] = dict(kind="external", ref=src_ref, out=on(src_ref, r), gnd=gnd_pads(src_ref))
            else:
                pl.feeds[r] = dict(kind="linear", ref=src_ref, rin=other, out=on(src_ref, r), inp=on(src_ref, other), gnd=[])
        else:
            if kind in ("ic", "module"):
                pl.notes.append(f"{r}: source {src_ref} has no supply pin on another rail; taken as the board's input")
            out = on(src_ref, r)
            # an input connector through series parts (a fuse, a bead, a reverse-polarity diode: the brief's path,
            # the rail's neighbour first) has no pad on the rail: its current enters the rail at the series part's
            # pad there. Without it the feed delivered nothing and its loads' current had no way in.
            bs = d.get("source") or {}
            path = (bs.get("path_ref") or []) if ref_of.get(bs.get("part")) == src_ref else []
            if not out and path and behind_input(r, path, src_ref):
                continue
            if not out and path and on(path[0], r):
                out = on(path[0], r)
                pl.notes.append(f"{r}: source {src_ref} reaches it through {', '.join(path)}; its current enters at "
                                f"{path[0]}'s pad on {r}")
            pl.feeds[r] = dict(kind="external", ref=src_ref, out=out, gnd=gnd_pads(src_ref))
    # A DC-conducting series part is not an independent supply. Walk the
    # brief back to the input so the connector-side copper carries current.
    for r, feed in list(pl.feeds.items()):
        if feed["kind"] != "external" or r in over:
            continue
        node, seen = r, set()
        while node not in seen:
            seen.add(node)
            if node in over:
                break
            src = (nets.get(node) or {}).get("source") or {}
            link = ref_of.get(src.get("part"))
            upstream = src.get("upstream")
            if (src.get("kind") != "derived" or link not in conducting or
                    upstream not in pl.feeds or not on(link, node) or not on(link, upstream)):
                break
            node = upstream
        else:
            continue  # ambiguous cycle
        incoming = pl.feeds[node]
        if node == r:
            continue
        if (incoming["kind"] == "external" and gnd_pads(incoming["ref"])
                and (parts.get(uuid_of.get(incoming["ref"])) or {}).get("kind") == "connector"):
            pl.feeds[r] = dict(incoming)
            pl.notes.append(f"{r}: DC supply at {incoming['ref']} through passive path from {node}")
    for r in sorted(pl.feeds):
        ored = ((nets.get(r) or {}).get("source") or {}).get("ored")
        if ored and r not in over:
            pl.notes.append(f"{r}: OR-ed from several rails by diodes; its DC flow is taken through {pl.feeds[r]['ref']} alone, "
                            f"not from {', '.join(ored)}")
    # feeds that feed each other in a cycle (AMP_VDD from PCM_AVDD through U2, PCM_AVDD from AMP_VDD through U2: an
    # intent fact read the regulator backwards) have no way in for their current, and the DC flow cannot close.
    # Power cannot circulate among regulators, so one link is wrong: the one whose part's pins least say it outputs on
    # its rail and takes its input from the other (power_out or an OUT name there, power_in or an IN name on its input)
    # is dropped, the intent's fact before the brief's; the rail it fed is then fed by a connector on it with a ground
    # pad (the board's way in), else by nothing.
    def evidence(r, f):
        f = dict(f, rin=f.get("rin") or (f.get("cell") or {}).get("vin"))
        out_ = sum(1 for _, nt, pt, fn in pads.get(f["ref"], []) if nt == r and (pt == "power_out" or OUT_PIN.match(fn)))
        in_ = sum(1 for _, nt, pt, fn in pads.get(f["ref"], []) if nt == f.get("rin") and (pt == "power_in" or SUPPLY_PIN.match(fn)))
        bad = sum(1 for _, nt, pt, fn in pads.get(f["ref"], []) if nt == r and (pt == "power_in" or SUPPLY_PIN.match(fn)))
        return (bool(out_) + bool(in_) - bool(bad), r not in over)
    cut = set()                      # {(part, rail)}: the links dropped here
    for _ in range(len(pl.feeds)):
        cyc = None
        for r0 in sorted(pl.feeds):
            seen, x = [], r0
            while x in pl.feeds and x not in seen and pl.feeds[x]["kind"] in ("linear", "switching", "cell"):
                seen.append(x)
                # a cell's input is its cell's (a boost from +3V3 to +5V beside an LDO from +5V to +3V3 is a cycle too)
                x = pl.feeds[x]["cell"]["vin"] if pl.feeds[x]["kind"] == "cell" else pl.feeds[x].get("rin")
            if x == r0 and seen:
                cyc = seen
                break
        if not cyc:
            break
        r = min(cyc, key=lambda q: (evidence(q, pl.feeds[q]), q))
        f = pl.feeds.pop(r)
        cut.add((f["ref"], r))
        if f["kind"] == "cell":
            f = dict(f, rin=f["cell"]["vin"])
        conns = [(-score, ref) for score, ref in connector_candidates(r)]
        if conns:
            ref = max(conns)[1]
            pl.feeds[r] = dict(kind="external", ref=ref, out=on(ref, r), gnd=gnd_pads(ref))
        pl.notes.append(f"{r}: feeds {' -> '.join(cyc)} form a cycle with no way in; {f['ref']} as {r}'s source from "
                        f"{f.get('rin')} contradicts its pins most and is dropped"
                        + (f"; {pl.feeds[r]['ref']} (a connector on it) feeds it" if r in pl.feeds else ""))
    # a linear regulator passes its output current through from its input, so both rails have one sign: one between
    # rails of opposite signs (a fact or a brief that read an inverter as linear) has no input current it could pass
    # on. Its flow enters the board at it, as a regulator's whose input has no feed does, and the note says why.
    for r, f in pl.feeds.items():
        if f["kind"] == "linear" and volts(r) and volts(f.get("rin")) and sgn(r) != sgn(f["rin"]):
            f["flow_external"] = True
            f["gnd"] = f.get("gnd") or gnd_pads(f["ref"])
            pl.notes.append(f"{r}: {f['ref']} is linear from {f['rin']}, a rail of the opposite sign, which no linear "
                            f"regulator does; the DC flow enters at {f['ref']}")
    for c in cells.values():
        if _top(c) not in ("inverting_buck_boost", "inverting_buck") and volts(c["vin"]) and volts(c["vout"]) \
                and sgn(c["vin"]) != sgn(c["vout"]):
            pl.notes.append(f"{c['vout']}: {c['id']} runs between rails of opposite signs as a {_top(c)}; its DC flow is "
                            f"taken as its output's mirror image")
    # a feed with no pad on its rail delivers nowhere (a fact naming a source part with no pad there): it is no feed,
    # and its rail's loads are not in the band (before, its loads' current was dropped and the plan did not balance)
    for r in [r for r, f in pl.feeds.items() if f["kind"] != "cell" and not f.get("out")]:
        f = pl.feeds.pop(r)
        pl.notes.append(f"{r}: source {f['ref']} has no pad on it; its loads are not in the DC band")
    # a regulator or cell whose input net has no feed of its own: the DC flow enters the board at it (its input
    # current has nowhere to come from in the copper); its loss still comes from its input's voltage. A feed left
    # out further down (no ground anywhere) can leave another's input without a feed, so this runs again then (a
    # cell whose input lost its feed that way walked its current into a rail with no feed, unbalanced)
    def rin_of(f):
        return f["cell"]["vin"] if f["kind"] == "cell" else f.get("rin")

    def mark_unfed():
        for r, f in pl.feeds.items():
            if f["kind"] in ("linear", "switching", "cell") and not f.get("flow_external") and rin_of(f) not in pl.feeds:
                f["flow_external"] = True
                if f["kind"] == "cell":
                    c = f["cell"]
                    # the input current enters at the cell's input: a boost's inductor (its input is the inductor's
                    # current), else the controller's input pins (or an external-FET leg's high side)
                    ent = (c.get("ext") or {}).get("in_high") or (c["ind"] if _top(c) in ("boost", "boost_led") else None)
                    ent = ent or _fet_leg(c)[0]
                    f["entry"] = on(ent, c["vin"]) if ent and on(ent, c["vin"]) else supply(c["ctrl"], c["vin"])
                    f["gnd"] = _leg_return(pads, c) or gnd_pads(c["ctrl"])
                else:
                    f["gnd"] = f.get("gnd") or gnd_pads(f["ref"])
                pl.notes.append(f"{r}: {f['ref']}'s input {rin_of(f)} has no feed; the DC flow enters at {f['ref']}")
    mark_unfed()
    # an external feed returns at its own ground pads, else at the connectors' (the board's way out)
    conn_g = [t for ref, pp in pads.items() if (parts.get(uuid_of.get(ref)) or {}).get("kind") == "connector"
              for t in gnd_pads(ref)]
    # a switching regulator's input current differs from its output current: the difference returns through its
    # ground. One with no ground pad is an inverter whose GND pin is its negative rail (TI SLVA721): the difference
    # (its input current plus its output's magnitude) leaves its switch pin through the inductor to ground, so it
    # returns at its pads on a net an inductor or bead joins to a ground; else at the connectors' ground
    net_at = {f"{ref}.{n}": net for ref, pp in pads.items() for n, net, _, _ in pp}
    to_gnd = {}
    for e in bd.circuit.elems:
        a_, b_ = net_at.get(e.pa), net_at.get(e.pb)
        if e.kind in ("L", "FB") and a_ and b_ and (a_ in grounds) != (b_ in grounds):
            to_gnd.setdefault(b_ if a_ in grounds else a_, []).append(e.name)
    for r, f in pl.feeds.items():
        if f["kind"] == "switching" and not f["gnd"]:
            ret = [(n, net) for n, net, _, _ in pads.get(f["ref"], []) if net in to_gnd and net not in (r, f.get("rin"))]
            if ret:
                f["gnd"] = tok(f["ref"], [n for n, _ in ret])
                pl.notes.append(f"{r}: {f['ref']} has no ground pad; its return leaves at {', '.join(f['gnd'])} through "
                                f"{', '.join(sorted({x for _, net in ret for x in to_gnd[net]}))} to ground")
    changed = True
    while changed:
        changed = False
        for r in list(pl.feeds):
            f = pl.feeds[r]
            if (f["kind"] in ("external", "switching") or f.get("flow_external")) and not f["gnd"]:
                if conn_g:
                    f["gnd"] = conn_g
                    pl.notes.append(f"{r}: source {f['ref']} has no ground pad; its return is taken at the connectors' ground")
                else:
                    del pl.feeds[r]
                    changed = True
                    pl.notes.append(f"{r}: source {f['ref']} has no ground pad and the board no connector ground; left out")
        if changed:
            mark_unfed()
    # what each feed can deliver (its class rating, E5): a source current-limits, so no corner draws more. The rating is its
    # record's, else assumed from the part's kind, package or name: either bounds assumed loads only (load_currents)
    for r, f in pl.feeds.items():
        top, src = rated.get(f["ref"], {}).get("iout") or (None, "")
        if f["kind"] != "cell":
            f["rating"] = source_rating(ctx, uuid_of.get(f["ref"]), r, {})
            f["rating_assumed"] = f["rating"] is not None
            f["rating_basis"] = source_rating_basis(ctx, uuid_of.get(f["ref"]))
            if top:
                # the part's own record in place of its class. It is what the part is specified for, no stop: stated loads above it stand, and are told
                if top != f["rating"]:
                    pl.notes.append(f"{r}: {f['ref']} gives at most {top:g} A, its rated output ({src})"
                                    + (f", not the {f['rating']:g} A of its class" if f["rating"] else ""))
                f.update(rating=top, rating_assumed=True, rated=True, rating_basis=src)
        elif top and not f.get("I_stated"):
            f["I_out_max"] = top
    # a rail fed through a series part whose winding or resistance is in the circuit (a choke, a bead, a shunt, a fuse): the
    # current passes through it in the copper model and its I^2 R is heat (a 5 mOhm shunt at 15 A: 1.1 W). Injected at both its
    # pads as well, none of it flowed through the part
    joins = {frozenset((e.pa, e.pb)) for e in bd.circuit.elems if e.kind in LUMP_HEAT_KINDS}
    for r, f in pl.feeds.items():
        if f["kind"] == "linear":
            f["conducts"] = any(frozenset((a, b_)) in joins for a in f.get("inp") or [] for b_ in f.get("out") or [])
            if f["conducts"]:
                # the resistance between the two rails: every part of the circuit that joins them, side by side
                f["ohms"] = {e.name: max(float(e.z(1.0).real), 1e-6) for e in bd.circuit.elems
                             if e.kind in DC_KINDS and {e.a, e.b} == {r, f["rin"]}}
    feeders = {f["ref"] for f in pl.feeds.values()}

    def consumer(ref):
        p = parts.get(uuid_of.get(ref)) or {}
        k, sb = p.get("kind"), p.get("subtype")
        return (k == "module" and sb not in LINEAR + SWITCHING + ("charge_pump",)) or (k == "ic" and sb in CONSUMER_SUB)

    def by_rail(ref):
        """{rail: value} the facts state per rail for part ref (parts.<ref>.I_A_by_rail)."""
        v = (((intent or {}).get("parts") or {}).get(ref) or {}).get("I_A_by_rail")
        return v if isinstance(v, dict) else {}

    def part_share(ref, r, skip=None):
        """Rail r's share of part ref's supply pads over the fed rails it draws from (not one it feeds, nor `skip`,
        nor one whose current the facts state on its own: parts.<ref>.I_A_by_rail)."""
        own = set(by_rail(ref))
        pp_ = pads.get(ref, [])
        # an IC's or module's rails are those it draws from (draws_from): supply() falls back to every pad on a rail
        # without a supply-named one, so an MCU's VBUS-detect input on 5V took half the current its 3V3 pins carry
        ic_ = (parts.get(uuid_of.get(ref)) or {}).get("kind") in ("ic", "module")
        n = {r2: len(supply(ref, r2)) for r2 in pl.feeds if pl.feeds[r2].get("ref") != ref and r2 != skip
             and r2 not in own and any(net == r2 for _, net, _, _ in pp_)
             and (not ic_ or r2 == r or draws_from(pp_, r2, rails))}
        return n.get(r, 0) / sum(n.values()) if sum(n.values()) else 1.0
    def motor_supplies(ref):
        """The rails that feed the motor through motor driver ref's own output transistors: those on a pin named as the motor
        supply (a pin without a name: on a net named so); else the one of the rails it draws from that no regulator makes from
        another of them and that has the highest voltage
        (its logic and reference pins take less), at the same voltage the one with the most pins. None where ref switches
        external transistors: their supply carries the motor's current. None, with a note that asks, where such a rail has no
        known feed or voltage, or is the supply of the board's digital parts: ref's pin on it may be its logic supply alone."""
        pp = pads.get(ref, [])
        near = {net: net for _, net, _, _ in pp if net and net not in rails and net not in grounds}
        for r2, q in pads.items():                                # a gate sits on the pin's net or behind its gate resistor
            if len(q) == 2 and (parts.get(uuid_of.get(r2)) or {}).get("kind") == "resistor":
                for (_, x, _, _), (_, y, _, _) in (q, q[::-1]):
                    if near.get(x) == x and y and y not in rails and y not in grounds:
                        near.setdefault(y, x)
        gates = set()
        for r2, q in pads.items():
            p2 = parts.get(uuid_of.get(r2)) or {}
            for _, net, _, fn in q:
                if net in near and r2 != ref and (p2.get("kind") == "transistor" or not p2.get("subtype") and GATE_PIN.match(fn or "")):
                    gates.add((r2, near[net]))
        if gates and min(len(set(x)) for x in zip(*gates)) >= 2:                # two transistors, driven by two pins
            return ()
        named = {net for _, net, _, fn in pp if net and MOTOR_PIN.match((fn or net.rsplit("/", 1)[-1]).upper())}
        if named:
            return tuple(sorted(n for n in named if n in pl.feeds))
        drawn = [n for n in {net for _, net, _, _ in pp} if n in rails and n not in grounds and sgn(n) > 0 and draws_from(pp, n, rails)
                 and (pl.feeds.get(n) or {}).get("ref") != ref and (n in pl.feeds or n in decoupled)]
        first = [n for n in drawn if not any(m in up and any(made(x) for x in up[:up.index(m)]) for up in [_chain(pl, n)] for m in drawn)]
        if first and not any(n not in pl.feeds or len(first) > 1 and volts(n) is None for n in first):
            top = max(first, key=lambda n: (volts(n) or 0.0, len(supply(ref, n)), n))
            if not feeds_logic(top):
                return (top,)
        pl.notes.append(f"{ref}: the board does not say which of its pins is the motor's supply, and its motor's current is not in "
                        f"the DC band; name the pin or its net (VM), or state parts.{ref}.I_A_by_rail (and the rail's voltage and source)")
        return ()
    def feeds_logic(r):
        """Whether a digital part (a controller, FPGA, memory or logic IC) draws from rail r."""
        return any(p2.get("kind") == "ic" and (p2.get("subtype") in ("memory", "logic") or compute_class("ic", p2.get("subtype"), ctx.npins(u2)))
                   and draws_from(pads.get(p2["ref"], []), r, rails) for u2, p2 in parts.items())
    def made(r):
        """Whether a converter or a linear regulator feeds rail r, not a fuse, shunt or switch from a rail of the same voltage."""
        f = pl.feeds[r]
        return f["kind"] == "cell" or f["kind"] != "external" and (parts.get(uuid_of.get(f["ref"])) or {}).get("kind") in ("ic", "module")
    # the nets with a capacitor to ground, which a supply has and an output seldom
    decoupled = {net for ref, q in pads.items() if (parts.get(uuid_of.get(ref)) or {}).get("kind") == "capacitor" and len(q) == 2
                 and any(n in grounds for _, n, _, _ in q) for _, net, _, _ in q}
    # loads: parts that draw from a rail and return at their own ground
    # an export through a connector without a ground pad of its own returns through the board's other connectors'
    # grounds (a stack connector carries the rail, its mate the ground)
    # Resolve quiescent currents from identified terminals once per part.
    # A driver rail can carry external load power in addition to local bias.
    through_rails = set(pl.bridge_legs.values())
    linear_inputs = {(f["ref"],f.get("rin")) for f in pl.feeds.values() if f["kind"]=="linear"}
    tables = {p["ref"]: lookup_part(part_text(p, intent), value=part_name(p, intent))
              for p in parts.values() if p.get("kind") in ("ic","module","led")}
    conn_g_all = conn_g
    lib_of = {fp.ref: getattr(fp, "lib_id", None) or getattr(fp, "name", None) for fp in board.footprints}
    motors = {}                      # {motor driver: the rails its motor's current comes from}
    for r in sorted(pl.feeds):
        for ref, pp in pads.items():
            u = uuid_of.get(ref)
            kind = (parts.get(u) or {}).get("kind")
            # a stated port: the facts give a current (parts.<ref>.I_A) for a part that is no load by its kind (a
            # stage's output capacitor). Their author says the rail's current leaves the copper there: a converter
            # judged without the board it will feed (haslam.stage.alone) delivers its output at its output capacitors.
            # Without it such a part was skipped and its stated current silently ignored
            if not any(net == r for _, net, _, _ in pp):
                continue
            iv = ((intent or {}).get("parts") or {}).get(ref, {}).get("I_A")
            shunt = False
            if (kind == "resistor" and len(pp)==2 and gnd_pads(ref) and r not in grounds
                    and not parts[u].get("dnp") and iv is None and not by_rail(ref)):
                ohms = resistance(parts[u].get("value"))
                voltage = volts(r)
                if ohms and ohms > 0 and voltage:
                    iv = abs(voltage)/ohms
                    shunt = True
            port = kind not in LOAD_KINDS and iv is not None
            tab = tables.get(ref, {})
            through = (ref,r) in through_rails
            bias, pin_specific = terminal_bias(tab,pp,r,(ref,r) in linear_inputs)
            if not bias and (ref in feeders and pl.feeds[r]["ref"] == ref or ref in cell_parts and not port or
                             ref in feeders and not consumer(ref) and any(
                                 f.get("rin") == r and f["ref"] == ref for f in pl.feeds.values())):
                continue
            if kind not in LOAD_KINDS and not port:
                continue
            sub = (parts.get(u) or {}).get("subtype")
            if kind == "ic" and sub in REGULATORS and not port and not any(pt or fn for _, _, pt, fn in pp) and not (
                    ref not in feeders and pl.feeds[r]["ref"] != ref and _source_stated(pl.feeds[r], nets.get(r))):
                # a regulator whose pins say nothing: a pad on a rail is its input or its output. It draws where the rail
                # has a source of its own; elsewhere it may be the source, and no load is taken there
                if ref not in feeders:
                    pl.notes.append(f"{r}: {ref} is a regulator and the board does not say which of its pins is its output; "
                                    f"what it draws or delivers here is not in the DC band")
                continue
            if (ref, r) in cut and ref not in feeders and iv is None and not bias and r not in by_rail(ref):
                continue                    # what it gives there is not in the plan, and it draws nothing there (a charger's battery pin)
            if ref in mains:
                continue                    # its power comes from the mains: what it has on a rail is its output
            g = gnd_pads(ref)
            stated = ((intent or {}).get("parts") or {}).get(ref, {}).get("I_A") is not None or r in by_rail(ref)
            if not g and stated and len({nt for _, nt, _, _ in pp}) == 1:
                # a one-terminal power part (a screw stud, a blade, a wire pad): its current comes back at its mate, the
                # parts of the same footprint on ground alone, not shared over every connector's ground
                mates = [r2 for r2, pp2 in sorted(pads.items()) if r2 != ref and pp2 and lib_of.get(r2) and
                         lib_of.get(r2) == lib_of.get(ref) and all(nt in grounds for _, nt, _, _ in pp2)]
                g = [t for r2 in mates for t in gnd_pads(r2)]
                if g:
                    pl.notes.append(f"{r}: {ref} has no ground pad; its return is taken at {', '.join(mates)} (the same "
                                    f"terminal on ground)")
            if not g and (kind == "connector" or port and len({nt for _, nt, _, _ in pp}) == 1) and stated and conn_g_all:
                g = [t for t in conn_g_all if not t.startswith(ref + ".")]
                if g:
                    pl.notes.append(f"{r}: export {ref} has no ground pad; its return is taken at the other connectors' ground")
            ret = None
            split = kind in ("ic", "module") and any(nt in pl.feeds and sgn(nt) < 0 for _, nt, _, _ in pp) and \
                any(nt in pl.feeds and sgn(nt) > 0 for _, nt, _, _ in pp)
            if not g and split and sgn(r) > 0:
                # a split-supply part with no ground pin (an op-amp across +-12 V): its current runs from the positive
                # rail through it into the negative one, and none of it through ground. Without this it was no load.
                # Seen from its negative rail it is this same load (no ground pad there either: skipped below)
                negs = sorted(net for net in {nt for _, nt, _, _ in pp} if net in pl.feeds and sgn(net) < 0)
                if negs:
                    ret = max(negs, key=lambda n: (len(supply(ref, n)), n))
                    g = supply(ref, ret)
            if not g:
                continue
            if shunt:
                a = iv
                pl.notes.append(f"{r}: {ref} draws {a:g} A from rail voltage and resistance")
            elif port:
                a = fact_interval(iv, f"facts.parts.{ref}.I_A")[0]
                pl.notes.append(f"{r}: {ref} ({kind}) is a load by the facts' parts.{ref}.I_A (a stated port)")
            elif kind in LOAD_PRIOR:
                a = LOAD_PRIOR[kind] if supply(ref, r) and draws_from(pp, r, rails) or kind == "oscillator" else 0.0
            else:
                a = load_current(ctx, u, r, {}, draws=draws_from(pp, r, rails) if kind in ("ic", "module") else None)
            rating = a if kind == "connector" else None
            if kind == "connector":
                a = EXPORT_SHARE * a                 # an export: 1 % of its rating unless the facts say (EXPORT_SHARE)
            # a motor driver whose record states what the chip itself takes; the motor's current enters at the same pin as well
            motor = 0.0
            if kind == "ic" and sub == "motor_driver" and iv is None and r not in by_rail(ref) and (bias or pin_specific or "I_supply_A" in tab):
                if ref not in motors:
                    motors[ref] = motor_supplies(ref)
                motor = a / len(motors[ref]) if r in motors[ref] else 0.0
            if bias and iv is None:
                a = bias[0]
            if a <= 0:
                continue
            ld = dict(ref=ref, rail=r, sup=supply(ref, r), gnd=g, prior=a, fixed_resistance=shunt)
            if port and (kind == "capacitor" or len({nt for _, nt, _, _ in pp}) == 1):
                # its current leaves the board there: a part with one terminal, or a capacitor standing for the stage's
                # output, turns none of V I into heat (haslam.excite.heat)
                ld["off_board"] = True
            if ret:
                ld["ret"] = ret          # its return rail: its current leaves there, into that rail's feed
            # the intent states a part's whole current: on several rails it is split by their share of the part's
            # supply pads (an MCU's 3V3 pins carry its current, not its VBUS-detect pin as well); a split-supply
            # part's whole current crosses both its rails
            ld["part_share"] = share = part_share(ref, r, skip=ret)
            what = f"{ref} rail voltage / resistance" if shunt else f"facts.parts.{ref}.I_A"
            if r in by_rail(ref):
                # the facts state this rail's current on its own (a connector exporting 5V and 3V3 to a board that
                # draws them unequally): no share of the part's whole current. Split by supply pads, J7's 5V and
                # 3V3 exports could only be stated equal
                iv, share, what = by_rail(ref)[r], 1.0, f"facts.parts.{ref}.I_A_by_rail.{r}"
                ld["part_share"] = 1.0
                ld["by_rail"] = True
            if bias and iv is None:
                share = ld["part_share"] = 1.
            elif through and iv is None:
                ld["pass_through"] = True
                pl.notes.append(f"{ref}: {r} current is a load prior, excluded from driver heat")
            elif pin_specific and iv is None and not motor:
                continue  # e.g. measuring a rail does not make it a supply
            # every load draws its own current, whatever feeds its rail: a converter cell's output is what its
            # loads take (haslam.excite.heat sets its operating current from them), not a current its rail's loads
            # share out (solar-small's LTC2959 coulomb counter, < 1 uA, took the whole LTC3130 output: 1.5 W)
            if shunt:
                p = Param(f"dc:{ref}@{r}", "I_A", iv, iv, iv, "A", "prior", what)
            elif iv is not None:
                typ, lo, hi = (x * share for x in fact_interval(iv, what))
                p = Param(f"dc:{ref}@{r}", "I_A", typ, lo, hi, "A", "intent",
                          "the intent file" + (f" ({share:.0%} of the part's current: its share of supply pads)" if share < 1 else "")
                          + (" (its current on this rail)" if ld.get("by_rail") else ""))
            elif motor:
                # no record of the chip tells the motor's current: its class current, once per part. Only the chip's own part is
                # heat in it (haslam.excite.heat), and only the motor's gives way where the feed delivers less (load_currents)
                own, lo, hi, src = bias or (tab["I_supply_A"] if not pin_specific else (0.0, 0.0, 0.0, "its record gives this pin none"))
                p = Param(f"dc:{ref}@{r}", "I_A", motor + own * share, motor / 3 + lo * share, 3 * motor + hi * share, "A", "prior",
                          f"the motor's current by class (E5) x/3 .. x3, {motor:.3g} A, and the chip's own {own * share * 1e3:.3g} mA ({src})")
                ld.update(prior=p.typ, pass_through=True, own_share=own * share / p.typ, guess=motor / p.typ)
            elif bias or "I_supply_A" in tab:
                typ, lo, hi, src = bias or tab["I_supply_A"]
                p = Param(f"dc:{ref}@{r}", "I_A", typ * share, lo * share, hi * share, "A", "part_table", src)
            elif kind == "ic" and sub in MONITOR_SUB:
                lo, hi = MONITOR_A
                p = Param(f"dc:{ref}@{r}", "I_A", math.sqrt(lo * hi), lo, hi, "A", "prior",
                          f"{sub} IC supply current (sense, monitor and data-converter ICs draw uA to mA; class range)")
            elif compute_class(kind, sub, ctx.npins(u)):
                cc_ = compute_class(kind, sub, ctx.npins(u))
                lo, typ, hi = (x * share for x in COMPUTE_A[cc_])
                p = Param(f"dc:{ref}@{r}", "I_A", typ, lo, hi, "A", "prior",
                          f"{cc_} supply current, class value from the datasheet library ({COMPUTE_A[cc_][1] * 1e3:.3g} mA "
                          f"for the whole part, {COMPUTE_A[cc_][0] * 1e3:.3g}-{COMPUTE_A[cc_][2] * 1e3:.3g} mA), "
                          f"{share:.0%} on this rail by supply pads; state parts.{ref}.I_A")
                ld["prior"] = typ
            elif kind == "connector":
                lo, hi = a * EXPORT_BAND[0], a * EXPORT_BAND[1]
                p = Param(f"dc:{ref}@{r}", "I_A", a, lo, hi, "A", "prior",
                          f"connector export not stated by the facts: {EXPORT_SHARE * 100:g} % of its {rating:g} A rating "
                          f"({lo / rating * 100:.3g} % .. {hi / rating * 100:.3g} %); state parts.{ref}.I_A")
            else:
                p = Param(f"dc:{ref}@{r}", "I_A", a, a / 3, 3 * a, "A", "prior", f"{kind} load current by class (E5) x/3 .. x3")
                if kind == "ic" and sub == "motor_driver":
                    ld["guess"] = 1.0             # its class current is its motor's
            top, src = rated.get(ref, {}).get("iin") or (None, "")
            if top is None and "pin" in rated.get(ref, {}) and volts(r):
                top, src = rated[ref]["pin"][0] / abs(volts(r)), rated[ref]["pin"][1]
            if top and not ld.get("guess") and p.source == "prior" and p.hi > top:
                # a converter that the plan knows no output of draws its class current here, but no more than it is rated to take at full load
                typ = min(p.typ, top)
                p = Param(p.subject, p.name, typ, min(p.lo, typ / 3), top, "A", "prior",
                          f"{p.basis}, bounded by the {top:.3g} A that it takes at full load ({src})")
                ld["prior"] = typ
                pl.notes.append(f"{r}: {ref} draws at most {top:.3g} A, its full-load input ({src})")
            pl.params.append(p)
            ld["key"] = (p.subject, p.name)
            pl.loads.append(ld)
            if kind == "connector" and p.source == "prior":
                pl.exports_assumed.append(dict(ref=ref, rail=r, key=ld["key"], rating_A=rating, assumed_A=a,
                                               lo_A=p.lo, hi_A=p.hi))
    occupied = set(cell_parts) | {ld["ref"] for ld in pl.loads}
    for ld in series_loads(pads, {p["ref"]: p for p in parts.values()}, pl.feeds, grounds, occupied):
        ref, r = ld["ref"], ld["rail"]
        voltage = volts(r)
        if not voltage or voltage <= 0:
            continue
        limit = voltage / sum(ld["series_R"].values())
        iv = ((intent or {}).get("parts") or {}).get(ref, {}).get("I_A")
        if iv is None:
            # The non-resistive load dissipates I(V-IR), maximized at V/(2R).
            # Bracket the off and shorted limits without guessing a forward voltage.
            typ, lo, hi = limit / 2, 0., limit
            ld["stress_limit_A"] = limit
            why = (f"{ref}: series load stress envelope at {voltage:g} V, off to V/R. "
                   f"Reference maximizes combined LED and switch heat, not predicted brightness or duty. "
                   f"State parts.{ref}.I_A for operating current.")
        else:
            typ, lo, hi = fact_interval(iv, f"facts.parts.{ref}.I_A")
            if lo < 0 or hi > limit:
                raise ValueError(f"{ref}: series current outside 0 to V/R ({limit:g} A)")
            why = f"{ref}: series current from parts.{ref}.I_A"
        if ld["series_switch"]:
            why += " Residual load heat is lumped at the LED, switch junction unresolved."
        pl.notes.append(why)
        p = Param(f"dc:{ref}@{r}", "I_A", typ, lo, hi, "A", "intent" if iv is not None else "prior", why)
        pl.params.append(p)
        ld.update(prior=typ, key=(p.subject, p.name), part_share=1.)
        pl.loads.append(ld)
    # the converter stages' loads where the facts state none (haslam.excite.loads): their outputs' loads are scaled
    # to the stage's default (or stated nets.<rail>.I_A) current, or its power connector carries it
    def export_load(ref, r):
        """A load for connector ref exporting rail r (its return at its ground pads, else the other connectors')."""
        g = gnd_pads(ref) or [t for t in conn_g_all if not t.startswith(ref + ".")]
        sup = supply(ref, r)
        if not g or not sup:
            return None
        ld = dict(ref=ref, rail=r, sup=sup, gnd=g, prior=0.0, part_share=1.0)
        pl.loads.append(ld)
        return ld
    pl.volts = {r: volts(r) for r in rails}            # the stages' ratios read them (set again below, unchanged)
    pl.volts.update({n: volts(n) or pl.volts.get(r) for n, r in extra_v.items()})
    default_loads(pl, srcs, P, export_load)
    # the rail each cell's controller runs from, for its own heat (haslam.excite.heat): the highest one on its supply
    # pins, else the cell's input
    ctrls = {f["cell"]["ctrl"] for f in pl.feeds.values() if f["kind"] == "cell"}
    for f in pl.feeds.values():
        if f["kind"] == "cell":
            c = f["cell"]
            at = [abs(volts(net)) for _, net, pt, fn in pads.get(c["ctrl"], ()) if net in rails and net != c["sw"] and volts(net)
                  and (pt == "power_in" or SUPPLY_PIN.match((fn or "").strip("~{}")))]
            c["ctrl_V"] = max(at, default=abs(volts(c["vin"]) or 0.0))

    def charge_current(ref):
        """(typ, lo, hi, source, basis) of the current that charger ref gives its cell, None where nothing tells: the facts'
        parts.<ref>.I_A; else what its program resistor sets, its record's gain over the resistor; else its class
        current within what it is rated for. Its low end is where it ends the charge."""
        iv = (((intent or {}).get("parts") or {}).get(ref) or {}).get("I_A")
        if iv is not None:
            return (*fact_interval(iv, f"facts.parts.{ref}.I_A"), "intent", f"facts.parts.{ref}.I_A (its charge current)")
        lim = rated.get(ref) or {}
        most, sheet = lim.get("iout") or (None, "")
        if most is None:
            return None
        end = lim.get("iterm_ratio", (None,))[0]
        gain = lim.get("prog_gain", (None,))[0]
        prog = {net for _, net, _, fn in pads[ref] if PROG_PIN.match(fn)} - set(grounds)
        rs = [(q, ohm) for q, pp in sorted(pads.items()) for p in [parts.get(uuid_of.get(q)) or {}]
              if p.get("kind") == "resistor" and len(prog) == 1 and {net for _, net, _, _ in pp} - set(grounds) == prog
              and any(net in grounds for _, net, _, _ in pp) and (ohm := resistance(p.get("value")))]
        if gain and rs:
            a = gain * sum(1 / ohm for _, ohm in rs)
            by = f"{gain:g} V over its program resistor {' and '.join(q for q, _ in rs)}"
            if a > most:
                a, by = most, f"{by} is {a:.3g} A, more than the {most:g} A it is rated for"
            return a, a * (end or 0.0), a, "part_table", f"{by} ({sheet})"
        typ = min(source_rating(ctx, uuid_of.get(ref), None, {}) or most, most)
        return typ, typ * (end or 0.0), most, "prior", f"its class current within the {most:g} A it is rated for ({sheet}); no program resistor read"

    charge_loads(pl, _typical(pl, srcs, P), charge_current, export_load, {
        r: ([(ref, kind) for ref, pp in sorted(pads.items()) if any(net == r for _, net, _, _ in pp)
             if (kind := (parts.get(uuid_of.get(ref)) or {}).get("kind")) in ("battery", "connector")])
        for r, f in pl.feeds.items() if f["kind"] in ("linear", "switching") and (parts.get(uuid_of.get(f["ref"])) or {}).get("subtype") == "charger"
        and any(net == r and CELL_PIN.match(fn) for _, net, _, fn in pads.get(f["ref"], []))})
    # a regulator's own stated draw (parts.<ref>.I_A on a part that feeds a rail and is no consumer) has no place in
    # this plan: its ground current is not modelled, and the facts compiler also writes a linear charger's charge current
    # there, so it cannot be read as a quiescent current. A cell's controller heats by it (haslam.excite.heat); for the
    # others it is said
    unused = sorted(ref for ref in feeders if not consumer(ref) and ref not in ctrls and ((intent or {}).get("parts") or {}).get(ref, {})
                    .get("I_A") is not None and not any(ld["ref"] == ref for ld in pl.loads))
    if unused:
        pl.notes.append("facts parts.<ref>.I_A not used for a regulator's own draw (its quiescent current is not in the "
                        "DC band): " + ", ".join(unused))
    # a current the facts state for a part whose nets this plan has no fed rail or return for: said, not dropped
    lost = sorted(ref for ref, d in ((intent or {}).get("parts") or {}).items() if isinstance(d, dict) and
                  d.get("I_A") is not None and ref in pads and ref not in feeders and ref not in cell_parts and
                  not any(ld["ref"] == ref for ld in pl.loads))
    if lost:
        pl.notes.append("facts parts.<ref>.I_A not in the DC band (no pad on a rail with a feed, or no return to ground): "
                        + ", ".join(lost) + "; state the rail's voltage and source (nets.<net>.V_V, .source, .from)")
    # self-powered consumers: a part that sources a rail from off the board (its own USB or battery) and draws
    # its own current there: no DC flow in the carrier's copper, but its own dissipation heats the board
    pl.self_loads = []
    for ref in sorted({f["ref"] for f in pl.feeds.values() if f["kind"] == "external" and f.get("ref")}):
        if not consumer(ref) or any(ld["ref"] == ref for ld in pl.loads):
            continue
        fed = [r for r, f in pl.feeds.items() if f["kind"] == "external" and f.get("ref") == ref]
        r = max(fed, key=lambda n: (volts(n) or 0.0, n))
        u = uuid_of.get(ref)
        iv = ((intent or {}).get("parts") or {}).get(ref, {}).get("I_A")
        if iv is not None:
            p = Param(f"dc:{ref}@{r}", "I_A", *fact_interval(iv, f"facts.parts.{ref}.I_A"), "A", "intent",
                      "the intent file (the part's own draw, from its own input)")
        elif compute_class((parts.get(u) or {}).get("kind"), (parts.get(u) or {}).get("subtype"), ctx.npins(u)):
            cc_ = compute_class((parts.get(u) or {}).get("kind"), (parts.get(u) or {}).get("subtype"), ctx.npins(u))
            lo, typ, hi = COMPUTE_A[cc_]
            p = Param(f"dc:{ref}@{r}", "I_A", typ, lo, hi, "A", "prior",
                      f"{cc_} own draw, class value from the datasheet library (COMPUTE_A)")
        else:
            a = load_current(ctx, u, r, {}, draws=True)
            if a <= 0:
                continue
            p = Param(f"dc:{ref}@{r}", "I_A", a, a / 3, 3 * a, "A", "prior",
                      f"{(parts.get(u) or {}).get('kind')} own draw by class (E5) x/3 .. x3")
        pl.params.append(p)
        mine = [t for n, net, _, _ in pads.get(ref, []) for t in tok(ref, [n]) if net in fed or net in grounds]
        pl.self_loads.append(dict(ref=ref, rail=r, key=(p.subject, p.name), pads=mine or tok(ref, [n for n, _, _, _ in pads.get(ref, [])])))
        pl.notes.append(f"{r}: {ref} powers itself from off the board; its own draw heats it but flows in no carrier copper")
    for ex in pl.exports_assumed:
        ex["only_load"] = all(ld["ref"] == ex["ref"] for ld in pl.loads if ld["rail"] == ex["rail"])

    def feed_output(r, seen=()):
        """(typ, lo, hi, source, basis) of the current rail r's feed is stated or ledgered to deliver, None without
        one: a cell's output from its operating current (the facts' cells.<id>.I_out_A, else its ledger I_A, the
        commutated current, through its topology at its typical duty), a charger's from parts.<ref>.I_A (what the
        facts compiler writes for a charger: its charge current). A rail fed through a series part (a blocking diode,
        a fuse) from a rail that feeds nothing else and has no load of its own carries that rail's feed's current."""
        f = pl.feeds.get(r) or {}
        rin = f.get("rin")
        if f.get("kind") == "linear" and rin and rin not in seen and \
                (parts.get(uuid_of.get(f.get("ref"))) or {}).get("kind") in SERIES + ("connector",) and \
                not any(ld["rail"] == rin or ld.get("ret") == rin for ld in pl.loads) and \
                [r2 for r2, f2 in pl.feeds.items() if (f2["cell"]["vin"] if f2["kind"] == "cell" else f2.get("rin")) == rin] == [r]:
            up = feed_output(rin, seen + (r,))
            if up is not None:
                return (*up[:4], f"{up[4]}, through {f['ref']}")
        if f.get("kind") == "cell":
            c = f["cell"]
            sid = c["id"]
            io = cellid.entry(intent, sid).get("I_out_A")
            if io is not None:
                return (*fact_interval(io, f"facts.cells.{sid}.I_out_A"), "intent", f"facts.cells.{sid}.I_out_A")
            # a 4-switch cell's current is its switching leg's (as its cap above): the buck leg's ledger I_A is 0 in
            # the boost region, where it alone gave the feed no output
            src = max((s2 for s2 in (c["src"], c.get("src2")) if s2),
                      key=lambda s2: max((p.hi for p in (P.get(s2) or {}).values() if getattr(p, "name", "") == "I_A"),
                                         default=-1.0))
            ps = {getattr(p, "name", ""): p for p in (P.get(src) or {}).values()}
            pi = ps.get("I_A")
            if pi is None or pi.hi <= 0:
                return None
            D = min(max(ps["D"].typ if "D" in ps else 0.5, 0.02), 0.98)
            if c["cls"] == "buckboost":
                # I_L is the output current bucking, the input current boosting (as _cell_cap)
                vo, vi = abs(volts(r) or 0.0), abs(volts(c["vin"]) or 0.0)
                k = max(1.0, vo / (c.get("eta", 1.0) * vi)) if vo and vi else 1.0
                vals = [x / k for x in (pi.typ, pi.lo, pi.hi)]
            else:
                vals = [CV.output_from_inductor(_top(c), x, D) for x in (pi.typ, pi.lo, pi.hi)]
            return (*vals, pi.source, f"{sid}'s operating current ({pi.source}: {pi.basis})")
        ref = f.get("ref")
        if f.get("kind") in ("linear", "switching") and (parts.get(uuid_of.get(ref)) or {}).get("subtype") == "charger":
            if (((intent or {}).get("parts") or {}).get(ref) or {}).get("I_A") is not None or \
                    any(net == r and CELL_PIN.match(fn) for _, net, _, fn in pads.get(ref, [])):
                return charge_current(ref)
        return None

    # A rail whose only loads are connector exports the facts do not state carries what its feed delivers, not 1 % of
    # the connectors' rating: a converter or charger on the board exists to power them (obd-solar's LTC3115-1 into
    # its USB-C receptacle read 30 mA, so 0.127 mm on its 3.5 A path read 0 K). The feed's current is split over the
    # exports by their rating (EXPORT_FROM_FEED says which feed currents count). A converter stage the facts state
    # no load for is not here: default_loads (above) already ran its rail at the stage's assumed load (its power
    # connector carries it, or its exports share it by their priors, i.e. their ratings) and took those exports out of
    # exports_assumed, so a stage's unstated export has one value, one note and one question (kind assumed_load). What
    # remains here: a stated cell current (cells.<id>.I_A / I_out_A), a charger's, a rail fed through a series part.
    if EXPORT_FROM_FEED != "off":
        by_key = {(p.subject, p.name): i for i, p in enumerate(pl.params)}
        for r in sorted({ex["rail"] for ex in pl.exports_assumed}):
            exs = [ex for ex in pl.exports_assumed if ex["rail"] == r]
            if any(ld["rail"] == r and not any(ld["key"] == ex["key"] for ex in exs) for ld in pl.loads):
                continue        # another load on the rail (an IC, a stated export): the 1 % prior stands
            if any(ld.get("ret") == r for ld in pl.loads) or any(
                    (f2["cell"]["vin"] if f2["kind"] == "cell" else f2.get("rin")) == r for f2 in pl.feeds.values()):
                continue        # it feeds a regulator or a split-supply load returns into it: drawn otherwise
            fo = feed_output(r)
            if fo is not None and EXPORT_FROM_FEED == "band":
                # the feed's current bounds the exports from above (as a cell's I_A bounds its rail's loads): the
                # band's top rises to it, the typical stays the 1 % prior, so the copper's worst corner (drop, track
                # heating) sees what the converter can deliver while temperatures, which take a prior export at its
                # typical (haslam.excite.heat), are not raised by a guess
                tot = sum(ex["rating_A"] for ex in exs) or 1.0
                for ex in exs:
                    k = ex["rating_A"] / tot
                    old = pl.params[by_key[ex["key"]]]
                    hi = max(old.hi, fo[2] * k)
                    if hi > old.hi:
                        pl.params[by_key[ex["key"]]] = Param(old.subject, "I_A", old.typ, old.lo, hi, "A", old.source,
                                                             old.basis + f"; its top is what {pl.feeds[r]['ref']} delivers "
                                                             f"({fo[2] * k:.3g} A, {fo[4]}): its rail's only loads are exports")
                        ex.update(hi_A=hi, feed_top_A=fo[2] * k)
                pl.notes.append(f"{r}: its only loads are unstated exports ({', '.join(ex['ref'] for ex in exs)}); their "
                                f"band reaches what {pl.feeds[r]['ref']} delivers ({fo[2]:.3g} A; {fo[3]}), the typical stays "
                                f"{EXPORT_SHARE * 100:g} % of their rating")
                continue
            if fo is not None and EXPORT_FROM_FEED == "stated" and fo[3] != "intent":
                # the converter's current is a class prior too: the 1 % stands, and the evaluation says what to state
                pl.notes.append(f"{r}: its only loads are unstated exports ({', '.join(ex['ref'] for ex in exs)}) and "
                                f"{pl.feeds[r]['ref']}'s current is a {fo[3]} ({fo[0]:.3g} A): they are taken at "
                                f"{EXPORT_SHARE * 100:g} % of their rating; state parts.<ref>.I_A or the converter's I_A")
                for ex in exs:
                    ex["feed_prior_A"] = fo[0]
                continue
            if fo is None:
                continue
            typ, lo, hi, src, basis = fo
            tot = sum(ex["rating_A"] for ex in exs) or 1.0
            for ex in exs:
                k = ex["rating_A"] / tot
                old = pl.params[by_key[ex["key"]]]
                p = Param(old.subject, "I_A", typ * k, lo * k, hi * k, "A", src,
                          f"its rail {r}'s only load{'s are' if len(exs) > 1 else ' is'} unstated export"
                          f"{'s' if len(exs) > 1 else ''}: what {pl.feeds[r]['ref']} delivers, {basis}"
                          + (f" ({k:.0%} of it: its share of the exports' rating)" if k < 1 else ""))
                pl.params[by_key[ex["key"]]] = p
                ex.update(assumed_A=p.typ, lo_A=p.lo, hi_A=p.hi, from_feed=pl.feeds[r]["ref"])
            pl.notes.append(f"{r}: its only loads are unstated exports ({', '.join(ex['ref'] for ex in exs)}); they take "
                            f"what {pl.feeds[r]['ref']} delivers ({typ:.3g} A, {lo:.3g} .. {hi:.3g}; {src})")
    # A charger with nothing on its rail charges a battery off the board: a converter rail that nothing draws from,
    # joined by one series part (a blocking FET or diode, a sense resistor) to a rail an external source feeds (the
    # battery's connector), delivers its current through that part into the source. obd-solar's CN3767 (CHG_OUT ->
    # Q203 -> VBAT -> F101 -> J101, the car's battery): its whole charge path carried no current. The battery takes it
    # at its feed pads and gives it back at its ground pads; the series part passes it (lumped, as a linear feed's).
    if CHARGE_SINKS:
        loaded = {ld["rail"] for ld in pl.loads} | {ld.get("ret") for ld in pl.loads}
        fed_from = {(f2["cell"]["vin"] if f2["kind"] == "cell" else f2.get("rin")) for f2 in pl.feeds.values()}
        for r in sorted(pl.feeds):
            f = pl.feeds[r]
            if r in loaded or r in fed_from or f.get("flow_external"):
                continue
            if f["kind"] != "cell" and (parts.get(uuid_of.get(f.get("ref"))) or {}).get("subtype") != "charger":
                continue
            fo = feed_output(r)
            if fo is None:
                continue
            own_parts = (f["cell"]["parts"] if f["kind"] == "cell" else {f["ref"]})
            # a charge path into a battery runs through a blocking part (obd-solar's Q203, a Schottky); a resistor,
            # jumper, bead or fuse between a converter and a connector's rail joins one rail (antmicro sdi-mipi's
            # U7 -> R40 -> +3V3, whose J7 the brief reads as its source: read as a charge, 1.6 A into J7). A charger
            # IC's output may reach its battery through any series part
            is_charger = (parts.get(uuid_of.get(f.get("ref"))) or {}).get("subtype") == "charger"
            kinds = SERIES if is_charger else CHARGE_PATH
            cands = []
            for ref, pp in sorted(pads.items()):
                if ref in own_parts or (parts.get(uuid_of.get(ref)) or {}).get("kind") not in kinds:
                    continue
                ns = {nt for _, nt, _, _ in pp}
                if r not in ns:
                    continue
                for r2 in sorted(ns - {r} - set(grounds)):
                    b = pl.feeds.get(r2) or {}
                    if b.get("kind") == "external" and b.get("out") and b.get("gnd") and on(ref, r2) and \
                            (parts.get(uuid_of.get(b.get("ref"))) or {}).get("kind") in ("connector", "battery"):
                        cands.append((-len(on(ref, r)), ref, r2))
            if len(cands) != 1:
                if cands:
                    pl.notes.append(f"{r}: {f['ref']} has no load and reaches {len(cands)} external sources through series "
                                    f"parts ({', '.join(c_[1] for c_ in cands)}); which one it charges is not known")
                continue
            _, ser, r2 = cands[0]
            b = pl.feeds[r2]
            typ, lo, hi, src, basis = fo
            p = Param(f"dc:{b['ref']}@{r}", "I_A", typ, lo, hi, "A", src,
                      f"{f['ref']} charges the source on {r2} ({b['ref']}) through {ser}: {basis}")
            pl.params.append(p)
            if ser in conducting:
                # a part the copper model conducts through (a Schottky, a sense resistor, a fuse): the current reaches
                # the source through it in the copper itself
                ld = dict(sup=list(b["out"]))
            else:
                ld = dict(sup=on(ser, r), through=(on(ser, r2), list(b["out"])))
            pl.loads.append(dict(ld, ref=b["ref"], rail=r, gnd=list(b["gnd"]), prior=typ, part_share=1.0,
                                 key=(p.subject, p.name), charge=r2))
            pl.notes.append(f"{r}: no load of its own; {f['ref']} charges the external source {b['ref']} on {r2} "
                            f"through {ser} ({typ:.3g} A, {lo:.3g} .. {hi:.3g}; {src})")
    share = [ex for ex in pl.exports_assumed if not ex.get("from_feed")]
    if share:
        pl.notes.append(f"connector exports the facts do not state, assumed at {EXPORT_SHARE * 100:g} % of their rating: "
                        + ", ".join(f"{ex['ref']}@{ex['rail']} {ex['assumed_A'] * 1e3:.3g} mA" for ex in share[:12])
                        + (f" (+{len(share) - 12} more)" if len(share) > 12 else ""))
    # a cell's rail with no load of its own still carries current when a regulator it feeds (or a split-supply load
    # returning into it) draws: deliver() walks that current back through the cell. Only a rail that nothing draws
    # from, directly or through what it feeds, leaves the cell's DC flow out of the model.
    def drawn(r, seen=()):
        if r in seen:
            return False
        if any(ld["rail"] == r or ld.get("ret") == r for ld in pl.loads):
            return True
        return any(drawn(r2, seen + (r,)) for r2, f2 in pl.feeds.items() if r2 != r and
                   (f2["cell"]["vin"] if f2["kind"] == "cell" else f2.get("rin")) == r and not f2.get("flow_external"))
    for sid,ld in floating.items():
        c=cells[sid]
        vin=c["vin"]
        if vin not in pl.feeds:
            raise ValueError(f"{sid}: unknown floating buck input source on {vin}")
        pl.loads.append(ld)
        pl.feeds[ld["rail"]]=dict(kind="cell",ref=c["ctrl"],cell=c)
        stated=cellid.entry(intent, sid).get("eta") is not None
        pl.notes.append(f"{sid}: differential load at {ld['ref']}, low-side CCM estimate, "
                        f"conversion loss lumped at controller input with "
                        f"{'stated' if stated else 'assumed'} typical eta {c['eta']:g}")
    for r, f in pl.feeds.items():
        if f["kind"] == "cell" and not drawn(r):
            pl.notes.append(f"{r}: fed by {f['cell']['id']}, but nothing draws from it (no load with a ground pad, no "
                            f"regulator fed from it); the cell's DC flow is not modelled")
    pl.dc_pads = {t for ld in pl.loads for t in ld["sup"] + ld["gnd"] + [x for xs in ld.get("through") or () for x in xs]} \
        | {t for sl in pl.self_loads for t in sl["pads"]}
    pl.dc_pads.update(t for ld in pl.loads for pair in ld.get("links", ()) for t in pair)
    for r, f in pl.feeds.items():
        # a cell carries current only when something draws from its rail; the pads only its current uses (an
        # external FET's, an unfed input's entry and return) join the DC terminals only then: a terminal no current
        # uses still changes the copper model (its pad made one equipotential)
        live = f["kind"] != "cell" or drawn(r)
        for k in ("out", "gnd", "inp", "entry") if live else ("out", "inp"):
            pl.dc_pads |= set(f.get(k) or [])
        if f["kind"] == "cell":
            c = f["cell"]
            if live:
                pl.dc_pads.update(_feed_pads(pl, r, pads))
            for ref in (c["ctrl"], c["rect"], *((c.get("ext") or {}).values())):
                if ref:
                    pl.dc_pads |= {f"{ref}.{n}" for n, net, _, _ in pads.get(ref, [])
                                   if net in rails or net in grounds or net in (c["sw"], c.get("sw2"))}
            if live:
                high, low = _fet_leg(c)
                if low:
                    pl.dc_pads.update(on(low, c["sw"]))
                    pl.dc_pads.update(_leg_return(pads, c))
                if high:
                    pl.dc_pads.update(on(high, c["sw"]))
                    pl.dc_pads.update(on(high, r if _top(c) in ("boost", "boost_led") else c["vin"]))
            if _top(c) == "inverting_buck_boost" and c.get("ind"):
                pl.dc_pads |= {f"{c['ind']}.{n}" for n, net, _, _ in pads.get(c["ind"], []) if net in grounds}
    # a transistor that passes a rail on: its on-resistance, for its heat (haslam.excite.heat)
    from .params import fet_on_resistance
    for f in pl.feeds.values():
        q = parts.get(uuid_of.get(f.get("ref"))) or {}
        if f["kind"] == "linear" and q.get("kind") == "transistor":
            f["ron"] = fet_on_resistance(q, intent)
    pl.pads = pads
    pl.grounds = grounds
    pl.volts = {r: volts(r) for r in rails}
    pl.volts.update({n: volts(n) or pl.volts.get(r) for n, r in extra_v.items()})
    _lower_rails(pl, {p["ref"]: p for p in parts.values()}, board, facts, brief, extra_v, _typical(pl, srcs, P), intent)
    _note_limits(pl, _typical(pl, srcs, P))
    _offboard(pl, bd, P, cells, {ref for ref in pads if (parts.get(uuid_of.get(ref)) or {}).get("kind") == "connector"})
    from .series_supply import inspect
    pl.series_limits = inspect(pl, parts, facts, _typical(pl, srcs, P))
    pl.notes.extend(row["note"] for row in pl.series_limits)
    typ = _typical(pl, srcs, P)
    for ld, x in zip(pl.loads, load_currents(pl, typ)):
        if ld.get("guess") and x < typ[ld["key"]] * (1 - 1e-9):
            pl.notes.append(f"{ld['rail']}: its feed cannot deliver the {typ[ld['key']]:.3g} A assumed for {ld['ref']} and its motor "
                            f"beside the other loads; {x:.3g} A is taken; state parts.{ld['ref']}.I_A")
    return pl


def _regulated(pads, brief, texts, inputs=()):
    """The rails a regulator holds whatever else feeds them: a feedback divider senses it, or a regulator's output pin (by its name, else by
    the library's record of the part), or one that makes the rail's stated voltage by its part number, is on it. inputs: {(regulator, net it takes its current from)}: no output, whatever its voltage."""
    from haslam.circuit.roles import regulator_vout
    from haslam.parts import regulator

    def recorded_out(ref, n, volts):
        """Whether every record that the part's text can mean calls pin n its output."""
        says = {((x.get("package") or {}).get("pins") or {}).get(n) for x in regulator.named(texts.get(ref, ""), volts)}
        return bool(says) and all(OUT_PIN.match(f or "") for f in says)
    out = {(s.get("divider") or {}).get("sense_net") for s in brief.get("structures") or [] if s.get("kind") == "victim" and s.get("class") == "feedback"}
    for p in (brief.get("parts") or {}).values():
        if p.get("subtype") not in REGULATORS + ("pmic",) or p.get("subtype") == "load_switch":
            continue
        made = (regulator_vout(texts.get(p["ref"], "").split(" ")[0]) or (None,))[0]
        for n, net, pt, fn in pads.get(p["ref"], []):
            d = (brief.get("nets") or {}).get(net) or {}
            v = d.get("volts") if not d.get("volts_assumed") else None      # (an assumed voltage was drawn from what is on the rail)
            if (p["ref"], net) in inputs or pt == "power_in":
                continue
            if pt == "power_out" or OUT_PIN.match(fn) or made and v and abs(v - made) <= 0.05 * abs(made) and not SUPPLY_PIN.match(fn or "") or \
                    v and not (fn or "").strip("~") and recorded_out(p["ref"], n, abs(v)):
                out.add(net)
    return out - {None}


def _switched(pads, parts, grounds, brief):
    """The nets a switch and an inductor meet on: what a diode takes from one is a converter's output or a clamp, not its source less the drop.
    Those the brief knows, and any net of an inductor and an active pin that no capacitor holds to ground (a converter's output has one).
    A capacitor holds it if the charge that the inductor's ripple moves in a cycle is less than C V: dI / 8f with dI <= V / L f, so C > 1 / (8 L f^2),
    f the switching frequency that a converter of unknown clock is given (receivers.F_SW_PRIOR). One of unknown value, or beside an inductor of
    unknown value (0nH too), is taken to hold it: a snubber across a switch node is small, and the board says so."""
    from haslam.circuit.values import inductance
    from .receivers import F_SW_PRIOR
    coil, active, farads = {}, set(), {}
    value = lambda ref, k: ((parts.get(ref) or {}).get("attrs") or {}).get(k)
    for ref, pp in pads.items():
        kind = (parts.get(ref) or {}).get("kind")
        nets = {net for _, net, _, _ in pp}
        if kind == "capacitor" and nets & set(grounds):
            for net in nets:
                farads[net] = farads.get(net, 0.0) + (value(ref, "farads") or math.inf)
        for _, net, pt, fn in pp:
            if kind == "inductor":
                coil.setdefault(net, []).append(inductance((parts.get(ref) or {}).get("value") or "") or None)
            elif kind == "transistor" and (fn or " ")[0].upper() not in "GB" or kind in ("ic", "module") and pt != "power_in" and not SUPPLY_PIN.match(fn or ""):
                active.add(net)
    held = {net for net, C in farads.items() if net in coil and (None in coil[net] or C > 1 / (8 * min(coil[net]) * F_SW_PRIOR[0] ** 2))}
    return (set((brief.get("summary") or {}).get("switch_nodes") or ()) | (set(coil) & active) - held) - set(grounds)


_AC_NAME = re.compile(r"(^|[\d_V])AC($|[\d_])", re.I)          # 12VAC, 15V_AC, AC_IN: no VACC, no +3V3_ACC


def _dropout(text, volts, amps):
    """The most volts a linear regulator needs above its output at this current, over the library's records that its text can mean
    (haslam.parts.regulator.named), or None where none says."""
    from haslam.parts import regulator
    got = [regulator.dropout_mV(x, amps)[0] for x in regulator.named(text, volts)]
    return max((x / 1e3 for x in got if x is not None), default=None)


def _lower_rails(pl, parts, board, facts, brief, copies, cv, intent):
    """The voltages of rails behind series parts. A diode or a blocking FET takes its drop at the current it carries from everything behind it (what the
    part takes, a regulator after it does not), a fuse, a bead or a shunt passes the lowered voltage on (its own loss is in the copper model).
    The board's voltages (V0) say where that holds: a rail stated above its source has another source; one that the facts state, that a regulator
    holds, or that a diode takes from a switch node keeps its voltage. A rail whose name states less than its source gives (+2V8 behind a diode
    from +3V3) states the diode's drop: the difference is it (the feed's named_drop_V: haslam.excite.heat.params), as far as a diode can drop it.
    A rail of assumed voltage behind a source that lies no lower follows the source, but one derived from the board follows no prior.
    A net of assumed voltage before a fuse, a bead or a shunt has the voltage stated behind it, and what the part drops (series_ohm);
    the net before a diode that feeds it, at least the stated voltage.

    Where a regulator's input would fall below its output and dropout (_dropout, where a record gives it), one of the voltages is wrong. If the source's
    is assumed, it is that one: it is raised to what the regulator and the parts between need, and asked for (pl.volt_params). Where that is not
    possible the note says that the regulator is out of regulation. copies: {the unnamed net before a part: the rail whose voltage it was given}.
    The voltages and the currents are solved together for what draws constant power by pl.volts (a switching regulator, a cell of stated
    efficiency); another cell's input current follows its duty, which is not lowered here."""
    from . import heat as H
    from haslam.circuit.resolve import VOLTS_SELV
    nets = brief.setdefault("nets", {})
    kind = lambda ref: (parts.get(ref) or {}).get("kind")
    text, values = H.part_texts(board, intent)
    fields = {fp.ref: fp.fields for fp in board.footprints}
    V0 = dict(pl.volts)
    link = {r: f for r, f in pl.feeds.items() if f["kind"] == "linear" and not f.get("flow_external") and kind(f["ref"]) in SERIES + ("connector", "net_tie")
            and V0.get(r) and V0.get(f["rin"]) and _sign(pl, r) == _sign(pl, f["rin"])}
    drops = {r for r, f in link.items() if kind(f["ref"]) in ("diode", "transistor")}
    if not link:
        return
    belief = lambda r: str(((nets.get(r) or {}).get("volts_belief") or {}).get("relative_to", ""))
    own = lambda r: (nets.get(r) or {}).get("volts") is not None or isinstance((facts.get(r) or {}).get("V_V"), (int, float))
    stated = {r for r in pl.feeds if isinstance((facts.get(r) or {}).get("V_V"), (int, float))}
    held = stated | _regulated(pl.pads, brief, text, {(f["ref"], f["cell"]["vin"] if f["kind"] == "cell" else f.get("rin")) for f in pl.feeds.values()})
    assumed = lambda r: r not in held and r not in told and (not own(r) or bool((nets.get(r) or {}).get("volts_assumed")))
    sw = _switched(pl.pads, parts, pl.grounds, brief)
    net_at = {f"{ref}.{n}": net for ref, pp in pl.pads.items() for n, net, _, _ in pp}
    fixed = {r for r in link if r in held or r in drops and net_at.get((link[r]["inp"] or [None])[0]) in sw}
    copied_src = {r for r in copies if not own(r)}
    told = {}                                                   # net of assumed voltage: the rail of stated voltage behind the fuse, bead or shunt on it
    follows = {r for r in link if r not in fixed and (r in copied_src or "inherited" in belief(r))}
    depth = {r: len(_chain(pl, r)) for r in pl.feeds}
    order = sorted(link, key=lambda r: (depth[r], r))
    base = {r: abs(v) for r, v in V0.items() if v}
    for r in reversed(order):
        src = link[r]["rin"]
        if not (assumed(src) or src in told):
            continue
        if r not in drops and (r in told or not assumed(r) and (r not in held or r in stated)):
            if src not in told or base[r] > base[src]:
                told[src], base[src] = r, base[r]
        elif r in told:                                         # a diode before it: the input has at least that, as a rail named like its source
            base[src] = max(base[src], base[r])
    if not drops and not told:
        return
    basis = lambda r: ((nets.get(r) or {}).get("volts_assumed") or {}).get("source")
    # a rail whose own voltage was derived from the board says more than a source that has only a prior: it keeps its voltage
    fixed |= {r for r in link if r not in told and assumed(r) and basis(r) not in (None, "prior")
              and link[r]["rin"] not in told and assumed(link[r]["rin"]) and basis(link[r]["rin"]) == "prior"}
    for r in order:
        src = link[r]["rin"]
        if r not in fixed and r not in told and assumed(r) and base[r] <= base[src] * (1 + EPS):
            follows.add(r)
        if r in follows:
            base[r] = base[src]
    top = {r: max(abs(V0[r]), base[r]) if r in told else abs(V0[r]) for r in base}      # no rail that does not follow its source gets more
    above = lambda r: r not in follows and base[r] > base[link[r]["rin"]] * (1 + EPS)
    named = {r for r in drops if r not in fixed and r not in follows and not assumed(r) and kind(link[r]["ref"]) == "diode"
             and base[r] < base[link[r]["rin"]] * (1 - EPS)}
    feeds = {}                                                  # rail: [(what a regulator must make from it, the regulator, for which rail, is it linear)]
    for r2, f in pl.feeds.items():
        buck = f["kind"] == "cell" and _top(f["cell"]) == "buck"
        src = f["cell"]["vin"] if buck else f.get("rin")
        if V0.get(r2) and (buck or f["kind"] == "linear" and r2 not in link) and _sign(pl, r2) == _sign(pl, src):
            feeds.setdefault(src, []).append((abs(V0[r2]), f["ref"], r2, not buck))

    def fall(r, i):
        """(typical, least, most volts, whether they rest on an assumption) that rail r's part drops at i amperes."""
        f = link[r]
        if r not in drops or i <= 0:
            return 0.0, 0.0, 0.0, False
        if kind(f["ref"]) == "diode":
            p = H.forward_drop(f["ref"], intent, text, {f["ref"]: i}, parts[f["ref"]].get("subtype"), fields, values)
            return p.typ, p.lo, p.hi, p.source == "prior"
        R = f.get("ron") or (H.R_ON[1], H.R_ON[0], H.R_ON[2], "prior")
        return i * R[0], i * R[1], i * R[2], R[3] == "prior"

    def solve(falls, up):
        v, took = {r: x + up.get(r, 0.0) for r, x in base.items()}, {}
        for r in order:
            src, V = link[r]["rin"], top[r]
            if r in fixed or above(r):
                v[r] = V
                continue
            if r in named and 0 < v[src] - V <= falls[r][2]:
                v[r], took[r] = V, v[src] - V
                continue
            got = v[src] - falls[r][0]
            v[r] = (got if r in follows else min(V, got)) if got > 0 else V
        return v, took

    def path_of(r):
        """The rails from r to the one whose voltage it follows, that one left out."""
        out = []
        while r in link and r not in fixed and not above(r):
            out.append(r)
            r = link[r]["rin"]
        return out, r
    root = lambda r: path_of(r)[1]

    def ac(r):
        """The AC rail, by its name, whose rectified voltage rail r has, or None."""
        path, q = path_of(r)
        return next((x for x in [*path, q] if _AC_NAME.search(x.rsplit("/", 1)[-1])), None)
    draw = lambda r: sum(a * k for ld, a in zip(pl.loads, load_currents(pl, cv)) for x in (ld["rail"], ld.get("ret")) if x
                         and (k := _up_to(pl, x, r, cv)) is not None)
    for _ in range(len(pl.feeds) + 8):                          # the drops go with the logarithm of the currents: a few rounds
        inj = injections(pl, cv)
        amps = {r: _sign(pl, r) * sum(inj.get(q, 0.0) for q in link[r]["out"]) for r in drops}
        falls = {r: fall(r, amps.get(r, 0.0)) for r in link}
        need = {}                                               # rail: (V its regulators need, dropout or None, what they make, ref, for which rail)
        for r in order:
            if r in feeds and not ac(r) and any(falls[x][0] for x in path_of(r)[0]):
                rows = [(vo + (d or 0.0), d, vo, ref, r2) for vo, ref, r2, linear in feeds[r]
                        for d in [_dropout(text.get(ref, ""), vo, abs(sum(inj.get(q, 0.0) for q in pl.feeds[r2].get("out") or []))) if linear else None]]
                need[r] = max(rows, key=lambda t: t[0])
        for q, r in sorted(told.items(), key=lambda t: -depth.get(t[0], 0)):
            if not any(x in drops for x in path_of(q)[0]):
                top[q] = base[q] = top[r] + (series_ohm(link[r], cv) or 0.0) * draw(r)
        up = {}
        for _ in range(len(link) + 1):
            v, took = solve(falls, up)
            more = {}
            for r, n in need.items():                           # (a rail whose name states its voltage gets no more than that)
                want = n[0] if r in follows else min(n[0], top[r])
                if v[r] < want * (1 - EPS) and assumed(root(r)):
                    more[root(r)] = max(more.get(root(r), 0.0), want - v[r])
            for r in stated & drops:                            # the unnamed net before a rail of stated voltage lies above it by the drop
                src = link[r]["rin"]
                if src in copied_src and assumed(root(src)) and v[src] < (gap := abs(V0[r]) + falls[r][0]) * (1 - EPS):
                    more[root(src)] = max(more.get(root(src), 0.0), gap - v[src])
            if not more:
                break
            for q, d in more.items():
                up[q] = up.get(q, 0.0) + d
        was = pl.volts
        pl.volts = {**V0, **{r: math.copysign(v[r], V0[r]) for r in {*link, *up, *told, *(q for q in base if base[q] != abs(V0[q]))}}}
        if all(abs((pl.volts[r] or 0.0) - (was[r] or 0.0)) <= 1e-6 for r in pl.volts):
            break
    for r, d in took.items():
        link[r]["named_drop_V"] = d
    for q, r in sorted(told.items()):
        if q not in up and abs(v[q] - abs(V0[q])) > EPS * v[q] and not any(x in drops for x in path_of(q)[0]):
            why = f"{top[r]:.4g} V of {r}, which {link[r]['ref']} joins to it" + (f", and the {v[q] - top[r]:.2g} V that it drops" if v[q] - top[r] > 1e-6 else "")
            pl.notes.append(f"{q}: {v[q]:.4g} V, from the {why}; it was assumed {abs(V0[q]):.4g} V")
            _tell(brief, q, pl.volts[q], (v[q], v[q]), "derived", why, False)
    span = {}                                                   # rail: (least, most volts), from its source's and its part's

    def reach(r):
        if r not in span:
            path, q = path_of(r)
            if path:
                src = link[r]["rin"]
                (lo, hi), (_, a, b, _) = reach(src), falls[r]
                a, b = (took[r], took[r]) if r in took else (a, b)
                span[r] = min(max(lo - b, 0.0), v[r]), max(hi - a, v[r])
                if r not in follows:
                    span[r] = span[r][0], max(v[r], min(span[r][1], top[r]))
            else:
                d = nets.get(q) or nets.get(copies.get(q)) or {}
                iv = (d.get("volts_assumed") or {}).get("interval") or (d.get("volts_belief") or {}).get("interval") or [v[q]] * 2
                iv = [v[q]] * 2 if q in told else iv
                lo, hi = sorted(abs(x) for x in iv)
                # a raised one is no less than what is needed; an interval that ends below that is refuted, and the brief's widest end holds
                span[q] = (v[q], hi + up[q] if hi + up[q] > v[q] * (1 + EPS) else max(VOLTS_SELV, v[q])) if q in up else (min(lo, v[q]), max(hi, v[q]))
        return span[r]
    for q in sorted(q for q in base if base[q] != abs(V0[q]) and q not in link and q not in told and q not in up and q not in copied_src):
        r = max((r for r in order if link[r]["rin"] == q), key=lambda r: base[r])
        why = f"no less than the {base[r]:.4g} V stated behind {link[r]['ref']}, whose drop is taken off after it; it was assumed {abs(V0[q]):.4g} V; state nets.{q}.V_V"
        pl.notes.append(f"{q}: {v[q]:.4g} V, {why}")
        _tell(brief, q, pl.volts[q], (v[q], max(v[q], reach(q)[1])), "prior", why, True)
    for q, d in sorted(up.items()):
        for_ = [(r, n) for r, n in need.items() if root(r) == q]
        if not for_:                                            # no question: it follows from the stated voltage behind it
            pl.notes.append(f"{q}: {v[q]:.4g} V, the stated voltage behind it and the {d:.3g} V that the parts between drop")
            continue
        r, n = max(for_, key=lambda t: (t[1][0] - v[t[0]], t[1][0], t[0]))
        lost = v[q] - v[r]
        needs = f"what {n[3]} needs to make {n[2]:.4g} V ({n[4]})" + (f" and its dropout of {n[1]:.3g} V" if n[1] is not None else ", its dropout not known")
        short = v[r] < n[0] * (1 - EPS)                         # (the rail's own voltage ends the raise)
        why = (f"assumed {base[q]:.4g} V, raised to " + (f"the {v[r]:.4g} V of {r}, which is less than " if short else "") + needs
               + f", behind parts that drop {lost:.3g} V; state nets.{q}.V_V")
        pl.volt_params.append(Param(f"dc:{q}", "V_V", v[q], *reach(q), "V", "prior", why))
        pl.notes.append(f"{q}: {v[q]:.4g} V, {why}")
        _tell(brief, q, pl.volts[q], reach(q), "prior", why, True)
    for r in order:
        path, q = path_of(r)
        path = [x for x in path if falls[x][0]]
        if not path:
            continue
        guess = [link[x]["ref"] for x in path if falls[x][3] and x not in took]
        parts_ = ", ".join("%s, which drops %.3g V at %.3g A%s" % (link[x]["ref"], took.get(x, falls[x][0]), amps[x], f" (the name of {x} says so)" if x in took else "")
                           for x in path)
        why = (f"behind {parts_}"
               + (f"; ASSUMED: the drop of {', '.join(guess)} is no recorded value" if guess else "")
               + (f"; ASSUMED: the voltage of {q}" + (f", taken as {copies[q]}'s" if q in copied_src else "") if assumed(q) else ""))
        if abs(v[r] - abs(V0[r])) > EPS * v[r]:
            pl.notes.append(f"{r}: {pl.volts[r]:.4g} V {why}")
            _tell(brief, r, pl.volts[r], reach(r), "derived", why, bool(guess) or assumed(q))
        if r in named and r not in took:
            pl.notes.append(f"{r}: its name states {abs(V0[r]):.4g} V, which {link[r]['ref']} alone does not make of {v[link[r]['rin']]:.4g} V ({link[r]['rin']}); "
                            f"state nets.{r}.V_V or its source")
        if r in feeds and ac(r):
            pl.notes.append(f"{r}: {ac(r)} is an AC rail by its name: what its rectified voltage is, and whether {feeds[r][0][1]} is in regulation, is not worked out")
        if r in need and v[r] < need[r][0] * (1 - EPS):
            n = need[r]
            pl.notes.append(f"{r}: {v[r]:.4g} V is below the {n[0]:.4g} V that {n[3]} needs to make {n[2]:.4g} V ({n[4]})"
                            + (f" with its dropout of {n[1]:.3g} V" if n[1] is not None else "") + f": out of regulation (check {q}'s voltage and the drop)")


def _tell(brief, net, volts, interval, source, basis, assumed):
    """Put a voltage the DC plan found into the brief beside the board's (nets.<net>.volts_dc), and among its assumptions where it rests on one."""
    d = brief["nets"].setdefault(net, {})
    d["volts_dc"] = dict(volts=round(volts, 4), basis=basis, assumed=assumed)
    brief["assumptions"] = [a for a in brief.get("assumptions") or [] if not (a.get("subject") == net and a.get("what") in ("volts", "volts_dc"))]
    if assumed:
        brief["assumptions"] += [dict(subject=net, what="volts_dc", value=round(volts, 4), unit="V", interval=[round(x, 4) for x in interval],
                                            source=source, basis=basis, fact=f"nets.{net}.V_V", fixed_default=False)]


def _typical(pl, srcs, P):
    """{key: typical} of the plan's own parameters plus each cell source's {param: typical}: one corner for _ratio."""
    cv = {(p.subject, p.name): p.typ for p in pl.params}
    for s_ in srcs:
        if s_.kind == "cell":
            cv[s_.name] = {k: getattr(v, "typ", v) for k, v in (P.get(s_.name) or {}).items()}
    return cv


def _up_to(pl, r0, r, cv):
    """Rail r's current per ampere drawn from rail r0 (r0 on r's chain, or r itself), at corner cv; None when r0 is
    not fed from r."""
    k = 1.0
    for x in _chain(pl, r0):
        if x == r:
            return k
        k *= _ratio(pl, x, cv)
    return None


def charge_loads(pl, cv, charge_current, export_load, cells):
    """The cell on a charger's battery pin takes the charge current, less what the rail's other loads take of it (they and
    the cell share one output). cells: {rail: [(ref, kind)]} of the batteries and connectors on such a rail; the cell is
    its battery, else its connector that no fact states a current of. Several share the current, batteries alike and
    connectors by their rating (as the exports of a feed do in plan), each with the whole of it as its top: which of them is
    the cell is not known, what the charger gives is."""
    params = {(p.subject, p.name): p for p in pl.params}
    for r, on in sorted(cells.items()):
        ref = pl.feeds[r]["ref"]
        cur = charge_current(ref)
        at = {ld["ref"]: ld for ld in pl.loads if ld["rail"] == r}
        free = [(c, kind) for c, kind in on if c not in at or params[at[c]["key"]].source == "prior"]
        have = [c for c, kind in free if kind == "battery"] or ([c for c, _ in free] if not any(k == "battery" for _, k in on) else [])
        if cur is None or not have:
            continue
        typ, lo, hi, src, basis = cur
        rest = sum(cv.get(ld["key"], 0.0) * k for ld in pl.loads if ld.get("key") and not (ld["ref"] in have and ld["rail"] == r)
                   and (k := _up_to(pl, ld["rail"], r, cv)) is not None)
        if typ <= rest:
            pl.notes.append(f"{r}: {ref}'s charge current of {typ:.3g} A is all taken by the rail's loads ({rest:.3g} A)")
            continue
        to = {c: ld for c in have if (ld := at.get(c) or export_load(c, r))}
        exs = {ex["ref"]: ex for ex in pl.exports_assumed if ex["rail"] == r}
        weight = {c: exs[c]["rating_A"] if c in exs else 1.0 for c in to}
        for c, ld in to.items():
            k = weight[c] / sum(weight.values())
            what = src if len(to) == 1 else "prior"
            p = Param(f"dc:{c}@{r}", "I_A", (typ - rest) * k, min(lo, typ - rest) * k, hi, "A", what,
                      f"{ref} charges the cell at {c}: {basis}" + (f", less the {rest:.3g} A of the rail's loads" if rest else "")
                      + (f"; {k:.0%} of it, the cell may be at any of {', '.join(to)}" if k < 1 else ""))
            if ld.get("key") in params:
                pl.params[pl.params.index(params[ld["key"]])] = p
            else:
                pl.params.append(p)
            ld.update(key=(p.subject, p.name), prior=p.typ, part_share=1.0)
            if c in exs and what == "prior":            # still a question to the author: the circuit does not tell it
                exs[c].update(assumed_A=p.typ, lo_A=p.lo, hi_A=p.hi, from_feed=ref)
            elif c in exs:
                pl.exports_assumed.remove(exs[c])
        if to:
            pl.notes.append(f"{r}: {ref} charges the cell at {' or '.join(to)} with {typ - rest:.3g} A ({basis})")


def default_loads(pl, srcs, P, export_load):
    """Give each converter cell's output the stage's operating load (the cell source's meta default_load,
    haslam.excite.loads.stage_default) where no load on its rail, or below it, is stated by the facts:
    - power role: its power connector exports the load (its existing export, else a new one, export_load);
    - onboard role: the unstated loads on the rail and on the rails it feeds are scaled together so that the rail
      delivers it at the typical point (their relative currents stay their own priors'; a motor's guessed current is what they
      leave of it). A downstream cell's load and a current from a data sheet count as given; a stage whose rail nothing
      draws from stays idle.
    Records pl.assumed_loads (one per stage, with the loads it set) and notes; drops the connector-export assumption
    of an export it now sets."""
    pl.assumed_loads = []
    by = {s_.name: s_ for s_ in srcs}
    cells = [(r, f) for r, f in pl.feeds.items() if f["kind"] == "cell" and
             (by.get(f["cell"]["src"]) is not None and (by[f["cell"]["src"]].meta or {}).get("default_load"))]
    if not cells:
        return
    cv = _typical(pl, srcs, P)
    params = {(p.subject, p.name): p for p in pl.params}
    # A directly grounded resistor draws V/R even if the stage has spare capacity, and a part whose data sheet gives its
    # supply current draws that: only class guesses share an assumed stage load.
    done = {ld["key"] for ld in pl.loads if ld.get("key") and
            (ld.get("fixed_resistance") or params[ld["key"]].source == "part_table")}
    for r, f in sorted(cells, key=lambda x: (-len(_chain(pl, x[0])), x[0])):
        meta = by[f["cell"]["src"]].meta
        d0 = meta["default_load"]           # a duty nobody knows (rails without, or with contradicting, voltages) restates nothing
        d = d0 if meta.get("duty_unknown") else LD.at_duty(d0, _cell_vals(f["cell"], cv)[1])
        typ, lo, hi = d["I_out"]
        if f.get("I_assumed_max") and d is not d0:
            f["I_assumed_max"] *= d["R_hi"] / d0["R_hi"]
            f["rating_basis"] = str(d["R_basis"])
        sub = [ld for ld in pl.loads if ld.get("key") and _up_to(pl, ld["rail"], r, cv) is not None]
        stated = sorted({ld["ref"] for ld in sub if params[ld["key"]].source == "intent"})
        if stated and d["source"] != "intent":
            pl.notes.append(f"{r}: {f['cell']['id']}'s load is its loads' (the facts state {', '.join(stated)}); "
                            f"no default load assumed")
            continue
        rec = dict(d, loads=[])
        if d["role"] == "power" and d["connectors"]:
            c = d["connectors"][0]
            ld = next((x for x in pl.loads if x["ref"] == c and x["rail"] == r), None) or export_load(c, r)
            if ld is None:
                pl.notes.append(f"{r}: {c} has no supply or return pad for {f['cell']['id']}'s default load; not assumed")
                continue
            p = Param(f"dc:{c}@{r}", "I_A", typ, lo, hi, "A", d["source"],
                      f"{'stated rail current' if d['source'] == 'intent' else 'assumed stage load'} through {c}: "
                      f"{d['basis']}; state {d['field']} or parts.{c}.I_A_by_rail.{r}")
            if ld.get("key") in params:
                pl.params[pl.params.index(params[ld["key"]])] = p
            else:
                pl.params.append(p)
            ld["key"] = (p.subject, p.name)
            ld["part_share"] = 1.0
            ld["by_rail"] = True
            params[ld["key"]] = p
            done.add(ld["key"])
            rec["loads"].append(dict(ref=c, rail=r, A=typ))
        else:
            given = sum(cv.get(ld["key"], 0.0) * _up_to(pl, ld["rail"], r, cv) for ld in sub if ld["key"] in done)
            free = [ld for ld in sub if ld["key"] not in done and params[ld["key"]].source != "intent"]
            F = sum(params[ld["key"]].typ * _up_to(pl, ld["rail"], r, cv) for ld in free)
            if (not free or F <= 0) and given > 0:
                pl.notes.append(f"{r}: {f['cell']['id']}'s load is its loads' own {given:.3g} A, all known; no default load assumed")
                continue
            if not free or F <= 0:
                pl.notes.append(f"{r}: nothing on it draws {f['cell']['id']}'s default load; the stage idles")
                continue
            rest = typ - given
            if rest <= 0:
                pl.notes.append(f"{r}: the stages below {f['cell']['id']} already draw {given:.3g} A, its default "
                                f"{typ:.3g} A or more; its other loads keep their own currents")
                continue
            # a motor's current by guess takes what the other loads leave of the stage's, and at most itself; the others fill the rest
            G = sum(params[ld["key"]].typ * ld.get("guess", 0.0) * _up_to(pl, ld["rail"], r, cv) for ld in free)
            m = min(1.0, max(0.0, rest - (F - G)) / G) if G > 0 and F > G else rest / F
            k0 = (rest - m * G) / (F - G) if F > G else rest / F
            if G > 0 and m < 1.0:
                pl.notes.append(f"{r}: {f['cell']['id']}'s {typ:.3g} A leaves {m * G:.3g} A of the {G:.3g} A assumed for the motor of "
                                f"{', '.join(sorted({ld['ref'] for ld in free if ld.get('guess')}))}; state parts.<ref>.I_A")
            for ld in free:
                q = params[ld["key"]]
                g = ld.get("guess", 0.0)
                k = g * m + (1.0 - g) * k0
                if g and "own_share" in ld and k > 0:
                    ld.update(own_share=(1.0 - g) * k0 / k, guess=g * m / k)
                p = Param(q.subject, q.name, q.typ * k, q.lo * k, q.hi * k, q.unit,
                          d["source"] if d["source"] == "intent" else "prior",
                          f"{q.typ * k * 1e3:.3g} mA: its share ({q.basis[:60]}) of {f['cell']['id']}'s "
                          f"{'stated' if d['source'] == 'intent' else 'assumed'} load {typ:.3g} A: {d['basis']}")
                pl.params[pl.params.index(q)] = p
                params[ld["key"]] = p
                done.add(ld["key"])
                rec["loads"].append(dict(ref=ld["ref"], rail=ld["rail"], A=p.typ))
        pl.assumed_loads.append(rec)
        # an export the stage's load now sets is no 1 %-of-rating assumption any more (its question is the stage's)
        pl.exports_assumed = [x for x in pl.exports_assumed if x["key"] not in done]
        if d["source"] != "intent":
            pl.notes.append(f"{r}: {f['cell']['id']} at an assumed load {typ:.3g} A = {d['basis']} (state {d['field']})")


def assumed_load_questions(pl):
    """{(subject, name): fields} of each stage the plan assumed a load for: the push-back to the design LLM
    (haslam.excite.evaluate adds them to `questions`, haslam.intent status lists them first)."""
    out = {}
    for ld in getattr(pl, "loads", ()):
        if "stress_limit_A" in ld:
            ref = ld["ref"]
            out[ld["key"]] = dict(kind="series_current", field=f"parts.{ref}.I_A",
                                  ask=f"What operating current does {ref} draw in amperes? "
                                      "The stress envelope uses the resistor-limited current range. "
                                      "Its reference point maximizes residual load heat.")
    for a in getattr(pl, "assumed_loads", None) or []:
        if a.get("source") != "prior":
            continue
        out[(a["cell"], "I_A")] = dict(
            kind="assumed_load", cell=a["cell"], rail=a["rail"], role=a["role"], role_basis=a["role_basis"],
            assumed_A=round(a["I_out"][0], 4), band_A=[round(a["I_out"][1], 4), round(a["I_out"][2], 4)],
            fraction=a["fraction"], rating_A=round(a["R"], 4), rating_from=a["R_basis"], ratings=a["ratings"],
            basis=a["basis"], field=a["field"], also=a["also"], loads=a["loads"], priority="high", ask=a["ask"])
    return out


def _pieces(pads, elems):
    """{pad token: piece}: the nets joined by the parts that conduct at DC (DC_KINDS), each net taken as one
    piece of copper (whether its copper is whole is the field solve's question), named by their first net."""
    net_at = {f"{ref}.{n}": net for ref, pp in pads.items() for n, net, _, _ in pp}
    par = {}

    def root(x):
        while par.get(x, x) != x:
            x = par[x]
        return x
    for e in elems:
        if e.kind in DC_KINDS and net_at.get(e.pa) and net_at.get(e.pb):
            a, b = sorted((root(net_at[e.pa]), root(net_at[e.pb])))
            if a != b:
                par[b] = a
    return {t: root(net) for t, net in net_at.items()}


def _offboard(pl, bd, P, cells, connectors):
    """Ground pieces joined outside the board's copper. A board whose grounds are separate nets with no part between
    them that conducts at DC (GND, AGND and RELAY_GND each on its own connectors, joined by the cables), or a module
    whose ground pins sit on two ground nets (a Nucleo's GND and its CN10 GND, joined inside it), sends a load's return
    into a piece where its source's ground is not: in the copper that current has no way out, and the DC band was void
    on a board KiCad finds fully connected. Where the plan's flow balances over the whole board but not per piece (at
    the typical point or with any one parameter at its other end), and every unbalanced piece has a way out, the current between the pieces is
    taken through it (pl.offboard; injections() moves each piece's excess there): the ground pads of a part whose
    ground pads sit in several pieces (joined inside it), else the piece's connector ground pads (joined off the board).
    Anything else that does not balance is left unbalanced, for imbalance() to report."""
    pl.piece = _pieces(pl.pads, bd.circuit.elems)
    cv0 = {c["src"]: {k: p.typ for k, p in (P.get(c["src"]) or {}).items()} for c in cells.values()}
    cv0.update({(p.subject, p.name): p.typ for p in pl.params})
    # which pieces are joined off the board is decided over the corners, not at the typical point alone: a load
    # across two rails (duanestorey's J9 on DC_POS and DC_NEG, returning through AGND_INT) leaves its ground piece
    # balanced at the typical point, where its two rails' currents are equal, but every corner that samples them
    # apart sends their difference into that piece, and those corners failed KCL. Each piece's balance moves with
    # each parameter on its own, so the typical point plus one point per parameter at its other end finds every
    # piece some corner can unbalance (injections() then moves each corner's own excess off the board)
    probes = [cv0]
    for p in pl.params:
        alt = p.hi if p.hi != p.typ else p.lo
        if alt != p.typ:
            probes.append({**cv0, (p.subject, p.name): alt})
    off = set()
    for cv in probes:
        inj = injections(pl, cv)
        big = max((abs(a) for a in inj.values()), default=0.0)
        if big == 0:
            continue
        bal = {}
        for t, a in inj.items():
            bal[pl.piece.get(t)] = bal.get(pl.piece.get(t), 0.0) + a
        if abs(sum(bal.values())) > EPS * big:
            return
        off |= {r for r, b in bal.items() if abs(b) > EPS * big}
    off = sorted(off)
    if not off:
        return
    gp = {}
    for ref in sorted(pl.pads):
        returns = set(_path_pads(pl.pads, ref, pl.grounds, "ground"))
        gp[ref] = [(f"{ref}.{n}", net) for n, net, _, _ in pl.pads[ref] if f"{ref}.{n}" in returns]
    inside = {ref: g for ref, g in gp.items() if ref not in connectors and len({pl.piece[t] for t, _ in g}) > 1}
    pads, how = {}, {}
    for r in off:
        ins = sorted({t for g in inside.values() for t, _ in g if pl.piece[t] == r})
        con = sorted({t for ref in connectors for t, _ in gp.get(ref, []) if pl.piece[t] == r})
        pads[r], how[r] = (ins, "inside " + ", ".join(sorted({t.rsplit(".", 1)[0] for t in ins}))) if ins else (con, "off the board")
    if not all(pads.values()):
        return
    pl.offboard = pads
    pl.dc_pads |= {t for ts in pads.values() for t in ts}
    net_at = {t: n for g in gp.values() for t, n in g}
    nets = sorted({net_at[t] for ts in pads.values() for t in ts})
    where = "; ".join(f"{'/'.join(sorted({net_at[t] for t in pads[r]}))} {how[r]} at {', '.join(pads[r][:3])}"
                      f"{', ...' if len(pads[r]) > 3 else ''}" for r in off)
    pl.notes.append(f"grounds {', '.join(nets)} are separate pieces of copper on the board (no part that conducts at DC "
                    f"joins them) and are joined outside it: the current between them is taken through their ground "
                    f"pads ({where})")


def _source_stated(feed, net):
    """Whether the board says what feeds a rail: a part that converts or passes current to it, or a source the brief is
    sure of, not a connector on it that may as well be an export."""
    src = (net or {}).get("source") or {}
    return feed["kind"] != "external" or (src.get("kind") not in (None, "unknown") and "undecided" not in src.get("note", ""))


def _add(inj, toks, a):
    if not toks or a == 0:
        return
    for t in toks:
        inj[t] = inj.get(t, 0.0) + a / len(toks)


def _cell_vals(c, cv):
    v = cv.get(c["src"]) or {}
    return v.get("I_A", 1.0), min(max(v.get("D", 0.5), 0.02), 0.98)


def _chain(pl, r):
    """The rails from r up to the board's input (r first)."""
    out = []
    while r is not None and r not in out and r in pl.feeds:
        out.append(r)
        f = pl.feeds[r]
        if f.get("flow_external"):      # it passes nothing to its input rail (injections): its loads are not that rail's
            break
        r = f["cell"]["vin"] if f["kind"] == "cell" else f.get("rin")
    return out


def _cell_cap(pl, r, cv):
    """The most output current rail r's cell delivers at corner cv: its stage's rating where its load is assumed (the
    assumption's top is no limit, and scaled down loads that drew more), else its inductor current range's top
    (the ledger's I_A interval) through its topology; None without one."""
    f = pl.feeds[r]
    if f.get("I_assumed_max"):
        return min(f["I_assumed_max"], f.get("I_out_max") or f["I_assumed_max"])
    IL = f.get("I_hi")
    if f["kind"] != "cell" or not IL:
        return None
    c = f["cell"]
    if c["cls"] == "buckboost":       # I_L is the output current bucking, the input current boosting
        out = IL / max(1.0, _ratio(pl, r, cv))
    else:
        out = CV.output_from_inductor(_top(c), IL, _cell_vals(c, cv)[1])
    return min(out, f.get("I_out_max") or out)            # never above what its controller's record rates


def cell_topology(st, nets):
    """A brief cell's topology (haslam.physics.converter.topology_of) from its rails' signed voltages in the brief's
    nets: a buck-class cell between rails of opposite signs inverts (its output is I_L (1 - D), not I_L)."""
    def sv(n):
        v = (nets.get(n) or {}).get("volts") if n else None
        return float(v) if isinstance(v, (int, float)) and v else None
    vin = sv(st.get("vin") if st.get("class") == "boost" else st.get("rail"))
    vout = sv(st.get("rail") if st.get("class") == "boost" else st.get("vout"))
    return CV.topology_of(st["class"], st, vout, vin)[0] or st["class"]


def _stated(pl):
    """Of each load, whether the facts state its current (a floating output's always is: _floating_load)."""
    keys = {(p.subject, p.name) for p in getattr(pl, "params", None) or [] if p.source == "intent"}
    return [bool(ld.get("floating_src")) or ld["key"] in keys for ld in pl.loads]


def _own(pl, cv):
    """Each load's own current parameter at corner cv; a floating output's is its cell's current."""
    out = []
    for ld in pl.loads:
        if ld.get("floating_src"):
            v = cv[ld["floating_src"]]
            out.append(v["I_A"] if "I_A" in v else v["I"])
        else:
            out.append(cv.get(ld["key"], 0.0))
    return out


def _rail_totals(pl, cv, xs):
    """{rail: A} the loads draw through each rail at corner cv, xs their currents, through the chain's conversion ratios."""
    tot = {}
    for ld, x in zip(pl.loads, xs):
        for r0 in [ld["rail"]] + ([ld["ret"]] if ld.get("ret") else []):
            a = x
            for r in _chain(pl, r0):
                tot[r] = tot.get(r, 0.0) + a
                a *= _ratio(pl, r, cv)
    return tot


def series_ohm(f, cv):
    """The resistance (ohm) of the parts of the circuit side by side between feed f's input and its rail, at corner cv: a part's own where
    the corner has one (haslam.excite.heat: heat:<ref> R_on_ohm), else the circuit's. None for any other feed."""
    return 1 / sum(1 / max(cv.get((f"heat:{q}", "R_on_ohm"), R), 1e-6) for q, R in f["ohms"].items()) if f.get("ohms") else None


def _passes(pl, r, cv):
    """The most current (A) an assumed load may draw through the series part that feeds rail r: V_in / 2R, at which a load
    behind a resistance takes the most power it can take there. Above it a larger current gives the load less; at V_in / R
    nothing is left for it. None for any other feed."""
    f = pl.feeds[r]
    v = (getattr(pl, "volts", None) or {}).get(f.get("rin"))
    return abs(v) / (2 * series_ohm(f, cv)) if f.get("ohms") and v else None


def _note_limits(pl, cv):
    """Say where the loads and what a feed can deliver contradict each other, and what was done about it."""
    xs = _own(pl, cv)
    said, every = _rail_totals(pl, cv, [x * k for x, k in zip(xs, _stated(pl))]), _rail_totals(pl, cv, xs)
    for r, a in sorted(every.items()):
        f, s = pl.feeds[r], said.get(r, 0.0)
        R, P = f.get("rating") or _cell_cap(pl, r, cv), _passes(pl, r, cv)
        more = ", and the assumed ones get nothing" if a > s * (1 + EPS) else ""
        kept = "; the loads it does not state keep their assumed current" if a > s * (1 + EPS) else ""
        if f.get("rating_assumed") and R and s > R * (1 + EPS):
            pl.notes.append(f"{r}: the loads the facts state draw {s:.3g} A; {f['ref']} {'is rated' if f.get('rated') else 'was assumed'} to deliver at most {R:.3g} A "
                            f"({f.get('rating_basis')}): the stated loads stand and that limit is dropped{kept}; check that {f['ref']} "
                            f"carries them")
        if P and s > 2 * P * (1 + EPS) or P and a > max(P, s) * (1 + EPS):
            ohm = series_ohm(f, cv)
            v, by = abs(pl.volts[f["rin"]]), f"{f['ref']} ({ohm:.4g} ohm) from {f['rin']}'s"
            pl.notes.append(f"{r}: the loads the facts state draw {s:.3g} A, a drop of {s * ohm:.3g} V across {by} {v:g} V: they "
                            f"contradict each other; the stated loads stand{more}. Check the current, {f['ref']}'s value and what feeds {r}"
                            if s > 2 * P * (1 + EPS) else
                            f"{r}: a load behind {by} {v:g} V takes the most power at {P:.3g} A (half the voltage); the loads that are "
                            f"assumed on it, {a - s:.3g} A, are cut to {max(P - s, 0.0):.3g} A. State them (parts.<ref>.I_A)")


def load_currents(pl, cv):
    """Each load's current at one corner: its own parameter, scaled down where a rail on its chain would
    carry more than its feed delivers (a source's rating, a cell's top operating current: it current-limits).

    A rating that is only assumed (the feed's `rating_assumed`) cuts the assumed loads to what the stated ones leave of it.
    Stated loads above it refute it: the part evidently delivers more than was assumed, and a consumer on the board is
    better evidence than a class value, so it cuts nothing (_note_limits says so).
    Behind a series part no load is assumed to draw more than the current of its greatest power (_passes): the assumed
    loads get what the stated ones leave of it, nothing where those exceed it.
    A motor's current that no record or fact states (a load's guess, a share of it) gives way first, to what the other loads
    leave of any of these limits: a guess makes no other part look cooler."""
    stated, xs = _stated(pl), _own(pl, cv)
    chains = [_chain(pl, ld["rail"]) + (_chain(pl, ld["ret"]) if ld.get("ret") else []) for ld in pl.loads]
    tot = _rail_totals(pl, cv, xs)
    said = _rail_totals(pl, cv, [x * k for x, k in zip(xs, stated)])
    motor = [x * ld.get("guess", 0.0) for ld, x in zip(pl.loads, xs)]
    if any(motor):
        left = {}
        for r, g in _rail_totals(pl, cv, motor).items():
            R, P = pl.feeds[r].get("rating") or _cell_cap(pl, r, cv), _passes(pl, r, cv)
            if R and pl.feeds[r].get("rating_assumed") and said.get(r, 0.0) >= R:
                R = None                        # refuted by the stated loads
            most = min((x for x in (R, P) if x), default=None)
            if g > 0 and most and tot[r] > most:
                left[r] = max(0.0, most - (tot[r] - g)) / g
        xs = [x - m * (1.0 - min((left[r] for r in ch if r in left), default=1.0)) for x, m, ch in zip(xs, motor, chains)]
        tot = _rail_totals(pl, cv, xs)
    share = {}                  # {rail: (stated loads' factor, assumed loads' factor)}
    for r, a in tot.items():
        R, P, s = pl.feeds[r].get("rating") or _cell_cap(pl, r, cv), _passes(pl, r, cv), said.get(r, 0.0)
        ks = ka = 1.0
        if R and a > R:
            if not pl.feeds[r].get("rating_assumed"):
                ks = ka = R / a
            elif s < R:
                ka = (R - s) / (a - s)
        if P and a > P and a > s:
            ka = min(ka, max(P - s, 0.0) / (a - s))
        share[r] = (ks, ka)
    out = []
    for rails, x, k in zip(chains, xs, stated):
        out.append(x * min((share[r][not k] for r in rails if r in share), default=1.0))
    return out


def load_volts(pl, ld):
    """The voltage magnitude across a load: its rail's, or a split-supply load's span between its two rails. Every
    rail has a voltage (the brief's, haslam.circuit.resolve)."""
    if "differential_V" in ld:
        return ld["differential_V"]
    return rail_mag(pl, ld["rail"]) + (rail_mag(pl, ld["ret"]) if ld.get("ret") else 0.0)


def left_volts(pl, cv, drop=None):
    """{rail: V} of the rails with a linear feed: what the drops on the way leave of the feed's input rail at this corner's loads,
    no more than the rail's own voltage magnitude. Rails on both sides of a series part are named alike, and its loads were
    booked at the full voltage beside the part's loss: more power than the source delivers. Where the rail's own voltage is
    above its input's, one of the two is a wrong guess (a +12V fed from VBUS, assumed 5 V): the drops then come off the
    rail's own. A regulator holds its output until its input falls below it, so a drop ahead of it comes off its own loss.
    drop: f(feed, A), the drop (V) of a feed without a resistance in the circuit (haslam.excite.heat: a diode, a switch); 0
    for a regulator."""
    tot = _rail_totals(pl, cv, load_currents(pl, cv))
    out = {}

    def at(r):
        f = pl.feeds.get(r) or {}
        if f.get("kind") == "linear" and pl.volts.get(f["rin"]) and pl.volts.get(r) and r not in out:
            own, full, I = rail_mag(pl, r), rail_mag(pl, f["rin"]), tot.get(r, 0.0)
            out[r] = own                        # (a cycle of feeds ends here)
            lost = full - at(f["rin"]) + (I * series_ohm(f, cv) if f.get("ohms") else drop(f, I) if drop else 0.0)
            out[r] = min(own, max(max(own, full) - lost, 0.0))
        return out[r] if r in out else rail_mag(pl, r)
    for r in pl.feeds:
        if pl.volts.get(r):
            at(r)
    return out


def rail_mag(pl, r):
    """Rail r's voltage magnitude, which the brief guarantees (haslam.circuit.resolve)."""
    v = pl.volts.get(r)
    if v is None:
        from haslam.circuit.resolve import MissingValue
        raise MissingValue(f"DC plan: no volts for rail {r} in the brief (a brief bug)")
    return abs(v)


def _mag(pl, r, default=1.0):
    """Rail r's voltage magnitude (pl.volts carries the sign), `default` when unknown."""
    v = pl.volts.get(r)
    return abs(v) if v else default


def _sign(pl, r):
    """+1 for a rail above ground (or of unknown voltage), -1 for one below it."""
    v = (getattr(pl, "volts", None) or {}).get(r)
    return -1.0 if v is not None and v < 0 else 1.0


def _vratio(pl, r, rin):
    """|V_out| / |V_in| of a converter between rails rin and r; 1 when either voltage is unknown (the power
    balance then gives the input 1 / eta of the output, as an unknown pair does: read as 1 V, an unknown rail made
    12 V -> unknown draw 0.098 A per ampere and unknown -> 5 V draw 5.9 A)."""
    vo, vi = _mag(pl, r, None), _mag(pl, rin, None)
    return vo / vi if vo and vi else 1.0


def _ratio(pl, r, cv):
    """Input current per output current of rail r's feed (magnitudes)."""
    f = pl.feeds[r]
    if f["kind"] == "switching":
        return _vratio(pl, r, f["rin"]) / cv.get((f["eta"].subject, "eta"), ETA[1])
    if f["kind"] == "cell":
        c = f["cell"]
        vo, vi = _mag(pl, r, None), _mag(pl, c["vin"], None)          # magnitudes: P_in = P_out / eta either sign
        eta = cv.get((f["eta"].subject, "eta"), f["eta"].typ) if f.get("eta") else None
        if eta and vo and vi:
            return vo / (eta * vi)              # the facts' efficiency: P_in = P_out / eta
        if c["cls"] == "buckboost":             # one converter of two legs: the power balance at its class eta
            return (vo / vi if vo and vi else 1.0) / c.get("eta", 1.0)
        _, D = _cell_vals(c, cv)
        return _cell_in(c, 1.0, D)
    return 1.0


def _top(c):
    return c.get("top") or c["cls"]


def _fet_leg(c):
    """Discrete power devices, even when the gate driver also has a SW pin.

    Structures reports the IC itself for integrated switches, and the catch
    diode as a buck's low side. Diodes already conduct in the DC network.
    """
    if _top(c) not in ("buck", "boost", "boost_led") or c.get("ext"):
        return None, None
    def device(role):
        ref = c.get(role)
        return ref if ref not in (c.get("ctrl"), c.get("rect")) else None
    return device("high"), device("low")


def _leg_return(pads, c):
    low = _fet_leg(c)[1]
    return _fet_source(pads, low, c["sw"]) if low else []


def _cell_in(c, x, D):
    """A cell's input current delivering x (magnitudes; haslam.physics.converter): a boost's its inductor current
    x / (1 - D), D = 1 - V_in eta / V_out holding its losses; an inverting stage's D I_L, I_L = x / (1 - D), its
    D = |V_out| / (V_in eta + |V_out|) holding them too (TI SLVA721); a buck's from the power balance, D x / eta
    (D = V_out / V_in), at most x: its input conducts only while the high side does, so near dropout the class
    efficiency c["eta"] cannot hold (a stated one that asks for more fails the plan, injections)."""
    top = _top(c)
    IL = CV.inductor_from_output(top, x, D)
    if top in CV._SHARED:           # their D holds eta (a SEPIC's and Cuk's too: dividing again counted it twice)
        return CV.input_from_inductor(top, IL, D)
    xin = CV.input_from_inductor(top, IL, D) / c.get("eta", 1.0)
    return min(xin, x) if top == "buck" else xin


def injections(pl, cv, lost=None):
    """{pad: A} of the DC power flow at one corner, positive into the copper. cv: {source name: {param: value}} for
    the cells' corners plus {(subject, name): value} for the DC band's own parameters.

    Currents carry their rails' signs: a load on a rail below ground (-12 V) takes its current from its ground pad
    and returns it into the rail (its supply pad injects +I), and every feed of that rail takes it back out. A
    feed between rails of one sign is the mirror image of its positive form; an inverting one (input above ground,
    output below) draws its input current at its input pins, takes its output current back at its reference pins
    on the negative rail, and sends both out of its switch pin through the inductor to ground. Every piece of the
    DC circuit then balances exactly (imbalance(); nothing absorbs an error). lost: a list that gets
    (what, amperes) for every current the plan had no pad for (a silent drop before).

    A feed through a series part of the copper model (the feed's `conducts`) gets no injection at the part's pads: the part
    carries the current itself. Where its input net has no feed the current enters the board at its input pad, not at its
    output. For a balance net by net: element_terminals."""
    inj = {}
    pads = pl.pads

    def on(ref, net):
        return [f"{ref}.{n}" for n, nt, _, _ in pads.get(ref, []) if nt == net]

    def gnd(ref):
        return _path_pads(pads, ref, pl.grounds, "ground")

    def add(toks, a, what):
        if a and not toks and lost is not None:
            lost.append((what, a))
        _add(inj, toks, a)

    def take_in(f, c, s_in, depth):
        """A cell's input current s_in (signed), from its input rail's feed, or, where that rail has no feed
        (flow_external), entering at the cell itself and returning at its ground."""
        if f.get("flow_external"):
            add(f["entry"], s_in, f"{c['vout']}: {c['id']} input (enters at it)")
            add(f["gnd"], -s_in, f"{c['vout']}: {c['id']} input's return")
        else:
            deliver(c["vin"], s_in, depth + 1)

    def deliver(r, s, depth=0):
        """s amperes (signed: the rail's own sign for current it delivers) into rail r from its feed, walked back
        to the board's input."""
        f = pl.feeds.get(r)
        if f is None or depth > 8 or s == 0:
            if s and lost is not None:
                lost.append((f"{r}: no feed" if f is None else f"{r}: feed chain deeper than 8", s))
            return
        k = f["kind"]
        if f.get("flow_external") and k != "cell":
            add(f["inp"] if f.get("conducts") else f["out"], s, f"{r}: {f['ref']} output")
            add(f["gnd"], -s, f"{r}: {f['ref']} return")
            return
        if k == "external":
            add(f["out"], s, f"{r}: {f['ref']} output")
            add(f["gnd"], -s, f"{r}: {f['ref']} return")
        elif k == "linear" and f.get("conducts"):
            deliver(f["rin"], s, depth + 1)         # through the part itself, in the copper model
        elif k == "linear":
            add(f["out"], s, f"{r}: {f['ref']} output")
            add(f["inp"], -s, f"{r}: {f['ref']} input")
            deliver(f["rin"], s, depth + 1)
        elif k == "switching":
            # the power balance in magnitudes: |V_in| x_in eta = |V_out| |s|; the input current carries its rail's sign
            xin = abs(s) * _vratio(pl, r, f["rin"]) / cv.get((f["eta"].subject, "eta"), ETA[1])
            s_in = _sign(pl, f["rin"]) * xin
            add(f["out"], s, f"{r}: {f['ref']} output")
            add(f["inp"], -s_in, f"{r}: {f['ref']} input")
            add(f["gnd"], s_in - s, f"{r}: {f['ref']} return")
            deliver(f["rin"], s_in, depth + 1)
        elif k == "cell":
            c = f["cell"]
            _, D = _cell_vals(c, cv)
            ctrl, rin = c["ctrl"], c["vin"]
            x, top = abs(s), _top(c)
            xin = x * _ratio(pl, r, cv)                         # the input current (the cell's duty, or P_out / eta)
            sw = _path_pads(pads, ctrl, {c["sw"]}, "switch")
            ins, gs = _path_pads(pads, ctrl, {rin}, "input"), gnd(ctrl)
            boost = top in ("boost", "boost_led")
            high, low = _fet_leg(c)
            if top == "floating_buck":
                # The winding carries x from the load return to SW. The
                # DC circuit's diode takes (1-D)x back to the high bus.
                add(sw,-D*x,f"{r}: low-side switch")
                add(ins,D*x-xin,f"{r}: converter losses")
                add(gs,xin,f"{r}: input return")
                deliver(rin,xin,depth+1)
                return
            if top == "inverting_buck_boost":
                # TI SLVA721: the high side carries I_in = D I_L from the input pins into the switch node, the low side
                # (1 - D) I_L = |I_out| from the negative rail (the IC's reference pins, or the rectifier, which conducts
                # in the copper) into it, and the inductor takes I_L = I_in + |I_out| from the switch node to ground
                s_in = _sign(pl, rin) * xin
                add(ins, -s_in, f"{r}: {c['id']} input")
                add(sw, s_in, f"{r}: {c['id']} high side")
                if not c["rect"]:
                    add(on(ctrl, r), s, f"{r}: {c['id']} low side")
                    add(sw, -s, f"{r}: {c['id']} low side")
            elif c.get("ext"):
                # a 4-switch buck-boost with external FETs (either region): the input current enters at the input
                # leg's high-side FET's drain, the output current leaves at the output leg's, and their difference
                # (the conversion's balance) returns at the sense shunt's ground pad, else the low-side FETs'. P_in =
                # P_out / eta, at the facts' eta when they state it
                e = c["ext"]
                eta = cv.get((f["eta"].subject, "eta"), f["eta"].typ) if f.get("eta") else c.get("eta", 1.0)
                xin = x * _vratio(pl, r, rin) / eta
                s_in = _sign(pl, rin) * xin
                ins, boost = on(e["in_high"], rin), False
                gs = (gnd(e["shunt"]) if e.get("shunt") else []) or gnd(e["in_low"]) or gnd(e["out_low"])
                add(ins, -s_in, f"{r}: {c['id']} input")
                add(on(e["out_high"], r), s, f"{r}: {c['id']} output")
                add(gs, s_in - s, f"{r}: {c['id']} return")
            elif top == "inverting_buck":
                # an inverting buck (TPS6371x): its inductor runs from the negative rail into the switch node, so the
                # IC takes the output current s (signed: below ground) in at its switch pin and the input current
                # D |I_out| / eta at its input pins, and returns both through its ground pins (the flying capacitor
                # carries no DC)
                s_in = _sign(pl, rin) * xin
                add(ins, -s_in, f"{r}: {c['id']} input")
                add(sw, s, f"{r}: {c['id']} switch node (the inductor's current)")
                add(gs, s_in - s, f"{r}: {c['id']} return")
            else:
                # a buck, boost or 4-switch buck-boost between rails of one sign: its positive form's currents, all of
                # them mirrored on rails below ground
                m = _sign(pl, r)
                s_in = xin * m
                if c["cls"] == "buckboost":
                    IL = max(x, xin)                                # bucking the output current, boosting the input's
                    add(sw, IL * m, f"{r}: {c['id']} input switches")           # the input switches drive I_L into SW1
                    add(_path_pads(pads, ctrl, {c["sw2"]}, "switch"), -IL * m, f"{r}: {c['id']} inductor")
                    add(_path_pads(pads, ctrl, {r}, "output"), x * m, f"{r}: {c['id']} output")
                    add(ins, -s_in, f"{r}: {c['id']} input")
                    add(gs, (xin - x) * m, f"{r}: {c['id']} losses")
                elif boost:
                    IL = xin                                        # the input current flows in the inductor
                    sw_p, ret = sw, c.get("switch_return") or gs
                    if low:
                        # an external switch FET (an LT3754's, a MAX1771's): D I_L enters at its drain on the switch
                        # node and leaves at its source, to ground or through the current-sense resistor (lumped) to it
                        sw_p, ret = on(low, c["sw"]), _leg_return(pads, c)
                    add(sw_p, -(IL - x) * m, f"{r}: {c['id']} switch")          # the switch: D I_L from the switch node
                    add(ret, (IL - x) * m, f"{r}: {c['id']} switch return")     # to ground
                    if not c["rect"]:
                        add(on(high, c["sw"]) if high else sw, -x * m, f"{r}: {c['id']} rectifier")
                        add(_path_pads(pads, high or ctrl, {r}, "output"), x * m, f"{r}: {c['id']} rectifier")
                    ins = []                                        # the input feeds the inductor (lumped)
                else:
                    # The two-terminal external high switch must pass all Iin.
                    # Assigning only D Iout at its source makes the difference
                    # travel through the driver's bias/ground copper instead.
                    hs_sw, ih = sw, D * x
                    if high:
                        ins, hs_sw, ih = on(high, rin), on(high, c["sw"]), xin
                        if xin > x * (1 + EPS):
                            # A stated efficiency may imply Iin > Iout for the
                            # stated voltages (the class one is held to it, _cell_in).
                            # No path for that excess exists: reject this corner
                            # through the normal plan gate.
                            add([], xin - x, f"{r}: {c['id']} unsupported reverse freewheel current "
                                "(Iin > Iout, check buck duty and efficiency)")
                    add(ins, -s_in, f"{r}: {c['id']} input")                    # the input: D I_out / eta (the power balance)
                    add(hs_sw, ih * m, f"{r}: {c['id']} high side")
                    add(gs, (xin - ih) * m, f"{r}: {c['id']} losses")
                    if not c["rect"]:
                        add(_leg_return(pads, c) if low else gs, -(x - ih) * m, f"{r}: {c['id']} low side")
                        add(on(low, c["sw"]) if low else sw, (x - ih) * m, f"{r}: {c['id']} low side")
            if f.get("flow_external") or rin in pl.feeds:
                # the input current from its rail's feed, or, where that rail has none (flow_external), entering at
                # the cell's input (plan's mark_unfed: an external-FET leg's high side, a boost's inductor, else the
                # controller's input pins) and returning at its ground
                take_in(f, c, s_in, depth)
            else:
                # a plan made without mark_unfed (a hand-built one): the flow enters at the controller, its input
                # pins (a boost's inductor) or its ground; an input current from nowhere left the copper open (a
                # buck) or drew it through whatever resistors join the input to ground
                tgt = ins if not boost else (on(ctrl, rin) or [])
                if boost and not tgt:
                    tgt = [t for t in on(c["ind"], rin)] if c.get("ind") else []
                add(tgt or gs, s_in, f"{r}: {c['id']} unfed input")
                add(_leg_return(pads, c) or gs, -s_in, f"{r}: {c['id']} unfed input return")
    for ld, x in zip(pl.loads, load_currents(pl, cv)):
        s = _sign(pl, ld["rail"]) * x
        add(ld["sup"], -s, f"{ld['rail']}: load {ld['ref']}")
        add(ld["gnd"], s, f"{ld['rail']}: load {ld['ref']} return")
        for left, right in ld.get("links", ()):
            add([left], s, f"{ld['ref']} series path")
            add([right], -s, f"{ld['ref']} series path")
        if ld.get("through"):
            # a charge path (plan's charge sinks): the series part passes the current on into the source's rail, and
            # the source (a battery) takes it at its feed pads
            add(ld["through"][0], s, f"{ld['rail']}: charge of {ld['ref']} through its series part")
            add(ld["through"][1], -s, f"{ld['rail']}: charge into {ld['ref']}")
        deliver(ld["rail"], s)
        if ld.get("ret"):
            deliver(ld["ret"], -s)          # a split-supply load's current, taken back out by its negative rail's feed
    if pl.offboard:
        # ground pieces joined off the board (_offboard): each one's excess leaves through its connectors' ground
        bal = {}
        for t, a in inj.items():
            if pl.piece.get(t) in pl.offboard:
                bal[pl.piece[t]] = bal.get(pl.piece[t], 0.0) + a
        for r in sorted(bal):
            _add(inj, pl.offboard[r], -bal[r])
    return inj


def imbalance(pl, inj, lost=()):
    """Why a DC injection set (injections()) is no power flow: the currents the plan had no pad for, and every piece
    of the DC circuit (pl.piece; the whole board without one) whose injections do not sum to zero beyond float
    rounding (EPS of the largest). [] when it balances. The field solve would read either as an open in the copper
    (or absorb a small one as a cut-off pad): this tells a wrong plan from a broken board."""
    out = [f"{abs(a):.3g} A of {what} has no pad" for what, a in lost]
    big = max((abs(a) for a in inj.values()), default=0.0)
    bal = {}
    for t, a in inj.items():
        k = pl.piece.get(t, "?") if pl.piece else "board"
        bal[k] = bal.get(k, 0.0) + a
    for k in sorted(bal, key=lambda q: (-abs(bal[q]), q)):
        if abs(bal[k]) > EPS * big:
            out.append(f"{bal[k]:+.3g} A left on {k}")
    return out


def element_terminals(pads, elems, inj):
    """{pad: A}: injections with the current through each part the copper model conducts through at DC (DC_KINDS: a
    fuse, an inductor, a sense resistor, a forward diode, a divider) put on its two pads, so that every net balances
    on its own. A caller that solves one net's copper at a time (power copper's branch currents, synth's width gate)
    then sees where a series part's current enters and leaves the net: obd-solar's CHG_OUT took the charger's current
    from R203 and its OBD_RAW the battery's through F101, which the per-pad injections never named, so the gate fell
    back to the net's i_max everywhere (and the design wrote width_injections.json by hand).

    How: each piece of nets the elements join is solved as a lumped resistor network (one node per net, each element
    its DC resistance |z(0)|, the nets' summed injections as sources); an element's current is its voltage over its
    resistance. Exact for a chain of series parts; where parts join nets in parallel or in a loop (a divider beside a
    fuse) the current splits by their conductances, as in the copper (each net taken as one node: its own copper's
    resistance is the caller's to solve). Returns (injections, [notes])."""
    net_at = {f"{ref}.{n}": net for ref, pp in pads.items() for n, net, _, _ in pp}
    edges = []
    for e in elems:
        a, b = net_at.get(e.pa), net_at.get(e.pb)
        if e.kind not in DC_KINDS or not a or not b or a == b:
            continue
        try:
            r = abs(complex(e.z(0.0))) if callable(getattr(e, "z", None)) else 0.0
        except (TypeError, ValueError, ZeroDivisionError):
            r = 0.0
        edges.append((e, a, b, max(r, 1e-6)))       # a short (0 ohm link, jumper) as 1 uOhm
    tot = {}
    for t, a in inj.items():
        if t in net_at:
            tot[net_at[t]] = tot.get(net_at[t], 0.0) + a
    par = {}

    def root(x):
        while par.get(x, x) != x:
            x = par[x]
        return x
    for _, a, b, _ in edges:
        ra, rb = root(a), root(b)
        if ra != rb:
            par[max(ra, rb)] = min(ra, rb)
    comps = {}
    for _, a, b, _ in edges:
        comps.setdefault(root(a), set()).update((a, b))
    out, notes = dict(inj), []
    for k in sorted(comps):
        nodes = sorted(comps[k])
        if not any(abs(tot.get(n, 0.0)) > 0 for n in nodes):
            continue
        ix = {n: i for i, n in enumerate(nodes)}
        G = np.zeros((len(nodes), len(nodes)))
        es = [x for x in edges if x[1] in ix]
        for _, a, b, r in es:
            g = 1.0 / r
            G[ix[a], ix[a]] += g
            G[ix[b], ix[b]] += g
            G[ix[a], ix[b]] -= g
            G[ix[b], ix[a]] -= g
        rhs = np.array([tot.get(n, 0.0) for n in nodes])
        big = float(np.max(np.abs(rhs)))
        if abs(float(rhs.sum())) > 1e-6 * max(big, 1e-12):
            # the piece's injections do not balance (current leaves through a part the copper does not conduct,
            # off the board): its elements' currents are not determined, so nothing is added
            notes.append(f"{nodes[0]} (+{len(nodes) - 1} nets): injections sum to {rhs.sum():+.3g} A; not split")
            continue
        # one node held at 0 V (the network is floating): the rest solve exactly
        v = np.zeros(len(nodes))
        if len(nodes) > 1:
            v[1:] = np.linalg.solve(G[1:, 1:], rhs[1:])
        for e, a, b, r in es:
            i_ab = (v[ix[a]] - v[ix[b]]) / r           # through the element from a's pad to b's
            if abs(i_ab) <= 1e-12 * max(big, 1e-12):
                continue
            pa, pb = (e.pa, e.pb) if net_at[e.pa] == a else (e.pb, e.pa)
            out[pa] = out.get(pa, 0.0) - i_ab
            out[pb] = out.get(pb, 0.0) + i_ab
    return {t: a for t, a in out.items() if a}, notes


def pad_current_tops(board, intent):
    """({"REF.NUM": A}, brief): the most DC current through each pad, its magnitude over two points of the plan's load
    currents: all typical, and all at the top of their intervals (a class prior's x3; a feed's rating still limits
    them). A pad the plan puts nothing through is left out."""
    bd, pl, cv = _nominal_plan(board, intent, None)
    top = dict(cv)
    top.update({(p.subject, p.name): p.hi for p in pl.params if p.name == "I_A"})
    out = {}
    for at in (cv, top):
        inj, _ = element_terminals(pl.pads, bd.circuit.elems, injections(pl, at))
        for tok, a in inj.items():
            out[tok] = max(out.get(tok, 0.0), abs(float(a)))
    return out, pl.brief


def _nominal_plan(board, intent, brief):
    from haslam.circuit import brief as B
    from haslam.circuit.roles import cells_inverting
    from . import models as M
    from . import sources as S
    from .evaluate import ledger_for
    from haslam.board import pinfacts as PF
    if (intent or {}).get("schema") == "haslam.intent/1":
        intent = intent.get("facts") or {}
    PF.apply(board, (intent or {}).get("pins"))         # the schematic's pin facts, as the evaluator applies them
    if intent is not None:
        from haslam.intent.facts import name_parts
        name_parts(board, intent)
    brief = brief or B.build(board, facts=intent or None, inverting=cells_inverting(True))
    bd = M.build(board, brief, intent)
    srcs = S.add_all(bd, brief, intent=intent)
    P, _ = ledger_for(bd, brief, srcs, intent)
    pl = plan(board, brief, bd, P, srcs, intent)
    pl.brief = brief
    cv = {(p.subject, p.name): p.typ for p in pl.params}
    for s_ in srcs:
        if s_.kind == "cell":
            cv[s_.name] = {k: getattr(v, "typ", v) for k, v in (P.get(s_.name) or {}).items()}
    return bd, pl, cv


def planned_injections(board, intent, brief=None, heat=None, sources=None, per_net=False, boundaries=None):
    """{"REF.NUM": A} of the DC power flow at the typical point of every parameter, from the plan the
    physics evaluator scores (haslam.excite.evaluate: rails, feeds, regulators, loads and their currents
    under the operating facts `intent`), positive into the copper; {} when the plan has no rail with a
    source and a load. For callers outside the evaluator (power copper's THT neck); no field solve. `sources`: a dict
    filled with {"REF.NUM": set of the sources ("intent", "part_table", "prior") of the load currents at that pad},
    so a caller can tell a stated current from a class prior. per_net: also the current through each series part
    the copper model conducts through, on its pads (element_terminals), so that every net balances on its own.
    boundaries: an optional set updated with the input pads of cells where a missing upstream feed means
    current enters directly at the cell. A boundary pad's net injection includes that external contribution.

    The brief is built as the evaluator builds it (haslam.excite.evaluate.evaluate): from the operating facts (a
    haslam.intent/1 document's `facts`), with inverting cells. Built from the board
    alone, it lost the facts' rails and sources (a rail the facts give a voltage and no source part had no feed), so
    callers (power copper's necks and quiet nets, synth's width gate) solved a different plan from the one scored."""
    bd, pl, cv = _nominal_plan(board, intent, brief)
    if heat is not None:
        # heat: {ref: W} the linear regulators drop, (V_in - V_out) x their rail's total current
        tot = {}
        for ld, x in zip(pl.loads, load_currents(pl, cv)):
            a = x
            for r in _chain(pl, ld["rail"]):
                tot[r] = tot.get(r, 0.0) + a
                a *= _ratio(pl, r, cv)
        for r, f in pl.feeds.items():
            if f.get("kind") == "linear" and f.get("out"):
                vi, vo = abs(pl.volts.get(f.get("rin")) or 0.0), abs(pl.volts.get(r) or 0.0)
                if vi and vo and vi > vo:
                    ref = str(f["out"][0]).rsplit(".", 1)[0]
                    heat[ref] = heat.get(ref, 0.0) + tot.get(r, 0.0) * (vi - vo)
    lost = []
    inj = injections(pl, cv, lost)
    bad = imbalance(pl, inj, lost)
    if bad:
        raise ValueError(f"the DC plan's current does not balance: {'; '.join(bad[:4])}")
    if boundaries is not None:
        for feed in pl.feeds.values():
            if feed["kind"] == "cell" and feed.get("flow_external"):
                boundaries.update(feed["entry"])
    if per_net:
        inj, _ = element_terminals(pl.pads, bd.circuit.elems, inj)
    if sources is not None:
        src_of = {(p.subject, p.name): p.source for p in pl.params}
        for ld in pl.loads:
            for t in list(ld.get("sup") or []) + list(ld.get("gnd") or []):
                sources.setdefault(t, set()).add("intent" if ld.get("floating_src") else src_of.get(ld.get("key"), "prior"))
    return {k: float(v) for k, v in inj.items() if v}


def _fet_source(pads, ref, drain_net):
    """The pads of switch FET ref its current leaves by: those named S (source), else its pads off the drain net
    other than the gate, the FET's net with the fewest pads on the board (the gate drive is one trace; the source
    goes to ground or a sense resistor)."""
    pp = pads.get(ref, [])
    src = [f"{ref}.{n}" for n, nt, _, fn in pp if nt != drain_net and re.match(r"^S(OURCE)?\d*$", fn or "", re.I)]
    if src:
        return src
    count = {}
    for p2 in pads.values():
        for _, nt, _, _ in p2:
            count[nt] = count.get(nt, 0) + 1
    others = sorted({nt for _, nt, _, _ in pp if nt != drain_net})
    named_g = {nt for _, nt, _, fn in pp if re.match(r"^G(ATE)?\d*$", fn or "", re.I)}
    gate = named_g or ({min(others, key=lambda q: (count.get(q, 0), q))} if len(others) > 1 else set())
    return [f"{ref}.{n}" for n, nt, _, _ in pp if nt != drain_net and nt not in gate]


def _feed_pads(pl, rail, pads=None):
    """Where the supply delivers load current, independently of feedback routing."""
    if pads is None:
        pads = pl.pads
    f = pl.feeds.get(rail)
    if f is None:
        return []
    if f["kind"] != "cell":
        return list(f["out"])
    c = f["cell"]
    if _top(c)=="floating_buck":
        return c["positive"]
    winding = c.get("ind")
    if winding:
        nets = {nt for _, nt, _, _ in pads.get(winding, [])}
        if len(nets) == 2 and rail in nets:
            other, = nets - {rail}
            # Older buck plans may name the winding without naming SW.
            # Require its far side to meet the controller off the supply.
            if other == c.get("sw") or (not c.get("sw") and _top(c) in ("buck", "inverting_buck")
                    and other != c.get("vin") and any(nt == other for _, nt, _, _ in pads.get(c["ctrl"], []))):
                return [f"{winding}.{n}" for n, nt, _, _ in pads[winding] if nt == rail]
    rect_fet = _fet_leg(c)[0] if _top(c) in ("boost", "boost_led") else None
    ref = (c.get("ext") or {}).get("out_high") or c["rect"] or rect_fet or c["ctrl"]
    return _path_pads(pads, ref, {rail}, "output")


def _mean(V, toks):
    vals = [V[t] for t in toks if t in V and V[t] is not None and np.isfinite(V[t])]
    return float(np.mean(np.real(vals))) if vals else None


def _load_sources(pl, ld):
    """(the source pads on load ld's rail, its source's ground pads): what the load's drop is read against."""
    f = pl.feeds[ld["rail"]]
    if f["kind"] == "cell":
        c = f["cell"]
        if _top(c)=="floating_buck":
            return c["positive"],c["negative"]
        src_r = _feed_pads(pl, ld["rail"])
        src_g = _leg_return(pl.pads, c) or c.get("switch_return") or _path_pads(pl.pads, c["ctrl"], pl.grounds, "ground")
        if _top(c) == "inverting_buck_boost" and not src_g and c.get("ind"):
            # an inverter's IC has no ground pin (its reference is the negative rail): its ground is where its
            # inductor's current returns
            src_g = [f"{c['ind']}.{n}" for n, nt, _, _ in pl.pads.get(c["ind"], []) if nt in pl.grounds]
    else:
        src_r, src_g = f["out"], f["gnd"] or []
    if ld.get("ret"):
        # a split-supply load's other side is its negative rail, whose source stands in for the ground
        src_g = _feed_pads(pl, ld["ret"])
    return src_r, src_g


def unpowered_loads(pl, V, info):
    """The loads of one balanced DC solve that no forward voltage reaches: a load takes its current only while the
    voltage across it, its rail's less its drop, is above zero (a constant-current load would otherwise deliver
    energy). Two ways a balanced solve puts one there: its supply pad shares no piece of the network (copper and
    lumped parts) with its source's pads, so its current returns through parts off its rail only; or it shares one
    through parts whose resistance at the load's current drops more than the rail's voltage (a rail piece cut off its
    source and tied to the rest only through a divider or a pull-down). A regulator whose input is so starved takes
    the loads of the rails it feeds with it (dj-bauer dac-pcb: an LDO's and a ferrite's input on the cut +3.3V
    piece)."""
    net = info["net"]

    def comp(ts):
        return {int(net.comp[net.term_node[t]]) for t in ts if t in net.term_node}

    def starved(ld):
        if pl.feeds.get(ld["rail"]) is None:
            return False
        src_r, src_g = _load_sources(pl, ld)
        cs, cr = comp(ld["sup"]), comp(src_r)
        if not cs or not cr:
            return False
        if not cs & cr:
            return True
        # potentials compare within one piece only (each is grounded at a node of its own): a source whose pads lie
        # in several pieces (joined off the board, joined_pieces) is read at those in the load's
        vs, vl = _mean(V, [t for t in src_r if comp([t]) & cs]), _mean(V, ld["sup"])
        if vs is None or vl is None:
            return False
        dv = vs - vl
        cg = comp(ld["gnd"])
        gs, gl = _mean(V, [t for t in src_g if comp([t]) & cg]), _mean(V, ld["gnd"])
        if gs is not None and gl is not None:
            dv += gl - gs
        return dv * _sign(pl, ld["rail"]) >= load_volts(pl, ld)

    # regulators as loads on their input rail: one starved there feeds nothing
    cut = set()
    for r, f in pl.feeds.items():
        if f.get("flow_external"):
            continue
        if f["kind"] == "cell":
            c = f["cell"]
            rin = c.get("vin")
            high, low = _fet_leg(c)
            entry = c.get("ind") if (high or low) and _top(c) in ("boost", "boost_led") else high
            inp = _path_pads(pl.pads, entry or c["ctrl"], {rin}, "input")
        else:
            rin, inp = f.get("rin"), list(f.get("inp") or [])
        if rin and inp and starved(dict(ref=f.get("ref"), rail=rin, sup=inp, gnd=list(f.get("gnd") or []))):
            cut.add(r)
    return [ld for ld in pl.loads if set(_chain(pl, ld["rail"])) & cut or starved(ld)]


def observe(pl, cv, V, info, tracks=None):
    """The DC observers at one corner from its solve: dict(loss=(u, P_cu, budget), drops=[(ref, rail, u,
    dV, budget)], drops_signed=[(ref, rail, signed dV)], heat=[(track index, u, dT, I)]). dV >= 0: a load whose
    ground sits below its source's (a ground shift) reads 0, its signed value in drops_signed."""
    inj = injections(pl, cv)
    net, x = info["net"], info["x"]
    P_all = float(np.real(sum(a * V[t] for t, a in inj.items() if t in V and V[t] is not None)))
    sysm = info["sys"]
    lo = net.off["l"]
    Il = x[lo:net.n_br]
    P_l = float(np.sum(np.abs(Il) ** 2 * np.real(sysm.zdiag[lo:net.n_br]))) if len(Il) else 0.0
    P_cu = max(P_all - P_l, 0.0)
    xs = load_currents(pl, cv)
    P_del = sum(xk * load_volts(pl, ld) for ld, xk in zip(pl.loads, xs))
    budget = pl.loss_share * P_del
    out = dict(loss=(P_cu / budget if budget > 0 else 0.0, P_cu, budget), drops=[], drops_signed=[], heat=[])
    for ld, xk in zip(pl.loads, xs):
        if pl.feeds.get(ld["rail"]) is None or xk <= 0:
            continue
        src_r, src_g = _load_sources(pl, ld)
        vs, vl = _mean(V, src_r), _mean(V, ld["sup"])
        if vs is None or vl is None:
            continue
        dv = vs - vl
        gs, gl = _mean(V, src_g), _mean(V, ld["gnd"])
        if gs is not None and gl is not None:
            dv += gl - gs
        # what the load loses of its source's (rail - ground) voltage, toward ground whichever side the rail is on:
        # a -12 V load sits less negative than its source, so its signed loss is the mirror of a +12 V one's
        dv *= _sign(pl, ld["rail"])
        b = pl.drop_share * load_volts(pl, ld)
        # the drop is what the load loses of its source's voltage, so never below 0. The signed sum can be negative
        # by physics, not by a reference choice: another rail's return current through shared ground copper (or a
        # source whose own ground pin carries current) puts the load's ground below the source's, and the load then
        # sees more than the source's voltage. That is no drop (and no credit against one); the signed value is kept
        # for the reader (`drops_signed`). A one-sided clamp, not |dv|: drop.rail is typed Clamp (haslam.excite.quantity).
        out["drops_signed"].append((ld["ref"], ld["rail"], dv))
        d = max(dv, 0.0)
        out["drops"].append((ld["ref"], ld["rail"], d / b, d, b))
    if tracks:
        for k, (I, w_eff, t_mm, ext) in enumerate(tracks(x)):
            dT = ipc_dT(abs(I), w_eff, t_mm, ext)
            out["heat"].append((k, dT / pl.dT_max, dT, I))
    return out


def copper_loss_by_net(bm, info):
    """{net: W} of a DC solve's copper dissipation by the net of the copper it flows in: every in-plane filament's
    R |I|^2 summed under the net its cell is painted with (haslam.em.mesh.Mesh.lab). Via barrels, sub-cell bridges and
    the wells' links are not in it: the caller reports copper loss less this sum as its own entry."""
    net, x, m = info["net"], info["x"], bm.m
    z = np.real(info["sys"].zdiag)
    out = {}
    for o in ("x", "y"):
        f = net.fil[o]
        a0, n = net.off[o], len(f["a"])
        if not n:
            continue
        P = np.abs(x[a0:a0 + n]) ** 2 * z[a0:a0 + n]
        nid = m.lab[net.layer_of_sub[np.asarray(f["s"])], np.asarray(f["j"]), np.asarray(f["i"])]
        tot = np.bincount(nid[nid >= 0], weights=P[nid >= 0], minlength=len(m.nets))
        for k, w in enumerate(tot):
            if w > 0:
                out[m.nets[k]] = out.get(m.nets[k], 0.0) + float(w)
    return out


def _arc_frame(t):
    """(f(q) -> (x, y, ux, uy) at fraction q of the arc, centre, radius, length) of an arc track; None
    when its three points are collinear."""
    (x0, y0), (xm, ym), (x1, y1) = t.start, t.mid, t.end
    d = 2.0 * (x0 * (ym - y1) + xm * (y1 - y0) + x1 * (y0 - ym))
    if abs(d) < 1e-14:
        return None
    a1, a2, a3 = x0 * x0 + y0 * y0, xm * xm + ym * ym, x1 * x1 + y1 * y1
    cx = (a1 * (ym - y1) + a2 * (y1 - y0) + a3 * (y0 - ym)) / d
    cy = (a1 * (x1 - xm) + a2 * (x0 - x1) + a3 * (xm - x0)) / d
    r = math.hypot(x0 - cx, y0 - cy)
    b0, bm_, b1 = (math.atan2(y - cy, x - cx) for x, y in ((x0, y0), (xm, ym), (x1, y1)))
    sw = (b1 - b0) % (2 * math.pi)
    if (bm_ - b0) % (2 * math.pi) > sw:
        sw -= 2 * math.pi

    def at(q):
        a = b0 + sw * q
        s = 1.0 if sw > 0 else -1.0
        return cx + r * math.cos(a), cy + r * math.sin(a), -s * math.sin(a), s * math.cos(a)
    return at, (cx, cy), r, abs(r * sw)


def _net_copper(bm, board_tracks, keys):
    """{(net, layer name): (STRtree, [geometry])} of each named net's copper on each named layer, from the
    board's geometry (tracks, arcs, pads, vias, KiCad's fills), not from the raster."""
    from shapely import STRtree
    from shapely.geometry import LineString, Point

    from haslam.em.kicad import _arc_points
    geo = {k: [] for k in keys}
    for t in board_tracks:
        k = (t.net, t.layer)
        if k in geo:
            pts = _arc_points(t, 64) if getattr(t, "mid", None) is not None else [t.start, t.end]
            geo[k].append(LineString(pts).buffer(t.width / 2, quad_segs=8))
    for net, per in (getattr(bm, "fills", None) or {}).items():
        for layer, pgs in per.items():
            if (net, layer) in geo:
                geo[(net, layer)].extend(pgs)
    for lst in (getattr(bm, "pads", None) or {}).values():
        for layer, g, p in lst:
            if (p.net, layer) in geo and g is not None:
                geo[(p.net, layer)].append(g)
    b = getattr(bm, "b", None)
    for v in (getattr(b, "vias", None) or []):
        for layer in bm.span(v.layers):
            if (v.net, layer) in geo:
                geo[(v.net, layer)].append(Point(v.x, v.y).buffer(v.size / 2, quad_segs=8))
    return {k: (STRtree(gs), gs) for k, gs in geo.items() if gs}


def _copper_across(tree, cx, cy, nx, ny, half):
    """Length of the net's copper along the segment through (cx, cy) in direction (nx, ny), half long each
    way: the piece that holds the centre."""
    from shapely.geometry import LineString
    seg = LineString([(cx - nx * half, cy - ny * half), (cx + nx * half, cy + ny * half)])
    st, gs = tree
    iv = []                                  # the pieces as intervals of the distance along the segment
    for k in st.query(seg):
        g = gs[k].intersection(seg)
        for q in getattr(g, "geoms", [g]):
            if q.geom_type == "LineString" and not q.is_empty:
                ts = [(x - cx) * nx + (y - cy) * ny for x, y in q.coords]
                iv.append((min(ts), max(ts)))
    iv.sort()
    lo = hi = None
    for a, b in iv:                          # merge touching pieces; keep the one holding the centre
        if hi is not None and a <= hi + 1e-6:
            hi = max(hi, b)
            continue
        if lo is not None and lo <= 1e-6 and hi >= -1e-6:
            return hi - lo
        lo, hi = a, b
    return hi - lo if lo is not None and lo <= 1e-6 and hi >= -1e-6 else 0.0


def track_currents(bm, board_tracks, net, nets=None):
    """A function x -> [(I, w_eff mm, t mm, external)] per track, at the hottest of its quarter points.

    The current is the flux of the solved bar currents through a grid line across the track (the
    vertical line between two cell columns for a track running nearer x, else the horizontal one),
    over the cells of the track's net on it: every bar crossing that line is counted once, whatever
    the track's angle and wherever it falls in its cells, so the raster's staircase of a thin track
    reads its true current. The width is the track's own unless more copper of its net lies across it
    (a pour, a pad, a wider track) within its width plus a cell each side: then the width is that
    copper's, measured on the board's geometry along the perpendicular, and the current is the flux
    through the same window (the grid line's cells weighted by their overlap with it). Reading both
    off cells sampled along the perpendicular gave 0.7x to 2x the true current, and 1x to 3x the
    width, by the track's angle and sub-cell position (docs/topics/physics/thermal-physics.md,
    'IPC-2221/2152 as a thermal model')."""
    m = bm.m
    p = m.pitch
    lname = [l.name for l in m.layers]
    sel_t = [t for t in board_tracks
             if t.layer in lname and (nets is None or t.net in nets) and t.net in m.nets]
    trees = _net_copper(bm, board_tracks, {(t.net, t.layer) for t in sel_t}) if sel_t else {}
    samples, kept = [], []
    for t in sel_t:
        l = lname.index(t.layer)
        nid = m.nets.index(t.net)
        (x0, y0), (x1, y1) = t.start, t.end
        L = math.hypot(x1 - x0, y1 - y0)
        arc = _arc_frame(t) if getattr(t, "mid", None) is not None else None
        if arc is not None:
            L = arc[3]
        if L < p:
            continue
        ux, uy = (x1 - x0) / L, (y1 - y0) / L
        half = t.width / 2 + p
        pts = []
        for q in (0.25, 0.5, 0.75):
            if arc is not None:
                # an arc track: its quarter points on the arc, across its local direction (a chord
                # can run outside the copper and would see none of the track's current)
                cx, cy, ux, uy = arc[0](q)
            else:
                cx, cy = x0 + q * (x1 - x0), y0 + q * (y1 - y0)
            tree = trees.get((t.net, t.layer))
            across = _copper_across(tree, cx, cy, -uy, ux, half) if tree is not None else t.width
            wide = across > t.width + 0.25 * p
            vert = abs(ux) >= abs(uy)            # cut by a vertical grid line (x-bars) or a horizontal one
            ua, ub = (ux, uy) if vert else (uy, ux)
            ca, cb = (cx, cy) if vert else (cy, cx)
            a0, b0, na, nb = (m.x0, m.y0, m.nx, m.ny) if vert else (m.y0, m.x0, m.ny, m.nx)
            k = int(round((ca - a0) / p))        # the grid line a = a0 + k p, between cells k-1 and k
            if not 1 <= k < na:
                continue
            bline = cb + (a0 + k * p - ca) * ub / ua     # where the track's centre line crosses it
            if wide:
                H = half / abs(ua)               # the perpendicular window, projected on the grid line
            else:
                # every bar of the track's own copper: a thin track's 4-connected chain crosses the
                # line within 1.5 cells of its centre line
                H = t.width / 2 / abs(ua) + 1.5 * p
            lo, hi = bline - H, bline + H
            cells = []
            for c in range(max(0, int(math.floor((lo - b0) / p))), min(nb, int(math.floor((hi - b0) / p)) + 1)):
                c0 = b0 + c * p
                f = (min(hi, c0 + p) - max(lo, c0)) / p if wide else (1.0 if lo <= c0 + 0.5 * p <= hi else 0.0)
                if f > 0:
                    cells.append(((c, k - 1) if vert else (k - 1, c), f))
            pts.append(("x" if vert else "y", 1.0 if ua > 0 else -1.0, cells, max(t.width, across)))
        if pts:
            samples.append((l, nid, pts, m.layers[l]))
            kept.append(t)
    if not samples:
        f = lambda x: []          # noqa: E731
        f.tracks = []
        return f
    sub_of = net.sub_of

    def per_track(x):
        K = {}
        for o in ("x", "y"):
            f = net.fil[o]
            a0, n = net.off[o], len(net.fil[o]["a"])
            for l in range(len(m.layers)):
                sel = np.isin(f["s"], sub_of[l])
                arr = np.zeros((m.ny, m.nx))
                if n and sel.any():
                    np.add.at(arr, (f["j"][sel], f["i"][sel]), np.real(x[a0:a0 + n][sel]))
                K[(l, o)] = arr
        out = []
        for l, nid, pts, layer in samples:
            lab = m.lab[l]
            ext = l in (0, len(m.layers) - 1)
            best, weff, dT = 0.0, pts[0][3], -1.0
            for o, sgn, cells, w in pts:
                Ko = K[(l, o)]
                di, dj = (1, 0) if o == "x" else (0, 1)
                I = 0.0
                for (j, i), fr in cells:
                    if lab[j, i] == nid and lab[j + dj, i + di] == nid:
                        I += fr * Ko[j, i]
                I *= sgn
                d = ipc_dT(abs(I), w, layer.t, ext)
                if d > dT:
                    best, weff, dT = I, w, d
            out.append((best, weff, layer.t, ext))
        return out
    per_track.tracks = kept
    return per_track
