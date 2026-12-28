# SPDX-License-Identifier: GPL-3.0-or-later
"""Schematic-only operating probes for the independent corpus comparison."""
import argparse
from collections import defaultdict
from math import isclose
from pathlib import Path

from haslam.board.kicad_file import load
from start9 import save


def chips():
    vin, vout, load_A = 12., .8*(1+31.6/10), 2.
    duty = vout/vin
    # The input and output supplies share one external ground contact.
    return dict(
        title="AP62300WU synchronous buck", topology="buck", controller="U1", part="AP62300WU",
        V_in_V=vin, V_out_V=vout, I_out_A=load_A, frequency_Hz=750e3, swing_V=vin, duty=duty,
        current_A=load_A, edges_ns=[5,2,12],
        pins=dict(vin="U1.3", vout="L1.2", ground="U1.1", switch="U1.2", feedback="U1.4"),
        move="C2 U1 L1 C1", loop="C2.1 U1.3 U1.1 C2.2",
        probes=[(load_A*duty, "CST1.1", "U1.3"), (load_A, "U1.2", "L1.1"),
                (load_A, "L1.2", "CST2.1"), (load_A*(1-duty), "CST4.1", "U1.1")],
        source="https://www.diodes.com/datasheet/download/AP62300.pdf",
        assumptions=[
            "U1 AP62300WU. Nominal Vout from 0.8 V feedback and R1 31.6 kΩ, R2 10 kΩ.",
            "12 V, 2 A enabled PWM operating probe. COT frequency approximated by 750 kHz "
            "typical at 12 V in and 5 V out. The 3.328 V case is not specified at that exact frequency.",
            "Ignore ripple and dead time. Mean input current is output current times ideal duty. "
            "CST4 carries output return less input return. C2 closes the on-minus-off loop."])


def solar():
    vin, vout = 2., 1.23*(1+1000/604)
    # Constant-off-time AP3015A. Model active conversion at the continuous
    # pulsing boundary. Keep the distinct low-gain AP3015A limit, not AP3015's.
    diode, vce, peak, inductance, off = .3, .07, .1, 10e-6, 400e-9
    ripple = (vout+diode-vin)*off/inductance
    on = inductance*ripple/(vin-vce)
    active = peak-ripple/2
    duty = off/(on+off)
    load_A = active*duty
    return dict(
        title="AP3015A supply in dark-enabled operation", topology="boost", controller="U1", part="AP3015AKTR-G1",
        V_in_V=vin, V_out_V=vout, I_out_A=load_A, frequency_Hz=1/(on+off),
        swing_V=vout+diode-vce, duty=duty, current_A=active, edges_ns=[5,2,12],
        winding=dict(ref="L1", H=10e-6,
                     basis="Abracon nominal https://abracon.com/parametric/inductors/ASPI-0630LR-100M-T15"),
        pins=dict(vin="U1.5", vout="D1.C", ground="U1.2", switch="U1.1", feedback="U1.3"),
        move="U1 D1 C2 L1", loop="U1.1 D1.A D1.C C2.1 C2.2 U1.2",
        probes=[(active,"J2.1","J3.2"), (active,"J3.1","L1.2"),
                (active-load_A,"L1.1","U1.1"), (load_A,"L1.1","D1.A"), (load_A,"D1.C","J1.2"),
                (active-load_A,"U1.2","J2.2"), (load_A,"J1.1","J2.2")],
        source="https://www.diodes.com/datasheet/download/AP3015.pdf",
        assumptions=[
            "Assume dark, J3 shorted, 2 V at J2, load on J1. Q1 off. D2 blocks the solar input.",
            "Vout from 1.23 V FB, 1 MΩ / 604 kΩ. L1 nominal 10 µH per Abracon ASPI-0630LR-100M-T15.",
            "AP3015A nominal 100 mA peak limit, 400 ns fixed off, 70 mV VCEsat. Assume 0.3 V diode drop. "
            "Use off-slope ripple and mean inductor current at continuous pulsing. Ignore burst idle intervals.",
            "High node duty is off time over period. Delivery minus storage cancels L1 current. "
            "D1.A→D1.C and C2.1→C2.2 close the loop through U1 in the reverse of its on-state."])


