# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Evaluate the M0 full-load orbit for the proposed 3.32 V circuit."""
import json
from itertools import product
from math import isfinite, isclose
from pathlib import Path

from reference import Buck
from intake import intake,read_json


def brief(path=None):
    with (Path(path) if path else Path(__file__).with_name("buck-332.json")).open(encoding="utf-8-sig") as f:
        return read_json(f)


def evaluate(study,reply=None):
    request = intake(study,reply)
    r, c = study["required"], study["candidate"]
    if (study["schema"] != "haslam.buck-study/1" or not study["brief"] or not c["source"]
            or r["topology"] != "single_nonisolated_synchronous_buck"):
        raise ValueError("unsupported study")
    lo, hi = r["vin_V"]
    v, p = r["vout_nominal_V"], r["power_out_W"]
    parts = {item["id"]: item for item in c["branches"]}
    if len(parts) != len(c["branches"]):
        raise ValueError("duplicate reference")
    for ref, nodes in dict(L1=["SW", "VOUT"], R1=["VOUT", "DIV"], R2=["DIV", "FB"],
                           R3=["FB", "GND"], C6=["VOUT", "GND"], C7=["VOUT", "GND"]).items():
        if ref not in parts or parts[ref]["nodes"] != nodes:
            raise ValueError("unsupported reference circuit")
    low, ref, high = c["feedback_V"]
    t = c["resistor_tolerance"]
    freq, fractions, caps = c["frequency_Hz"], c["inductance_fraction"], c["effective_cout_F"]
    if not (0 <= t < 1 and v < lo < hi and low <= ref <= high and len(freq) == 3 and fractions and caps):
        raise ValueError("invalid study range")
    for item in parts.values():
        for key in ("H", "ohm", "F", "rating_V"):
            if key in item and not (isfinite(item[key]) and item[key] > 0):
                raise ValueError("invalid component")
    if not all(isfinite(x) and x > 0 for x in [lo, hi, v, p, low, ref, high, *freq, *fractions, *caps]):
        raise ValueError("invalid study quantity")
    ratio = (parts["R1"]["ohm"]+parts["R2"]["ohm"])/parts["R3"]["ohm"]
    if not isclose(ref*(1+ratio), v):
        raise ValueError("nominal feedback mismatch")
    line = [lo, (lo+hi)/2, hi]
    load = p/v
    L = parts["L1"]["H"]

    def orbit(vin, f, scale, cap):
        b = Buck(vin, v, load, L*scale, cap, f)
        d = b.duty
        return dict(vin_V=vin, frequency_Hz=f, inductance_H=L*scale, effective_cout_F=cap,
                    duty=d, valley_A=b.state(0)[0], peak_A=b.state(d)[0],
                    ripple_Vpp=b.state((1+d)/2)[1]-b.state(d/2)[1])

    return dict(intake=request,status="ideal_full_load_only", load_A=load,
                divider_only_V=[low*(1+ratio*(1-t)/(1+t)), high*(1+ratio*(1+t)/(1-t))],
                nominal=[orbit(x, freq[1], 1, max(caps)) for x in line],
                sensitivity=[orbit(*x) for x in product(line, freq, fractions, caps)],
                unresolved=study["unresolved"])


if __name__ == "__main__":
    from argparse import ArgumentParser
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--study',help='study JSON, defaults to buck-332.json')
    parser.add_argument('--intake',action='store_true',help='request missing inputs before simulation')
    parser.add_argument('--answers',help='cumulative intake reply JSON')
    args = parser.parse_args()
    study = brief(args.study)
    reply = brief(args.answers) if args.answers else None
    result = intake(study,reply) if args.intake else evaluate(study,reply)
    print(json.dumps(result,indent=2,allow_nan=False))
