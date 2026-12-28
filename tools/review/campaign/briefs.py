# SPDX-License-Identifier: GPL-3.0-or-later
"""Frozen diagnostic probes, not rated operating conditions. Run before the campaign."""
from pathlib import Path
import json
import random

from haslam.board.kicad_file import load

# each test leg is a terminal pair. Positive current enters copper.
TESTS = {
    "analog1": ("LM397 comparator", "C1 U2 R3 R4", "C1.2 U2.5 U2.2 C1.1", ".01 J1.1 U2.5 .01 U2.2 J1.2"),
    "usb1": ("ATtiny85 USB", "C1 U1", "C1.1 U1.8 U1.4 C1.2", ".02 J1.4 U1.8 .02 U1.4 J1.1"),
    "buck5": ("TPS5430 buck", "C1 D1 U1 L1", "C1.2 U1.7 U1.8 D1.1 D1.2 C1.1", ".1 J1.1 U1.7 .62 L1.1 J2.4 .62 J2.1 D1.2 .62 D1.1 L1.2"),
    "buck6": ("TPS565201 buck", "C10 U7 L1", "C10.1 U7.3 U7.1 C10.2", ".25 J4.1 U7.3 1 U7.2 L1.1 .5 L1.2 J3.1 .5 L1.2 J3.2 .5 J3.5 U7.1 .5 J3.6 U7.1"),
    "analog2": ("TL074 audio", "C4 U1", "C4.1 U1.4 U1.11 C4.2", ".02 J5.2 U1.4 .02 U1.11 J5.1"),
    "linear": ("L7812 regulator", "C1 U3 C2", "C1.1 U3.1 U3.2 C1.2", ".25 D1.1 U3.1 .25 U3.3 J2.2 .25 J2.1 U3.2"),
    "down1": ("LM2596 buck", "C1 U1 D1 L1", "C1.1 U1.1 U1.2 D1.1 D1.2 C1.2", ".5 Input_12vDC1.1 U1.1 1 U1.2 L1.1 1 L1.2 Output_5vDC1.1 1 Output_5vDC1.2 D1.2"),
    "up3": ("MT3608 boost", "U1 D1 C2 L1", "U1.1 D1.2 D1.1 C2.1 C2.2 U1.2", ".5 J1.1 L1.1 .5 L1.2 U1.1 .2 D1.1 J2.1 .5 U1.2 J1.2"),
    "up1": ("MC34063 boost", "U1 D1 C4 L1", "U1.1 D1.2 D1.1 C4.1 C4.2 U1.2", ".3 L1.2 U1.1 .3 U1.7 L1.1 .15 D1.1 C4.1 .3 U1.2 J1.2"),
    "power0": ("TP4056 charger", "U2 C3 C4", "C3.1 U2.1 U2.2 C3.2", ".4 J1.A9 U3.4 .4 U3.5 J2.2 .4 U3.3 J1.A12 .05 U2.5 J3.1"),
    "motor": ("IR2101 motor", "Q1 Q2 U8", "J1.2 Q1.2 Q1.3 Q2.2 Q2.3 J1.1", "1 J1.2 Q1.2 1 Q1.3 Q2.2 1 Q2.3 J1.1"),
    "usb2": ("CH340C USB", "C3 U1 U2", "C3.1 U1.16 U1.1 C3.2", ".02 U2.2 U1.16 .02 U1.1 U2.1"),
}
ARMS = ["ordinary", "measure", "suggest", "combined"]
SEEDS = [211, 347, 569]


def freeze(root):
    jobs = []
    for name in TESTS:
        d = root / "data" / name
        b = load(d / "start.kicad_pcb")
        pins = {f"{f.ref}.{p.number}": p.net for f in b.footprints for p in f.pads}

        def leg(a, z):
            if not pins[a] or pins[a] != pins[z]:
                raise ValueError((name, a, z, pins[a], pins[z]))
            return [pins[a], a, z]

        title, group, loop, probe = TESTS[name]
        terms = iter(loop.split())
        drive = [leg(a, z) for a, z in zip(terms, terms, strict=True)]
        move = group.split()
        loads = {}
        probes = iter(probe.split())
        for amps, a, z in zip(probes, probes, probes, strict=True):
            net = leg(a, z)[0]
            flow = loads.setdefault(net,{})
            flow[a] = flow.get(a,0) + float(amps)
            flow[z] = flow.get(z,0) - float(amps)
        plan = dict(move=move, drive=drive, rounds=2, limit=4)
        for net, flow in loads.items():
            a = next(k for k, v in flow.items() if v > 0)
            z = next(k for k, v in flow.items() if v < 0)
            plan.setdefault("return" if net == "GND" else "feed", []).append(leg(a, z))
        for key, obj in dict(brief=dict(title=title, seeds=SEEDS, arms=ARMS), loads=loads,
                             checks={"loops":{"bypass":{"drive":drive}}}, plan=plan).items():
            (d / (key + ".json")).write_text(json.dumps(obj))
        for seed in SEEDS:
            for arm in ARMS:
                jobs.append(f"{name}-{seed}-{arm}")
    random.Random(710).shuffle(jobs)
    (root / "manifest.json").write_text(json.dumps(jobs, indent=1))


if __name__ == "__main__":
    freeze(Path.cwd())