def led():
    vin, vout, peak, inductance = 3.3, 5., .2, 4.7e-6
    load_A = vout/(1+30)/10
    active = load_A*vout/vin
    off = inductance*peak/(vout-vin)
    # Hysteretic DCM. Each triangle transfers 0.5*Ipk*toff to the output.
    frequency = 2*load_A/(peak*off)
    duty = off*frequency
    return dict(
        title="TPS61222 boost LED current source", topology="boost", controller="U1", part="TPS61222DCK",
        V_in_V=vin, V_out_V=vout, I_out_A=load_A, frequency_Hz=frequency, swing_V=vout,
        duty=duty, current_A=peak, edges_ns=[5,2,12],
        winding=dict(ref="L1", H=4.7e-6,
                     basis="Hypothetical per TI TPS61222 table 1. L1 labeled 4.7uF in the source."),
        pins=dict(vin="U1.1", vout="U1.4", ground="U1.3", switch="U1.5", feedback="U1.2"),
        move="U1 C2 C4 L1", loop="U1.4 C2.2 C2.1 U1.3",
        probes=[(active,"J1.2","L1.1"), (active,"L1.2","U1.5"),
                (load_A,"U1.4","Q1.3"), (load_A,"Q1.2","D1.2"), (load_A,"D1.1","R1.1"),
                (active-load_A,"U1.3","J1.1"), (load_A,"R1.2","J1.1")],
        source="https://www.ti.com/lit/ds/symlink/tps61222.pdf",
        assumptions=[
            "Assume 3.3 V at J1 and no J2 load. Ideal LED current from 5 V / 31 / 10 Ω. "
            "Ignore op amp, bias, divider, base and quiescent currents.",
            "L1 says 4.7uF in BOTH schematic and board. Use datasheet 4.7 µH condition only as a "
            "hypothetical interpretation for this diagnostic. Confirm inductor and saturation before use.",
            "Hysteretic boost. Approximate DCM peak by 200 mA ripple, one triangular discharge "
            "per pulse. Effective frequency from mean load and a 4.7 µH discharge slope.",
            "Duty is rectifying fraction. Model peak rectangular pulses and full-swing edges for stress "
            "comparison only. Real triangular decay, idle phase and ringing are unresolved. "
            "C2 chosen by lowest reference among the two 10 µF capacitors. C4 sharing is unknown.",
            "Delivery minus storage cancels input and SW leads. The output and return leads close "
            "through U1.4 VOUT and U1.3 GND. U1.2 FB is a sense lead, not a power contact."])


def rover():
    vin, vout, load_A = 12., .6*(1+150/20), 2.
    duty = vout/vin
    return dict(
        title="TPS51386 distribution board buck", topology="buck", controller="U1", part="TPS51386",
        V_in_V=vin, V_out_V=vout, I_out_A=load_A, frequency_Hz=600e3, swing_V=vin,
        duty=duty, current_A=load_A, edges_ns=[5,2,12],
        pins=dict(vin="U1.1", vout="L1.2", ground="U1.2", switch="U1.7", feedback="U1.4"),
        move="C3 U1 L1 C1", loop="C3.1 U1.1 U1.2 C3.2",
        probes=[(load_A*duty,"J4.1","U1.1"), (load_A,"U1.7","L1.1"), (load_A,"L1.2","J1.1"),
                (load_A*duty,"J1.4","J4.2"), (load_A*(1-duty),"J1.4","U1.2")],
        source="https://www.ti.com/lit/ds/symlink/tps51386.pdf",
        assumptions=[
            "J4 is the VESC connector. Use J4 as a bus injection fixture. This isolates the buck from "
            "the two upstream battery protection paths. Other outputs open. Ignore status LED currents.",
            "R2 150 kΩ, R3 20 kΩ, 0.6 V reference, 600 kHz typical CCM. MODE open enables power save. "
            "Use a 2 A bench load on USB supply contacts as a CCM probe, not a connector rating.",
            "C3 100 nF local supply bypass. C1 and C2 bulk sharing unknown. Use U1.2 PGND for the "
            "power return. J1.4 is the return contact. U1.10 AGND and USB shield are not load contacts."])


def filtered():
    vin, vout, load_A = 12., 5., 2.
    duty = vout/vin
    return dict(
        title="TPS54332 filtered buck contact stress test", topology="buck", controller="U1", part="TPS54332",
        V_in_V=vin, V_out_V=vout, I_out_A=load_A, frequency_Hz=1e6, swing_V=vin,
        duty=duty, current_A=load_A, edges_ns=[5,2,12],
        pins=dict(vin="U1.2", vout="L2.2", ground="U1.7", switch="U1.8", feedback="U1.5"),
        move="C3 U1 D1 L1", loop="C3.1 U1.2 U1.8 D1.1 D1.2 C3.2",
        probes=[(load_A*duty,"J1.1","U1.2"), (load_A*duty,"U1.8","L1.1"),
                (load_A*(1-duty),"D1.1","L1.1"), (load_A,"L1.2","L2.1"), (load_A,"L2.2","J3.1"),
                (load_A*duty,"J4.1","J2.1"), (load_A*(1-duty),"J4.1","D1.2")],
        source="https://www.ti.com/lit/ds/symlink/tps54332.pdf",
        assumptions=[
            "Each WAGO connector terminal J1–J4 has two physical pins. Current division unknown. "
            "Withhold pin-specific DC results when unique contacts are required.",
            "Use the named +12 V and +5 V rails and an illustrative 2 A load with 1 MHz typical CCM. "
            "The regulated node is before L2. The output test port is after L2.",
            "C3 1 µF is the smallest of the input capacitors. Ignore capacitor sharing and LED current. "
            "Rectifier carries the off-state current. D1 cathode to anode closes the difference loop."])


