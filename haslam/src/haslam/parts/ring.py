# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""How far a half bridge of two MOSFETs rings above its bus, from their records and what drives the main switch.

    model(main, sync, driver, ohm, n, volts)          # (numbers, basis), or (None, what is missing)
    ring(numbers, V, L, I_on, I_off, didt, t_off, R)  # dict(volts, on, off, limit, recovery_A, L_total_H), V above the bus

numbers are plain floats and lists, so an evaluation can store them and a what-if can ask again. L is the board's loop in H; L_t = L + both
packages' source and drain inductance. The switch that is off stands off the bus with its output capacitance C(v), and

    1/2 L_t I_x^2 = integral from V to V + r of (v - V) C(v) dv

is the ring r in V that an excess current I_x makes in it. A quarter ring's loss exp(-pi/4 R / Z), Z = sqrt(L_t / C(V)), and the
part of L_t outside the off switch's package (its package's part is not at its terminals' copper) multiply r.

Turn-on: the synchronous switch lets go of the node. Its excess current is the root of the sum of two squares:
- what charges its output charge Q (energy E at V): the least of 2 s Q (the gate lets the current grow at s = min(dI/dt, V / L_t)),
  2 (V Q - E) / L_t (the main switch is simply on) and (I_g C / C_rss)^2 (its drain falls only as fast as I_g carries its gate-drain
  capacitance's charge away);
- its body diode's recovery current s tau (1 - exp(-I / (s tau))), charge control: tau is the one whose stored charge at the sheet's
  current and dI/dt is the sheet's Q_rr less the output charge in it.
Turn-off: the main switch lets go. The part of the current that already charges the two output capacitances as its drain reaches the bus
stops at once; the channel's part falls within the gate's time t, which drives the ring by sin(x) / x, x = t / (2 sqrt(L_t C)), or 1 / x beyond
a quarter ring. The larger of the two is the ring.

Nothing here is fitted. Against transient simulations of the makers' models (COMPARED) its median is within 1.8 at every voltage, but the spread is
wide, most of all at 48 V. The ring of a real board with a known loop has not been compared yet, so a finding from it is a warning at most.
"""
import math
import re

import numpy as np

from . import commutation
from .switches import condition, curves

# estimate / simulated peak, median (10 % - 90 %), and the share of the runs within a factor of 2: 760 transients of half bridges of discrete
# MOSFETs from the library with their makers' models, 12 to 48 V (docs/topics/rules/power/hot-loops.md, "Ring estimates compared")
COMPARED = dict(new=(1.45, 0.54, 3.37, 57), record=(0.39, 0.10, 1.00, 39), prior=(0.07, 0.01, 0.54, 11))
SETUP = "760 simulated half-bridge transients of discrete MOSFETs at 12-48 V"
FORMULA = ("ring r above the bus from 1/2 L_t I_x^2 = integral of (v - V) C_oss(v) dv; L_t the board's loop and both packages, I_x the excess "
           "current: output charge and body-diode recovery at turn-on, the current that stops at turn-off (haslam.parts.ring)")
BUILT_IN = 0.7                  # V: a silicon junction's built-in voltage, for the shape of a capacitance known at one voltage


def compared(which):
    m, lo, hi, share = COMPARED[which]
    return f"{m:g} (10-90 %: {lo:g}-{hi:g}) of the peak in {SETUP}"


def simple_basis(kind):
    """The basis of the simple estimate L I / t. kind: 'record' where the edge comes from the switch's record, 'prior' for a discrete
    switch's class range, 'integrated' for a switch inside its controller."""
    text = "ring = L I / t of the board's loop: it counts neither the other switch's output charge nor its recovery current, and reads low: "
    if kind == "integrated":
        return text + f"with a class range for t it gives {compared('prior')}; those are discrete switches, no integrated one was compared"
    return text + (f"with t from the switch's record {compared('record')}" if kind == "record" else f"with a class range for t {compared('prior')}")


def _value(record, name):
    p = record["params"].get(name) or {}
    return p.get("typ", p.get("max", p.get("min")))


def _capacitance(record, name):
    """([V], [F], how) of C_oss or C_rss against V_DS: the sheet's figure, the maker's model where it agrees with the sheet's table, else an
    abrupt junction through the table's value; None without any."""
    for how, c in curves(record, (f"{name}_vs_vds",), (f"{name}_vs_vds_model",)):
        if c.get("y") == f"{name}_pF" and len(c["points"]) > 1:
            x, y = zip(*c["points"])
            return [float(v) for v in x], [float(v) * 1e-12 for v in y], how
    p = record["params"].get(f"{name}_pF")
    v0 = p and condition(p, r"V_?DS")
    if not v0:
        return None
    top = abs(_value(record, "vds_max_V") or 2 * v0)
    x = [float(v) for v in np.linspace(0, 1, 41) ** 2 * max(top, v0)]
    return x, [_value(record, f"{name}_pF") * 1e-12 * math.sqrt((v0 + BUILT_IN) / (v + BUILT_IN)) for v in x], f"the sheet's value at {v0:g} V, abrupt junction"


def _at(c, v):
    return np.interp(v, c[0], c[1])


def _integral(y, x):
    return float(np.sum((y[1:] + y[:-1]) / 2 * np.diff(x)))


def _recovery(record, coss):
    """(tau in s of the body diode's stored charge, basis), or (None, what is missing). coss: the capacitance of one device."""
    p = record["params"].get("qrr_nC")
    if not p:
        return None, "recovery charge Q_rr"
    amps, rate = condition(p, r"I_?[FSD]\w*"), _rate(p.get("cond", ""))
    if not amps or not rate:
        return None, "the test current and dI/dt of its recovery charge Q_rr"
    volts = condition(p, r"V_?[DR][DSR]?\w*")
    q = _value(record, "qrr_nC") * 1e-9
    said = f"Q_rr {q * 1e9:.3g} nC at {amps:g} A, {rate * 1e-6:g} A/us"
    if volts:
        v = np.linspace(0, volts, 200)
        q -= _integral(_at(coss, v), v)
    else:
        said += ", test voltage not published, so its output charge is not taken off"
    if q <= 0:
        return 0.0, said + ": all of it output charge"
    lo, hi = 1e-13, 1e-5
    for _ in range(80):
        tau = math.sqrt(lo * hi)
        lo, hi = (tau, hi) if rate * tau * tau * (1 - math.exp(-amps / (rate * tau))) < q else (lo, tau)
    return tau, said


def recovery(record):
    """(tau, basis) of a MOSFET's body diode (_recovery), or None where its record does not give it."""
    c = _capacitance(record, "coss")
    got = c and _recovery(record, c)
    return got if got and got[0] is not None else None


def _rate(cond):
    """dI/dt in A/s named in a condition."""
    m = re.search(r"d[iI][FDS]?\w*\s*/\s*dt\s*[=:]?\s*[-–−]?\s*(\d+(?:\.\d+)?)\s*A/(µs|μs|us|ns)", cond)
    return float(m[1]) * (1e9 if m[2] == "ns" else 1e6) if m else None


def _on_ohm(record, supply):
    r = (_value(record, "rds_on_10V_mohm") if supply >= 9 else None) or _value(record, "rds_on_mohm")
    return r and r * 1e-3


def _package(record):
    """(H of source and drain together, typical, what is assumed or None)."""
    ls, how = commutation.source_inductance(record)
    ld = _value(record, "ld_nH") or commutation.leadless(record) and _value(record, "ld_model_nH")      # as source_inductance does
    if not ld:
        how = (how + "; " if how else "") + "drain inductance not published and not counted"
    return ls[0] + (ld or 0) * 1e-9, how


def model(main, sync, driver, ohm=None, n=(1, 1), volts=None):
    """(numbers, basis) of a half bridge, or (None, what is missing). main, sync, driver: records or None. ohm: the board's gate resistance
    (turn-on, turn-off). n: equal MOSFETs side by side at each position. volts: the driver's supply on the board."""
    lack = []
    for name, r in (("the main switch", main), ("the synchronous switch", sync)):
        if r is None:
            lack.append(f"a record of {name}")
        elif r.get("polarity", "N") != "N":
            lack.append(f"an N-channel {name[4:]}")
    if lack:
        return None, lack
    g, out = commutation.gate(main), driver and commutation.outputs(driver)
    supply = volts or (out and out["source"].volts)
    if g is None:
        lack.append(f"{main['mpn']}: gate charge from threshold to plateau")
    if not out:
        lack.append("the gate drive's strength")
    elif not supply:
        lack.append("the gate drive's supply")
    c = {"main": _capacitance(main, "coss"), "crss": _capacitance(main, "crss"), "sync": _capacitance(sync, "coss")}
    for k, r, what in (("main", main, "C_oss"), ("crss", main, "C_rss"), ("sync", sync, "C_oss")):
        if c[k] is None:
            lack.append(f"{r['mpn']}: {what}")
    tau, why = _recovery(sync, c["sync"]) if c["sync"] else (None, "recovery charge Q_rr")
    if tau is None:
        lack.append(f"{sync['mpn']}: {why}")
    ron = [_on_ohm(r, supply or 0) for r in (main, sync)]
    lack += [f"{r['mpn']}: on-resistance" for r, x in zip((main, sync), ron) if not x]
    if lack:
        return None, list(dict.fromkeys(lack))
    rg = commutation.library_rg() if g.rg is None else g.rg
    a, b = n
    r = ohm or (0.0, 0.0)
    L_main, how_main = _package(main)
    L_sync, how_sync = _package(sync)
    scale = lambda curve, k: [curve[0], [y * k for y in curve[1]]]      # noqa: E731
    d = dict(coss_main=scale(c["main"], a), crss_main=scale(c["crss"], a), coss_sync=scale(c["sync"], b), tau_s=tau,
             L_main_H=L_main / a, L_sync_H=L_sync / b, R_main_ohm=ron[0] / a, R_sync_ohm=ron[1] / b,
             gate=dict(vth_V=g.vth, dv_V=g.dv, amps=g.amps * a, supply_V=supply, on_ohm=r[0] + out["source"].ohm + rg / a,
                       off_ohm=r[1] + out["sink"].ohm + rg / a, on_A=out["source"].limit, off_A=out["sink"].limit))
    assumed = [f"{x['mpn']}: {h}" for x, h in zip((main, sync), (how_main, how_sync)) if h]
    if g.rg is None:
        assumed.append(f"{main['mpn']}: gate resistance not published, the library's median {rg:g} ohm")
    if ohm is None:
        assumed.append("no gate resistor found in the circuit, none counted")
    basis = (f"main {main['mpn']}{f' x {a}' if a > 1 else ''}, synchronous {sync['mpn']}{f' x {b}' if b > 1 else ''}: C_oss ({c['sync'][2]}), "
             f"C_rss of the main switch ({c['crss'][2]}), {why}; driven by {driver['mpn']} at {supply:g} V; packages {L_main / a * 1e9:.2g} and "
             f"{L_sync / b * 1e9:.2g} nH" + ("; assumed: " + "; ".join(dict.fromkeys(assumed)) if assumed else ""))
    return d, basis


def _rise(c, V, energy):
    """V above the bus V at which the capacitance c has taken the energy."""
    if energy <= 0:
        return 0.0
    top = max(V, 1.0)
    while True:
        d = np.linspace(0, top, 1500)
        y = d * _at(c, V + d)
        e = np.r_[0, np.cumsum((y[1:] + y[:-1]) / 2 * np.diff(d))]
        if e[-1] >= energy:
            return float(np.interp(energy, e, d))
        top *= 2


def _pulse(x):
    """A current that ends evenly over x = t w / 2 instead of at once: its share in the ring at w."""
    return 1.0 if x <= 0 else math.sin(x) / x if x < math.pi / 2 else 1 / x


def ring(m, V, L, I_on, I_off, didt, t_off, R=0.0):
    """The ring in V above the bus V. m: model's numbers. L in H and R in ohm: the board's loop. I_on, I_off: the currents in A that the main
    switch turns on and off; didt in A/s: its current's rise at turn-on; t_off in s: its current's fall at turn-off."""
    V, L, I_on, I_off, R = abs(V), max(L, 0.0), max(I_on, 0.0), abs(I_off), max(R, 0.0)
    if V <= 0:
        return dict(volts=0.0, on=0.0, off=0.0, limit=None, recovery_A=0.0, L_total_H=L)
    g = m["gate"]
    Lt = L + m["L_main_H"] + m["L_sync_H"]
    v = np.linspace(0, V, 400)

    def plateau(amps):
        x = max(amps / g["amps"], 0.0)
        return g["vth_V"] + g["dv_V"] * math.sqrt(max(x, 0.0) ** 1.5)          # the geometric mean of the two channel laws

    def drive(volts, ohm, limit):
        i = max(volts, 0.0) / ohm if ohm else math.inf
        return min(i, limit) if limit else i

    def damped(c, own, r_on):
        C = float(_at(c, V))
        Z = math.sqrt(Lt / C)
        return C, Z, math.sqrt(1 / (Lt * C)), math.exp(-math.pi / 4 * (r_on + R) / Z) * (Lt - own) / Lt
    crss = float(_at(m["crss_main"], V))
    # turn-on
    c = m["coss_sync"]
    C, Z, w, keep = damped(c, m["L_sync_H"], m["R_main_ohm"])
    cv = _at(c, v)
    Q, E = _integral(cv, v), _integral(cv * v, v)
    s = min(max(didt, 0.0), V / Lt)
    limits = dict(gate=2 * s * Q, slew=(drive(g["supply_V"] - plateau(I_on), g["on_ohm"], g["on_A"]) * C / crss) ** 2, loop=2 * (V * Q - E) / Lt)
    least = min(limits, key=limits.get)
    st = s * m["tau_s"]
    I_rr = st * (1 - math.exp(-I_on / st)) if st > 0 else 0.0
    on = _rise(c, V, Lt * (max(limits[least], 0.0) + I_rr ** 2) / 2) * keep
    # turn-off
    c = m["coss_main"]
    C, Z, w, keep = damped(c, m["L_main_H"], m["R_sync_ohm"])
    both = C + float(_at(m["coss_sync"], 0.0))
    dv = min(drive(plateau(I_off), g["off_ohm"], g["off_A"]) / crss, I_off / both)
    rest = I_off - dv * both
    I_x = (rest * _pulse(w * max(t_off, 0.0) * rest / I_off / 2) if I_off else 0.0) + dv * C
    off = _rise(c, V, Lt * I_x ** 2 / 2) * keep
    return dict(volts=max(on, off), on=on, off=off, limit=least, recovery_A=I_rr, L_total_H=Lt)
