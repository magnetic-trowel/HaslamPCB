# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""What a victim pin responds to: the pickup criterion by the pin's physics (docs/topics/physics/victim-pickup.md).

The copper's pickup at a victim pin (haslam.excite.harm.peak) is two terms: the fundamental, a sinusoid of
amplitude v_f = |Z_f| c_1 I at f_sw, and the edge spike, v_e = |L_e| I_off / t_i for the commutation time t_i.
The edge term is a pulse of t_i: its area L_e I_off (V s) does not depend on how fast the switch is. What the
pickup does depends on what the pin feeds, so each receiving pin is a receiver: a first-order response of
corner f_rx (None: none, the pin sees the spike as it is) and a budget B for what passes it:

    effect = v_f / sqrt(1 + (f_sw / f_rx)^2) + v_e (1 - exp(-2 pi f_rx t_i))        u = effect / B

(the response of a single pole to a sinusoid, and its peak at the end of a rectangular pulse of width t_i).

Receivers, by the pin's function (its name and its IC's class, haslam.circuit.roles) before its net's class:
- logic: a CMOS input (MODE, SYNC, SEL, a reset, an MCU's control pin). No filter; B the distance from the
  pin's static level to the threshold it would cross: 0.3 V_DD guaranteed (JESD8 V_IL / V_IH at 30 / 70 %)
  to 0.5 V_DD (the typical switching point). A short spike below the margin is harmless.
- enable: a power IC's enable or UVLO pin (EN, SHDN, CE, RUN, UV): a precision comparator, threshold and
  hysteresis from the facts or the library prior (ENABLE). B = the pin's level minus the falling threshold
  when it is on (V_th_rise minus its level when off); with the level unknown, B spans the hysteresis (a
  divider set at its threshold) to the rising threshold (the pin held low).
- monitor: a charger's thermistor pin (TS, NTC, THERM): a window comparator with a deglitch filter; the
  deglitch acts as the pole f_rx = 1 / (2 pi t_dg).
- loop: a regulation-loop input (FB, COMP, SS, PROG / ISET / ICHG / ILIM, a power IC's REF, a charger's current
  sense). The output error a disturbance at the pin makes is the disturbance through the closed loop,
  T / (1 + T): flat below the crossover f_c, falling as f_c / f above it, a single pole at f_c. B = 1 % of the
  pin's regulation reference (the output accuracy class), as before. f_c = r f_sw of the pin's own
  converter (r from the library: LOOP_R); a linear regulator's loop gets no filter unless the facts state f_c.
- comparator: a switching controller's or bridge driver's current-sense pin (CS, ISNS, SENSE): a comparator
  behind leading-edge blanking. The pin's own converter's edges fall inside the blanking time, modelled as the
  pole f_rx = 1 / (2 pi t_blank); another aggressor's edges arrive at any time and meet only the comparator's
  own response, the pole at its propagation delay. B the comparator's margin, a fraction of its threshold.
- reverse: an ideal-diode controller's sense pin at the end of the transistor it drives (ANODE, CATHODE): it regulates the
  drop over the transistor and compares it with a reverse threshold; past that it turns the gate off, and the load current
  goes through the body diode until the drop is forward again. B the way from the regulated drop to the threshold, the pole
  f_rx = 1 / (2 pi t_off) at its reverse response time: both from the part's record (haslam.parts.board.record), else the
  span over the controllers whose data sheets state them (REVERSE_*), assumed.
- amplifier: a current-sense amplifier's or an op-amp's input, an ADC or MCU analog pin, a reference of a
  converter IC (ADC, DAC, audio): the bandwidth the facts state, else the part's record (haslam.parts.board: f_bw_Hz),
  else, for a current-sense amplifier or a power monitor, the range over the recorded ones; else none (a sampling ADC sees the spike);
  B the old class budget (1 mV).
- input, supply: a controller's input pin (haslam.excite.observe.PinRoom), a supply pin whose margin the facts state: the
  peak against B, no pole.
- direct: crystal and RF pins keep their bounds (an oscillator or a receiver sees the copper's noise in its band).

Any other ground or supply pin is not a receiver (it is the IC's reference, observed by the supply observers), nor is
an output (PG, FLT, STAT, IMON drive the net; the pin that reads them is the receiver). Every receiver's
parameters are ledger parameters (subject: the observer), from the facts (`parts.<ref>.pins.<fn>`), else a
stated prior, and are sampled at the corners like the aggressors' own.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

from .beliefs import Param, part_text

# --------------------------------------------------------------------------------------------------- priors
# The class priors below come from the electrical characteristics of the datasheet library's power ICs (156
# regulator, LDO, charger, PMIC, load-switch and driver datasheets; the docs page lists them).
# CMOS input margin (fraction of V_DD): JESD8 V_IL <= 0.3 V_DD / V_IH >= 0.7 V_DD guaranteed (the TOL prior the
# supply observer uses), the switching point near 0.5 V_DD typical
LOGIC_MARGIN = (0.3, 0.3, 0.5)
# a power IC's enable (V): rising threshold of the precision comparators, median 1.21 V (n = 28, 0.80-1.50 V);
# the low end is the guaranteed V_IL of the logic-threshold enables (median 0.4 V, n = 78), the margin of a pin
# held low. Hysteresis median 0.10 V (n = 26, 0.04-0.35 V)
ENABLE_RISE = (1.2, 0.4, 1.5)
ENABLE_HYS = (0.1, 0.04, 0.35)
# a charger's thermistor comparator: thresholds at 47-48 % (hot) and 71-73.5 % (cold) of the bias (bq24193,
# bq25306), so a pin at room temperature sits 5-20 % of the bias from the nearest; deglitch 0.4-3.2 ms
# (MCP73871, 1.3 typ), 150 ms (TP4056), none stated by the TI parts (the low end: 1 us)
TS_MARGIN = (0.1, 0.05, 0.2)
TS_DEGLITCH = (1.3e-3, 1e-6, 150e-3)
# loop crossover as a fraction of the converter's f_sw: the stated design rules give f_c <= f_sw / 10 most often
# (median 0.13, n = 8, 0.06-0.33), worked and measured examples 0.026-0.10 (median 0.043, n = 6)
LOOP_R = (0.1, 0.026, 0.33)
# f_sw when nothing states it: the evaluator's cell prior (haslam.excite.params; library median 1.0 MHz, n = 82)
F_SW_PRIOR = (1e6, 0.3e6, 3e6)
# regulation reference of a loop pin whose divider states none (V)
VREF_PRIOR = (1.0, 0.5, 1.25)
REG_ACCURACY = 0.01               # 1 % of the reference: the regulator's output accuracy class (the old bound)
# current-sense comparator: threshold median 150 mV (n = 5, 52-300 mV); its margin a fraction of it (the current
# limit's accuracy class, +-10-15 % in the same tables); leading-edge blanking 100-160 ns (n = 3), minimum on-time
# 50-170 ns (median 80, n = 27) as its proxy; propagation delay <= 75 ns (NCP12700), 30 ns (a gate driver's)
CS_THRESHOLD = (0.15, 0.05, 0.3)
CS_MARGIN_FRAC = (0.1, 0.05, 0.2)
T_BLANK = (100e-9, 50e-9, 170e-9)
T_PD = (50e-9, 20e-9, 100e-9)
# an ideal-diode controller's way from the regulated forward drop to the reverse threshold (V), and the time from the crossing
# to its gate being off (s): LM74700-Q1 20 + 11 mV (15-46), 0.45 us; LM74800-Q1 10.5 + 4.5 mV (8.1-19.8), 0.5 us (max 0.875);
# LM74720-Q1 16.4 + 5.65 mV (10.3-34.7), 0.47 us; LM5050-1 22 + 28 mV (20.4-78), 25 ns with no gate charge; LM5051 12 + 45 mV,
# 34 ns with none (its spread crosses zero: typical only). The medians of the typical values, the least and the largest
REVERSE_MARGIN = (31e-3, 8.1e-3, 78e-3)
REVERSE_DELAY = (0.45e-6, 25e-9, 0.875e-6)
ANALOG_BUDGET = 1e-3              # the old class budget: 1 mV at an analog, sense, ADC or reference input
# Not priors: a linear regulator's or linear charger's loop bandwidth (no source in the library), and the bandwidth of an
# op-amp without a record (the class holds comparators and RF amplifiers too, five decades). Those pins get no filter unless
# the facts state one (parts.<ref>.pins.<fn>.f_c_Hz / f_bw_Hz).

KINDS = ("logic", "enable", "monitor", "loop", "comparator", "reverse", "amplifier", "direct", "input", "supply")

# --------------------------------------------------------------------------------------------- pin functions
_FN_CLEAN = re.compile(r"[~{}!#*]")


def clean_fn(fn):
    """A pin name as the patterns read it: overbar marks dropped ('~{SHDN}' -> 'SHDN'), upper case."""
    return _FN_CLEAN.sub("", fn or "").strip().upper()


ENABLE_FN = re.compile(r"^N?(EN\w*|SHDN\w*|SHUTDOWN|ON|ON/OFF|CE|RUN|INH|STBY|STANDBY|SLEEP|CTRL|UV|UVLO|EN/UVLO|"
                       r"EN_?UV|PWR_?EN|ENABLE\w*)$")
LOGIC_FN = re.compile(r"^N?(MODE\w*|SYNC\w*|SYNC/MODE|FSEL|SEL\d?|PS|PS/SYNC|FPWM|PFM\w*|SKIP|MSEL|ILIM_?SEL|VSEL\d?|"
                      r"RST\w*|RESET\w*|MCLR\w*|POR|XRES|BOOT\d?|BOOTSEL|PROG_?EN|DIR|STEP|PWM\w*|IN\d|IN[AB]\d?|"
                      r"PH|DIS\w*|LATCH|HOLD|WP|CS\d?|SDA|SCL|SCK|MOSI|MISO|TXD?|RXD?|D[+-]|DP|DM|GPIO\w*|IO\d+\w*|"
                      r"P[A-K]\d{1,2}|P\d[._]\d+)$")
OUTPUT_FN = re.compile(r"^N?(PG\w*|PGOOD\w*|POK|PWRGD|PWR_?GOOD|FLT\w*|FAULT\w*|ALERT\w*|ALRT\w*|INT\w*|IRQ\w*|STAT\w*|CHG|CHRG|"
                       r"STDBY|DONE|RDY|READY|IMON\w*|IOUT|LED\d?|CLKOUT|OUT\w*|VOUT\w*|SW\w*|LX\w*|BST\w*|BOOT_?CAP|"
                       r"CB|BS|HO|LO|GH|GL|DRV\w*)$")
MONITOR_FN = re.compile(r"^(TS\d?|NTC\w*|THERM\w*|TEMP\w*|BAT_?TS|TS_?\w+)$")
LOOP_FN = re.compile(r"^(V?FB\d?\w*|FBK|ADJ|VSENSE|VOS|COMP\w*|ITH|VC|EAOUT|SS\w*|TR|SS/TR|TRK\w*|R?PROG|ISET\w*|ICHG|"
                     r"IREF|RSET|RISET|R?ILIM\w*|IIN_?LIM|ILIM_?HIZ|VREF\w*|REF\w*|BYP\w*|NR\w*|NR/SS)$")
CS_FN = re.compile(r"^(CS\d?[+-PN]?|CSP|CSN|ISNS\w*|ISEN\w*|ISENSE\w*|I?SENSE[+-PN]?|SENSE\w*|SNS\w*|SRP|SRN|"
                   r"IS[+-]|RS[+-]|IPK|ILIM_?SNS|CSA|CSB|SN[PN]|SP|SN)$")
DIODE_FN = re.compile(r"^(ANODE|[CK]ATHODE|[ACK])$")       # an ideal diode's ends, on a part of the load-switch class
POWER_SUBS = ("regulator_linear", "regulator_switching", "regulator_module", "pmic", "charger", "charge_pump",
              "load_switch", "gate_driver", "motor_driver", "led_driver")
SWITCHER_SUBS = ("regulator_switching", "regulator_module", "pmic", "gate_driver", "motor_driver", "led_driver")
LINEAR_SUBS = ("regulator_linear", "load_switch")
AMP_SUBS = ("opamp", "current_sense", "adc_dac", "battery_monitor", "audio_amp", "sensor")


def _ground_or_supply(fn, sub=None):
    """A ground or supply pin by its name; COM is a driver's ground reference, elsewhere a common terminal."""
    from haslam.circuit.roles import GND_PIN, SUPPLY_PIN
    if fn == "COM":
        return sub in ("gate_driver", "motor_driver")
    return bool(fn) and bool(GND_PIN.match(fn) or SUPPLY_PIN.match(fn))


def pin_kind(fn, sub, cls, on_ground=False):
    """The receiver kind of a victim pin from its function (fn, cleaned), its IC's subtype and the victim structure's
    class; None when the pin is no receiver (a ground, supply or output pin, or an unnamed pin on a ground net)."""
    if cls in ("crystal", "rf"):
        return "direct"
    names = [x for x in fn.split("/") if x] or [""]
    if _ground_or_supply(fn, sub) or fn and all(_ground_or_supply(x, sub) for x in names):
        return None
    if not fn:
        if on_ground:
            return None                # an unnamed pin on a ground net: nothing says it is an input
        return {"feedback": "loop" if sub in POWER_SUBS else "amplifier",
                "sense": ("loop" if sub == "charger" else "comparator") if sub in POWER_SUBS else "amplifier",
                "reference": "loop" if sub in POWER_SUBS else "amplifier"}.get(cls, "amplifier")
    power = sub in POWER_SUBS
    if sub == "load_switch" and DIODE_FN.match(fn):
        return "reverse"
    for x in [fn] + names:
        if OUTPUT_FN.match(x) and not LOOP_FN.match(x):
            return None
        if ENABLE_FN.match(x):
            return "enable" if power else "logic"
        if MONITOR_FN.match(x) and sub in ("charger", "pmic", "battery_monitor"):
            return "monitor"
        if CS_FN.match(x) and power:
            return "loop" if sub == "charger" else "comparator"
        if LOOP_FN.match(x) and (power or cls == "feedback"):
            return "loop"
        if LOGIC_FN.match(x) and not (cls in ("analog", "sense", "reference") and re.match(r"^(P[A-K]\d|P\d|GPIO|IO\d)", x)):
            # an MCU's port pin on an analog net is an ADC channel; a named control pin is logic
            return "logic"
    return "amplifier"


# ------------------------------------------------------------------------------------------------ the model
@dataclass
class Receiver:
    kind: str
    fn: str
    ref: str
    budget: Param                  # V: what may pass the receiver
    f_rx: Param | None = None      # Hz: its pole (None: none)
    own: str | None = None         # the source whose edges this pin blanks (a comparator's own converter)
    f_own: Param | None = None     # Hz: the blanking pole for that source
    basis: str = ""
    params: list = field(default_factory=list)
    room: object = None            # a controller's input pins: their room at a corner's bus voltage (haslam.excite.observe.PinRoom)
    f_sample: tuple | None = None  # (typ, lo, hi) Hz: the rate a power monitor samples at before it averages

    def at(self, s_name=None, pt=None):
        """(B, f_rx or None) for aggressor s_name at corner point pt ({(subject, name): value}; None: typical)."""
        if self.room is not None:
            return self.room.at(s_name, pt), None

        def v(p):
            if p is None:
                return None
            return p.typ if pt is None else pt.get((p.subject, p.name), p.typ)
        f = v(self.f_own) if (self.own is not None and s_name == self.own) else v(self.f_rx)
        return v(self.budget), f


def gains(f_rx, f_sw, t_i):
    """(fundamental, edge) gains of a single pole at f_rx (None: 1, 1) for a sinusoid at f_sw and a pulse of t_i."""
    if not f_rx:
        return 1.0, 1.0
    gf = 1.0 / math.sqrt(1.0 + (f_sw / f_rx) ** 2) if f_sw else 1.0
    ge = -math.expm1(-2 * math.pi * f_rx * t_i) if t_i > 0 else 0.0
    return gf, ge


def response(f_rx, f):
    """The single pole's complex response at frequencies f (numpy array): the wideband evaluator's filter."""
    import numpy as np
    if not f_rx:
        return np.ones_like(np.asarray(f, float), dtype=complex)
    return 1.0 / (1.0 + 1j * np.asarray(f, float) / f_rx)


def _pin_facts(intent, ref, fn):
    """parts.<ref>.pins.<fn> of the operating facts ({name: value | [lo, hi]}), matched on the cleaned pin name."""
    pins = (((intent or {}).get("parts") or {}).get(ref) or {}).get("pins") or {}
    for k, v in pins.items():
        if clean_fn(k) == fn and isinstance(v, dict):
            return v
    return {}


def _fact(L, subject, name, facts, key, unit, prior, basis_prior, scale=1.0):
    """A receiver parameter: facts[key] (point or [lo, hi]) when stated, else the prior (typ, lo, hi) x scale."""
    from haslam.intent.facts import interval
    if key in facts:
        typ, lo, hi = interval(facts[key], f"pins fact {key}")
        return L.add(Param(subject, name, typ, lo, hi, unit, "intent", f"the facts: pins {key}"))
    t, lo, hi = prior
    return L.add(Param(subject, name, t * scale, lo * scale, hi * scale, unit, "prior", basis_prior))


def _vdd(bd, ref):
    """The IC's supply voltage (its highest positive rail up to 5.5 V), 3.3 V when none is known."""
    vs = [v for r in (bd.ic_nodes.get(ref) or {}) if r != "g" and (v := bd.rails.get(r)) and 0 < v <= 5.5]
    return max(vs) if vs else 3.3


def _static_level(bd, brief, st, net):
    """The pin's static voltage when the circuit states it: 0 on a ground, a rail's voltage, a divider's tap."""
    if net in bd.grounds:
        return 0.0
    if net in bd.rails and bd.rails[net] is not None:
        return float(bd.rails[net])
    div = (st or {}).get("divider") or {}
    top = div.get("sense_net")
    ratio = div.get("ratio")
    if top and ratio and (st or {}).get("class") != "feedback":
        vt = bd.rails.get(top)
        if vt is None:
            vt = ((brief.get("nets") or {}).get(top) or {}).get("volts")
        if vt is not None and 0 < ratio < 1:
            return float(vt) * ratio
    return None


def build(L, o, bd, brief, st, intent, f_sw_of, cell_of):
    """The Receiver of victim observer o (its pad o.pb on net o.meta['net']), its parameters added to ledger L; None
    when the pin is no receiver. st: the victim structure; f_sw_of(ref) -> Param or None, the switching frequency of
    the converter the IC controls; cell_of(ref) -> its commutation source's name or None."""
    tok = o.pb
    ref = tok.rsplit(".", 1)[0]
    cls = o.meta.get("cls")
    net = o.meta.get("net")
    sub = (bd.part_kind.get(ref) or ("ic", None, ""))[1]
    fn = clean_fn(bd.pin_fn.get(tok, ""))
    kind = pin_kind(fn, sub, cls, on_ground=net in bd.grounds)
    if kind is None:
        return None
    S = o.name
    facts = _pin_facts(intent, ref, fn)
    label = f"{ref} {fn or tok}" + (f" ({sub})" if sub else "")
    if kind == "direct":
        b = L.add(Param(S, "rx_budget_V", o.bound, o.bound, o.bound, "V", o.src_class or "prior", o.basis))
        return Receiver(kind, fn, ref, b, basis=f"{label}: {o.basis}", params=[b])
    if kind == "logic":
        vdd = _vdd(bd, ref)
        b = _fact(L, S, "rx_budget_V", facts, "margin_V", "V", LOGIC_MARGIN,
                  f"CMOS input margin 0.3-0.5 x V_DD {vdd:g} V (JESD8 V_IL/V_IH 30/70 %, switching point ~50 %)", vdd)
        f = _rx_pole(L, S, facts)
        return Receiver(kind, fn, ref, b, f, basis=f"{label}: logic input; the spike against its threshold margin",
                        params=[p for p in (b, f) if p])
    if kind == "enable":
        rise = _fact(L, S, "rx_V_th_rise_V", facts, "V_th_rise_V", "V", ENABLE_RISE,
                     "precision enable rising threshold, the datasheet library's power ICs")
        hys = _fact(L, S, "rx_V_hys_V", facts, "V_hys_V", "V", ENABLE_HYS,
                    "precision enable hysteresis, the datasheet library's power ICs")
        vs = _static_level(bd, brief, st, net)
        if vs is None:
            t = math.sqrt(hys.typ * rise.typ)
            b = L.add(Param(S, "rx_budget_V", t, hys.lo, rise.typ, "V", "prior",
                            f"enable level unknown: margin from the hysteresis (a divider at its threshold, "
                            f"{hys.lo:g} V) to the rising threshold (held low, {rise.typ:g} V)"))
        else:
            fall = rise.typ - hys.typ
            m = (vs - fall) if vs >= rise.typ else (rise.typ - vs) if vs <= fall else min(vs - fall, rise.typ - vs)
            mlo = (vs - (rise.hi - hys.lo)) if vs >= rise.typ else (rise.lo - vs) if vs <= fall else min(vs - fall, rise.typ - vs)
            mhi = (vs - (rise.lo - hys.hi)) if vs >= rise.typ else (rise.hi - vs) if vs <= fall else m
            b = L.add(Param(S, "rx_budget_V", max(m, 1e-3), max(min(mlo, m), 1e-3), max(mhi, m, 1e-3), "V", "physics",
                            f"pin level {vs:.3g} V against the enable thresholds (rising {rise.typ:g} V, "
                            f"hysteresis {hys.typ:g} V)"))
        f = _rx_pole(L, S, facts)
        return Receiver(kind, fn, ref, b, f, basis=f"{label}: precision enable; the spike against its threshold margin",
                        params=[p for p in (rise, hys, b, f) if p])
    if kind == "monitor":
        vb = _vdd(bd, ref)
        b = _fact(L, S, "rx_budget_V", facts, "margin_V", "V", TS_MARGIN,
                  f"thermistor window margin 5-20 % of its {vb:g} V bias", vb)
        tdg = _fact(L, S, "rx_t_deglitch_s", facts, "t_deglitch_s", "s", TS_DEGLITCH,
                    "thermistor comparator deglitch, the datasheet library's chargers")
        f = L.add(Param(S, "rx_f_Hz", 1 / (2 * math.pi * tdg.typ), 1 / (2 * math.pi * tdg.hi),
                        1 / (2 * math.pi * tdg.lo), "Hz", "physics", "the deglitch as a pole, 1 / (2 pi t_dg)"))
        return Receiver(kind, fn, ref, b, f, basis=f"{label}: thermistor comparator behind its deglitch",
                        params=[tdg, b, f])
    if kind == "loop":
        div = (st or {}).get("divider") or {}
        if "V_ref_V" in facts:
            vr = _fact(L, S, "rx_V_ref_V", facts, "V_ref_V", "V", VREF_PRIOR, "")
            vrt, vrl, vrh, src, why = vr.typ, vr.lo, vr.hi, "intent", "the facts' V_ref"
        elif div.get("vref_V") and fn and re.match(r"^(V?FB|ADJ)", fn):   # the divider's tap: a switcher's FB, an LDO's ADJ
            vrt = vrl = vrh = float(div["vref_V"])
            src, why = "board", f"the divider's V_ref {vrt:g} V ({div.get('vref_source') or 'table'})"
        else:
            vrt, vrl, vrh = VREF_PRIOR
            src, why = "prior", "regulation reference of a converter pin, 0.5-1.25 V (1 V typical, as before)"
        b = L.add(Param(S, "rx_budget_V", REG_ACCURACY * vrt, REG_ACCURACY * vrl, REG_ACCURACY * vrh, "V", src,
                        f"1 % of {why}: the regulator's output accuracy class"))
        if "f_c_Hz" in facts:
            f = _fact(L, S, "rx_f_Hz", facts, "f_c_Hz", "Hz", LOOP_R, "")
        elif sub in LINEAR_SUBS or cell_of(ref) is None and sub not in SWITCHER_SUBS:
            f = None                   # a linear loop's bandwidth has no sourced prior: no credit
        else:
            fs = f_sw_of(ref)
            ft, fl, fh, fsrc = (fs.typ, fs.lo, fs.hi, fs.source) if fs is not None else (*F_SW_PRIOR, "prior")
            f = L.add(Param(S, "rx_f_Hz", LOOP_R[0] * ft, LOOP_R[1] * fl, LOOP_R[2] * fh, "Hz", "prior",
                            f"loop crossover f_sw / 20 .. f_sw / 5 (f_sw {ft / 1e6:.3g} MHz, {fsrc})"))
        return Receiver(kind, fn, ref, b, f, basis=f"{label}: regulation loop input; the pickup through the "
                        f"closed loop (a pole at the crossover) against 1 % of the reference"
                        + ("" if f else " (no stated loop bandwidth: no filter)"), params=[p for p in (b, f) if p])
    if kind == "comparator":
        from .beliefs import lookup
        rec = None if "V_cs_V" in facts else lookup(_part_text(brief, ref)).get("V_cs_V")
        th = L.add(Param(S, "rx_V_cs_V", *rec[:3], "V", "part_table", rec[3])) if rec else _fact(
            L, S, "rx_V_cs_V", facts, "V_cs_V", "V", CS_THRESHOLD, "current-sense comparator threshold, the datasheet library's controllers")
        b = L.add(Param(S, "rx_budget_V", CS_MARGIN_FRAC[0] * th.typ, CS_MARGIN_FRAC[1] * th.lo,
                        CS_MARGIN_FRAC[2] * th.hi, "V", "prior", "comparator margin 5-20 % of its threshold "
                        "(the current limit's accuracy class)"))
        tpd = _fact(L, S, "rx_t_pd_s", facts, "t_pd_s", "s", T_PD, "current-sense comparator propagation delay")
        f = L.add(Param(S, "rx_f_Hz", 1 / (2 * math.pi * tpd.typ), 1 / (2 * math.pi * tpd.hi),
                        1 / (2 * math.pi * tpd.lo), "Hz", "physics", "the comparator's delay as a pole"))
        own = None if "t_blank_s" not in facts and _hysteretic(brief, ref) else cell_of(ref)
        fo = None
        ps = [th, b, tpd, f]
        if own is not None:
            tb = _fact(L, S, "rx_t_blank_s", facts, "t_blank_s", "s", T_BLANK, "leading-edge blanking time")
            fo = L.add(Param(S, "rx_f_own_Hz", 1 / (2 * math.pi * tb.typ), 1 / (2 * math.pi * tb.hi),
                             1 / (2 * math.pi * tb.lo), "Hz", "physics", "the blanking time as a pole"))
            ps += [tb, fo]
        return Receiver(kind, fn, ref, b, f, own=own, f_own=fo, params=ps,
                        basis=f"{label}: current-sense comparator; " + (
                            "its own converter's edges are blanked" if own is not None else "no blanking of its own converter's edges is known"))
    if kind == "reverse":
        margin, delay, src, doc = _reverse(brief, ref)
        ask = "" if src == "part_table" else f"no record states {ref}'s: assumed, "
        b = (_fact(L, S, "rx_budget_V", facts, "margin_V", "V", margin, "") if "margin_V" in facts else
             L.add(Param(S, "rx_budget_V", *margin, "V", src, f"{ask}from the regulated drop to the reverse threshold: {doc}")))
        t = (_fact(L, S, "rx_t_pd_s", facts, "t_pd_s", "s", delay, "") if "t_pd_s" in facts else
             L.add(Param(S, "rx_t_pd_s", *delay, "s", src, f"{ask}from the reverse threshold to the gate being off: {doc}")))
        f = L.add(Param(S, "rx_f_Hz", *(1 / (2 * math.pi * x) for x in (t.typ, t.hi, t.lo)), "Hz", "physics",
                        "the reverse comparator's response time as a pole"))
        return Receiver(kind, fn, ref, b, f, params=[b, t, f],
                        basis=f"{label}: an ideal diode's reverse comparator; past it the gate turns off and the body diode conducts")
    # amplifier
    b = L.add(Param(S, "rx_budget_V", ANALOG_BUDGET, ANALOG_BUDGET, ANALOG_BUDGET, "V", "prior",
                    "1 mV at an analog, sense, ADC or reference input"))
    f, f_s = _rx_pole(L, S, facts), None
    if f is None:
        f, f_s = _amplifier_pole(L, S, bd, brief, ref, fn, sub, cls)
    return Receiver(kind, fn, ref, b, f, basis=f"{label}: analog input" + (
                        " behind its amplifier's bandwidth" if f else
                        f"; no bandwidth known (parts.{ref}.pins.{fn or tok}.f_bw_Hz): it sees the spike" if sub in ("opamp", "current_sense") else
                        "; a sampling input sees the spike"),
                    params=[p for p in (b, f) if p], f_sample=f_s)


def _part_text(brief, ref):
    part = next((p for p in (brief.get("parts") or {}).values() if p.get("ref") == ref), {})
    return part_text(part)


def _hysteretic(brief, ref):
    """Whether the records of a converter say that it switches where its sense voltage crosses two thresholds. Leading-edge blanking belongs to a clocked
    peak-current controller; a hysteretic one states none, so its comparator sees the converter's own edges."""
    from haslam.parts.identity import records_of
    recs = records_of(_part_text(brief, ref))
    return bool(recs) and all(re.search(r"\bhysteretic\b", r.get("summary") or "", re.I) for r in recs)


def _reverse_facts(rec):
    """((typ, lo, hi) V, (typ, lo, hi) s) of an ideal-diode controller's record: its regulated forward drop plus its reverse
    threshold (the threshold alone where it regulates none), and its reverse response time; None without either."""
    def ends(key, scale):
        p = (rec.get("params") or {}).get(key) or {}
        typ = p.get("typ") or p.get("max") or p.get("min")
        return typ and tuple(scale * (p.get(k) or typ) for k in ("typ", "min", "max"))
    drop, back, t = ends("forward_regulation_mV", 1e-3), ends("reverse_threshold_mV", 1e-3), ends("reverse_response_us", 1e-6)
    return (tuple(a + b for a, b in zip(drop, back)) if drop else back, t) if back and t else None


def _reverse(brief, ref):
    """(margin, response time, source class, document) of ideal-diode controller ref, each (typ, lo, hi): its record's, else
    REVERSE_MARGIN and REVERSE_DELAY."""
    from haslam.parts.board import record
    rec = record(_part_text(brief, ref), ("load_switch",), same=_reverse_facts)
    got = rec and _reverse_facts(rec)
    if got:
        return *got, "part_table", f"{rec.get('manufacturer', '')} {rec['mpn']} data sheet".strip()
    return REVERSE_MARGIN, REVERSE_DELAY, "prior", "the span over five ideal-diode controllers' data sheets"


def _rx_pole(L, S, facts):
    """A stated input filter (f_bw_Hz, or a deglitch t_deglitch_s as its pole), else None."""
    if "f_bw_Hz" in facts:
        return _fact(L, S, "rx_f_Hz", facts, "f_bw_Hz", "Hz", (1, 1, 1), "")
    if "t_deglitch_s" in facts:
        t = _fact(L, S, "rx_t_deglitch_s", facts, "t_deglitch_s", "s", (1, 1, 1), "")
        return L.add(Param(S, "rx_f_Hz", 1 / (2 * math.pi * t.typ), 1 / (2 * math.pi * t.hi), 1 / (2 * math.pi * t.lo),
                           "Hz", "physics", "the stated deglitch as a pole"))
    return None


# Parts of the current_sense class that are no current-sense amplifier: a comparator (INA300), instrumentation amplifiers
# and Hall sensors
NO_SENSE_AMP = re.compile(r"\b(INA(300|3(17|2[1267]|3[0-378]|5[01])|21(26|28|41)|217|23(21|22|31|32))(?!\d)|ACS7\d+)", re.I)
# A power monitor's bus: an analog amplifier has none
BUS_FN = re.compile(r"^(SDA\w*|SCL\w*|SCLK|SCK|SDI|SDO|MOSI|MISO|SMB\w*)$")


def _load_ohm(bd, brief, ref):
    """The resistors (ohm, side by side) from part ref's output pin to ground, or None. Its output: the pin named OUT, or its only
    unnamed pin (KiCad's symbols of the shunt monitors leave it so)."""
    net_of, pads_of = getattr(bd, "net_of", {}), getattr(bd, "pads_of", {})
    ohms = {p.get("ref"): (p.get("attrs") or {}).get("ohms") for p in (brief.get("parts") or {}).values() if p.get("kind") == "resistor"}
    fns = {t: clean_fn(fn) for t, fn in bd.pin_fn.items() if t.rsplit(".", 1)[0] == ref and net_of.get(t)}
    bare = [t for t, fn in fns.items() if not fn]
    out = {net_of[t] for t in ([t for t, fn in fns.items() if re.match(r"V?OUT$", fn)] or (bare if len(bare) == 1 else []))} - set(bd.grounds)
    at = {t.rsplit(".", 1)[0] for net in out for t in pads_of.get(net, ())}
    to_ground = {t.rsplit(".", 1)[0] for net in bd.grounds for t in pads_of.get(net, ())}
    g = [1.0 / ohms[r] for r in at & to_ground if ohms.get(r)]
    return 1.0 / sum(g) if g else None


def _amplifier_pole(L, S, bd, brief, ref, fn, sub, cls):
    """(Param, its sampling rate (typ, lo, hi) or None): the bandwidth of an op-amp's or a current-sense amplifier's input as
    its pole: the part's record, else, for a current-sense amplifier, the range over the recorded ones, assumed (a power
    monitor's, where its pins show a bus). What it amplifies is what its bandwidth lets through: of a spike far above it, its
    area. (None, None) for any other part, and for a pin that is no measuring input."""
    from haslam.circuit.roles import OPAMP_IN_PIN
    from haslam.circuit.structures import SENSE_IN_PIN
    if sub not in ("opamp", "current_sense") or sub == "current_sense" and not (
            SENSE_IN_PIN.match(fn) or OPAMP_IN_PIN.match(fn) if fn else cls == "sense"):
        return None, None
    from .beliefs import lookup
    text = _part_text(brief, ref)
    rec = lookup(text)
    hit, per_ohm = rec.get("f_bw_Hz"), rec.get("f_bw_ohm_Hz")
    if per_ohm:
        # its bandwidth goes as 1 / R of the resistor at its output: the sheet's figures hold at the sheet's resistors
        R = _load_ohm(bd, brief, ref)
        if R:
            return L.add(Param(S, "rx_f_Hz", *(float(f"{f / R:.6g}") for f in per_ohm[:3]), "Hz", "part_table",
                               f"at the board's {R:g} ohm load resistor, by its bandwidth times resistance: {per_ohm[3]}")), None
        return L.add(Param(S, "rx_f_Hz", *hit[:3], "Hz", "prior", f"{ref}'s load resistor sets its bandwidth and is not found on the "
                           f"board: assumed as with those of its data sheet; state parts.{ref}.pins.<pin>.f_bw_Hz ({hit[3]})")), None
    if hit:
        f_s = rec.get("f_sample_Hz")
        return L.add(Param(S, "rx_f_Hz", *hit[:3], "Hz", "part_table", hit[3])), f_s and f_s[:3]
    if sub == "opamp" or NO_SENSE_AMP.search(text):
        return None, None
    from haslam.parts.board import sense_bandwidth
    monitor = any(BUS_FN.match(clean_fn(f)) for t, f in bd.pin_fn.items() if t.rsplit(".", 1)[0] == ref)
    typ, lo, hi, n = sense_bandwidth(monitor)
    return L.add(Param(S, "rx_f_Hz", typ, lo, hi, "Hz", "prior", f"{ref}'s bandwidth, parts.{ref}.pins.<pin>.f_bw_Hz: assumed from "
                       f"the {n} recorded {'power monitors' if monitor else 'current-sense amplifiers'}")), None


def sampled(rx, sources):
    """What to add to rx's basis: the sources [(name, f_sw Param)] whose switching frequency may lie at a harmonic of the rate its
    monitor samples at, within both spreads. There the samples meet the ripple at one phase, and it does not average out."""
    if rx.f_sample is None:
        return ""
    typ, lo, hi = rx.f_sample
    at = [name for name, f in sources if f is not None and math.floor(f.hi / lo) >= max(1, math.ceil(f.lo / hi))]
    return (f"; it samples at {typ / 1e3:g} kHz ({lo / 1e3:g} to {hi / 1e3:g}): {', '.join(at)} may switch at a harmonic of that, "
            "and what it induces then does not average out as this bandwidth assumes") if at else ""


def filtered_peak(V, f, f_rx, N):
    """Peak over one period of an observer's waveform (harmonic phasors V at frequencies f, the convention of
    haslam.excite.spectrum.totals, N time points) after the receiver's single pole at f_rx."""
    import numpy as np
    spec = np.zeros(N // 2 + 1, complex)
    spec[1:len(V) + 1] = np.asarray(V) * response(f_rx, f) * (N / 2)
    return float(np.abs(np.fft.irfft(spec, n=N)).max())