def lift():
    vin, vout, load_A = 12., 18., .75
    duty = vin/vout  # Fraction that Vsw is high and D1 is conducting.
    active = load_A/duty
    return dict(
        title="XL6009 adjustable boost", topology="boost", controller="U1", part="XL6009",
        V_in_V=vin, V_out_V=vout, I_out_A=load_A, frequency_Hz=400e3, swing_V=vout,
        duty=duty, current_A=active, edges_ns=[5,2,12],
        pins=dict(vin="U1.4", vout="D1.1", ground="U1.1", switch="U1.3", feedback="U1.5"),
        move="U1 D1 C3 L1", loop="U1.3 D1.2 D1.1 C3.1 C3.2 U1.1",
        probes=[(active,"J1.1","L1.1"), (active-load_A,"L1.2","U1.3"), (load_A,"L1.2","D1.2"),
                (load_A,"D1.1","J3.1"), (active-load_A,"U1.1","J2.1"), (load_A,"J4.1","J2.1")],
        source="https://www.mouser.com/datasheet/2/830/DFRobot_03312022_DF00123_DC_DC_Converter_XL60091_D-2935664.pdf",
        assumptions=[
            "12 V at J1/J2, 0.75 A at J3/J4. RV1 assumed set to 13.4 kΩ for 18 V using 1.25 V FB "
            "and R1 1 kΩ. XL6009 with EN open defaults on. Nominal oscillator 400 kHz, 320–480 kHz range.",
            "Use ideal continuous conversion with high SW duty equal to rectifying fraction. "
            "C3 1 µF ceramic closes the pulse. C4 220 µF bulk sharing unknown.",
            "Delivery minus storage current flows through D1 and C3 then U1 ground to SW. "
            "Package SW contact taken at pin 3 only. U1.6 exposed tab shares copper and may "
            "share internal switch current. The actual division is unknown."])


def protected():
    vin, vout, load_A = 12., 5., 1.
    duty = vout/vin
    return dict(
        title="LM2596S-5 buck with reverse-polarity diode", topology="buck",
        controller="U1", part="LM2596S-5", V_in_V=vin, V_out_V=vout, I_out_A=load_A,
        frequency_Hz=150e3, swing_V=vin, duty=duty, current_A=load_A, edges_ns=[5,2,12],
        pins=dict(vin="U1.1", vout="L1.2", ground="U1.3", switch="U1.2", feedback="U1.4"),
        move="C3 U1 D1 L1", loop="C3.1 U1.1 U1.2 D1.1 D1.2 C3.2",
        probes=[(load_A*duty,"J1.2","D2.2"), (load_A*duty,"D2.1","U1.1"),
                (load_A*duty,"U1.2","L1.1"), (load_A*(1-duty),"D1.1","L1.1"),
                (load_A,"L1.2","J2.1"), (load_A*duty,"J2.2","J1.1"), (load_A*(1-duty),"J2.2","D1.2")],
        source="https://www.ti.com/lit/ds/symlink/lm2596.pdf",
        assumptions=[
            "Assume 12 V after D2, 5 V fixed variant, 1 A at J2, typical 150 kHz (±15% oscillator). "
            "Ignore LED current, switch saturation and D2 drop. D2 has no specific orderable part.",
            "C3 100 nF closes the high-frequency input contour. Bulk C1 sharing is unknown. "
            "The difference loop traverses the rectifier opposite to its off-state conduction.",
            "Model D1 leads at the component mounting face on both through-hole pads. Actual "
            "solder contact and vertical lead height are uncertain. No load is assigned to U1.3."])


