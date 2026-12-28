# SPDX-License-Identifier: GPL-3.0-or-later
"""Optional local guidance from actual schematic contacts. Leave benchmark files immutable."""
import argparse
import json
from pathlib import Path

from haslam.board.kicad_file import load

# Controller feedback and divider junction, then bootstrap and capacitor contacts.
# The fourth bootstrap contact is the SW pin, independently checked against the power probe.
OBSERVATIONS = {
    "chips": ("U1.4 R1.2 R2.1","U1.6 C1.1 C1.2 U1.2"),
    "solar": ("U1.3 R1.2 R2.1",""),
    "led": ("",""),
    "filtered": ("U1.5 R2.2 R3.1","U1.1 C7.2 C7.1 U1.8"),
    "rover": ("U1.4 R2.2 R3.1","U1.8 C4.1 C4.2 U1.7"),
    "lift": ("U1.5 R1.1 RV1.1",""),
    "protected": ("",""),
    "shunt": ("U1.2 R2.2 R3.2",""),
}


def observe(data):
    feedback, bootstrap = OBSERVATIONS[data.name]
    op = json.loads((data/"operating.json").read_text())
    board = load(data/"start.kicad_pcb")
    pins = {f"{f.ref}.{p.number}":p.net for f in board.footprints for p in f.pads if p.net}

    def same(*names):
        net, = {pins[k] for k in names}
        return net

    result = dict(victims=[], followers=[], source=op["source"], assumptions=[])
    if feedback:
        target = same(*feedback.split())
        if target!=op["feedback"] or target in {op[k] for k in ("ground","vin","vout","switch")}:
            raise ValueError("invalid feedback net")
        result["victims"].append(target)
        result["assumptions"].append(
            f"{feedback} share the feedback divider junction. Treat as a potentially sensitive input. "
            "Actual impedance and closed-loop susceptibility are frequency-dependent.")
    else:
        if op["feedback"]!=op["vout"]:
            raise ValueError("fixed feedback is not on the output")
        result["assumptions"].append(
            "Fixed output. Feedback is on the output supply. No distinct divider junction identified.")
    if bootstrap:
        boot, top, bottom, sw = bootstrap.split()
        follower = same(boot,top)
        if same(bottom,sw)!=op["switch"] or follower==op["switch"]:
            raise ValueError("invalid bootstrap")
        result["followers"].append(follower)
        result["assumptions"].append(
            f"{boot} and {top} are bootstrapped to {bottom} and {sw}. Assume similar common-mode slew "
            "during commutation. Relative edge timing and amplitude are unmeasured.")
    else:
        result["assumptions"].append("No external bootstrap capacitor identified.")
    receipt = data/"observations.json"
    if receipt.is_file():
        if json.loads(receipt.read_text())!=result:
            raise ValueError("conflicting existing observations")
    else:
        with receipt.open("x", encoding="utf8") as f:
            json.dump(result,f,indent=2)
            f.write("\n")
    return result


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("data", type=Path, nargs="+")
    for directory in ap.parse_args().data:
        row = observe(directory)
        print(directory.name, row["victims"], row["followers"])
