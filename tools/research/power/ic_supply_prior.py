# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The DC band's supply-current prior of a processor IC without a datasheet value (haslam.excite.dc.COMPUTE_A):
class values from the datasheet library's verified supply currents.

    python ic_supply_prior.py [LIBRARY]          (default $HASLAM_DATASHEETS or ~/haslam-datasheets)

Two classes, as the evaluator tells them apart (a part's pins and its subtype):
- mcu: microcontrollers and small programmable logic (kind mcu; CPLDs and FPGAs of at most 144 pins);
- processor: application processors, SoCs and large FPGAs (more than 144 pins, ball-grid parts; a Compute Module is
  its SoC with its own regulators, its input current the SoC's draw).
Per part its whole supply current (all rails) in the datasheet's typical active condition (I_supply_typ_A, verified);
a part with only a verified maximum counts at it (an upper value, marked). A static (no clock) FPGA current is a
lower value, marked. Each class: the geometric mean (the typical), its 5 / 95 % from the log-normal fit (mean
+- 1.645 sigma of ln I), n parts. Prints the class table and the parts.
"""
import glob
import json
import math
import os
import re
import statistics
import sys

PROCESSOR = re.compile(r"i\.MX ?6|MCIMX6|Compute Module|LFE5|ECP5|MPFS|Zynq|XC7", re.I)
SMALL_LOGIC = re.compile(r"iCE40|ATF15|LIF-MD|LCMXO|EPM|XC95", re.I)


def rows(lib):
    out = []
    for p in sorted(glob.glob(os.path.join(os.path.expanduser(lib), "facts", "*.json"))):
        d = json.load(open(p))
        if not d.get("identified"):
            continue
        name, kind = d.get("part") or d.get("query") or "", d.get("kind")
        cls = "processor" if PROCESSOR.search(name) else "mcu" if kind == "mcu" or SMALL_LOGIC.search(name) else None
        if cls is None:
            continue
        v = d.get("values") or {}
        t, m = v.get("I_supply_typ_A"), v.get("I_supply_max_A")
        how = None
        if isinstance(t, dict) and t.get("verified") and isinstance(t.get("typ"), (int, float)) and t["typ"] > 0:
            I, how, cond = t["typ"], "typ", t.get("condition") or t.get("conditions") or ""
        elif isinstance(m, dict) and m.get("verified") and isinstance(m.get("max"), (int, float)) and m["max"] > 0:
            I, how, cond = m["max"], "max (upper value)", m.get("condition") or m.get("conditions") or ""
        if how is None:
            continue
        if re.search(r"static", cond, re.I):
            how += ", static (lower value)"
        out.append(dict(cls=cls, part=name, I_A=I, how=how, condition=cond[:90]))
    return out


def classes(rs):
    out = {}
    for c in ("mcu", "processor"):
        ls = [math.log(r["I_A"]) for r in rs if r["cls"] == c]
        if len(ls) < 2:
            continue
        mu, sd = statistics.fmean(ls), statistics.stdev(ls)
        out[c] = dict(n=len(ls), typ_A=round(math.exp(mu), 4), lo_A=round(math.exp(mu - 1.645 * sd), 4),
                      hi_A=round(math.exp(mu + 1.645 * sd), 4), sigma_ln=round(sd, 3))
    return out


if __name__ == "__main__":
    rs = rows(sys.argv[1] if len(sys.argv) > 1 else os.environ.get("HASLAM_DATASHEETS", "~/haslam-datasheets"))
    for r in sorted(rs, key=lambda r: (r["cls"], r["I_A"])):
        print(f"{r['cls']:9s} {r['I_A'] * 1e3:8.3g} mA  {r['part'][:40]:40s} {r['how']}: {r['condition']}")
    print(json.dumps(classes(rs), indent=1))