def shunt():
    vin, vout, load_A = 12., 24., .5
    duty = vin/vout
    active = load_A/duty
    return dict(
        title="UC3843 boost with external current shunt", topology="boost", controller="U1",
        part="UC3843", V_in_V=vin, V_out_V=vout, I_out_A=load_A,
        frequency_Hz=1.72/(1e4*1.8e-9), swing_V=vout, duty=duty, current_A=active,
        edges_ns=[5,2,12], pins=dict(vin="L1.1", vout="D1.1", ground="R13.2",
                                    switch="M1.2", feedback="U1.2"),
        move="M1 D1 C5 R13", loop="M1.2 D1.2 D1.1 C5.1 C5.2 R13.2 R13.1 M1.3",
        probes=[(active,"J1.1","F1.1"), (active,"F1.2","L1.1"),
                (active-load_A,"L1.2","M1.2"), (load_A,"L1.2","D1.2"),
                (load_A,"D1.1","J2.1"), (active-load_A,"M1.3","R13.1"),
                (active-load_A,"R13.2","J1.2"), (load_A,"J2.2","J1.2")],
        source="https://www.ti.com/lit/ds/symlink/uc3843.pdf",
        assumptions=[
            "Recognition stress only. Use 12 V input, adjust RV1 for named 24 V output, assume 0.5 A "
            "load. UC3843 nominal frequency from 1.72/(R10 × C12).",
            "R13 is 0.33 Ω between the switched transistor source and ground. Approximate operating "
            "currents by ideal duty. Ignore shunt voltage drop, LED, controller and drive losses.",
            "Delivery minus storage follows D1, C5 then R13 in reverse and M1 source to drain. "
            "All four components are through-hole. Model leads at mounting face. Package height, "
            "actual solder contact and C3/C4 sharing unresolved."])


CASES = {"chips": chips, "solar": solar, "led": led, "filtered": filtered, "rover": rover, "shunt": shunt,
         "lift": lift, "protected": protected}


def emit(data, seeds):
    info = CASES[data.name]()
    board = load(data/"start.kicad_pcb")
    pins = defaultdict(set)
    mount = {}
    for fp in board.footprints:
        for pad in fp.pads:
            if pad.number and pad.net:
                pins[f"{fp.ref}.{pad.number}"].add(pad.net)
                if pad.kind == "thru_hole":
                    mount[f"{fp.ref}.{pad.number}"] = fp.side+".Cu"

    def net(pin):
        name, = pins[pin]
        return name

    def leg(a,b):
        if net(a) != net(b) or a == b:
            raise ValueError(f"inconsistent drive {a} -> {b}")
        return [net(a), a, b]

    roles = {key:net(pin) for key,pin in info["pins"].items()}
    loads = {}
    pairs = {"feed": [], "return": []}
    for amps, a,b in info.pop("probes"):
        if not amps>0:
            raise ValueError("nonpositive drive")
        edge = leg(a,b)
        flow = loads.setdefault(edge[0], {})
        flow[a] = flow.get(a,0) + amps
        flow[b] = flow.get(b,0) - amps
        pairs["return" if edge[0]==roles["ground"] else "feed"].append(edge)
    if any(not isclose(sum(row.values()),0,abs_tol=1e-12) for row in loads.values()):
        raise ValueError("current imbalance")
    nodes = iter(info.pop("loop").split())
    drive = [leg(a,b) for a,b in zip(nodes,nodes,strict=True)]
    for left,right in zip(drive,drive[1:]+drive[:1]):
        if left[2].rsplit(".",1)[0] != right[1].rsplit(".",1)[0]:
            raise ValueError("discontinuous loop")
    switch = roles["switch"]
    if switch not in loads:
        raise ValueError("unprobed switch node")
    corners = []
    for name,ns in zip(("nominal","fast","slow"), info.pop("edges_ns"),strict=True):
        corners.append(dict(name=name, rise_s=ns*1e-9, fall_s=ns*1e-9,
                            **{k:info[k] for k in ("frequency_Hz","swing_V","duty","current_A")}))
    # Preserve the original assumption text in each archived calibration batch.
    mean = "mean" if data.name in ("solar", "led", "filtered", "rover") else "mean ideal"
    info["assumptions"] += [
        "Hard-switched diagnostic. One charge and discharge per cycle, rectangular current pulses. "
        "All edge times are assumed sensitivity cases, not vendor limits or measured waveforms.",
        f"DC probes model {mean} currents only. Quiescent, control and divider currents omitted. "
        "These conditions are not guaranteed board or component ratings."]
    node = dict(drive="bypass", corners=corners, source=info["source"], assumptions=info["assumptions"])
    plan = dict(move=info.pop("move").split(), drive=drive, rounds=2, limit=4, **pairs)
    info.update(roles)
    loop = {"drive":drive}
    contacts = {p:mount[p] for _,a,b in drive for p in (a,b) if p in mount}
    if contacts:
        loop["contact_layers"] = contacts
    for key,obj in {
        "brief": dict(title=info["title"], seeds=seeds, arms=["ordinary","r8","r9"]),
        "plan": plan, "loads": loads, "checks": {"loops":{"bypass":loop}},
        "roles": dict(compact=[switch], preserve_nets=[]),
        "operating": info,
        "switching": dict(schema="haslam.review.switching/1", nodes={switch:node})}.items():
        save(data/(key+".json"), obj)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("data", type=Path)
    p.add_argument("--seeds", type=int, nargs="+", default=[9031,9173])
    args = p.parse_args()
    emit(args.data,args.seeds)
