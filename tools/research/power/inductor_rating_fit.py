# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The inductor thermal-resistance prior (haslam.excite.loads.RTH_*): R_th = R_1 (a / 1 mm)^-p, fitted on the same
manufacturers' series tables as the DCR prior (inductor_dcr_fit.py), and how well the rating estimate built on it
recovers the tables' rated currents.

    python inductor_rating_fit.py DIR          # downloads the datasheets into DIR (an empty directory), prints the fit

Rating definition. Bourns (SRN, SRP, SRR: "Temperature rise 40 C at rated Irms"), Murata (DFE: "temperature rise
current", 40 C) and Coilcraft (I_rms: "40 C rise") rate a power inductor's current by its self-heating: I_rms is
the DC current that raises the part 40 K above ambient. At that current the winding dissipates I_rms^2 DCR, so each
table row gives the part's thermal resistance to its surroundings, R_th = 40 K / (I_rms^2 DCR) (typical DCR where
the table gives one, else its only DCR column; SRP6060FA's 40 C column, not its 20 C one).

Fit. ln R_th against ln a (a the body's side, the series' size code) by least squares; the residual's spread is
the prior's width. Physics: R_th = 1 / (h A) with A, the part's surface, ~ a^2 for one shape, so p near 2 (lower when
taller parts come with larger bodies).

Check. The evaluator estimates an inductor's rating with no stated one as I = sqrt(40 / (R_th(a) DCR)): with the
table's own DCR (the R_th prior alone) and with the DCR prior K L / a^2 (haslam.excite.models.DCR_K, what the
evaluator has for a part it knows only by value and footprint), each part's estimate over its table rating.
Needs pdftotext (poppler-utils).
"""
from __future__ import annotations

import json
import math
import os
import re
import statistics
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from inductor_dcr_fit import BOURNS, MURATA, fetch, text  # noqa: E402

T_RISE = 40.0
# series, side (mm), index among the row's numbers after the part number of L, the typical DCR and the 40 K I_rms,
# DCR unit (ohm)
SPEC = [("SRN2512", 2.5, 0, 5, 6, 1), ("SRN3015", 3.0, 0, 4, 6, 1), ("SRN4018", 4.0, 0, 5, 6, 1),
        ("SRN5040", 5.0, 0, 5, 6, 1), ("SRN6045", 6.0, 0, 5, 6, 1), ("SRN8040", 8.0, 0, 5, 6, 1),
        ("SRP1038A", 10.0, 0, 4, 6, 1e-3), ("SRP1050WA", 10.0, 0, 4, 6, 1e-3), ("SRP1245A", 12.0, 0, 4, 6, 1e-3),
        ("SRP1265A", 12.0, 0, 4, 6, 1e-3), ("SRP2510A", 2.5, 0, 4, 6, 1e-3), ("SRP3020TA", 3.0, 0, 4, 6, 1e-3),
        ("SRP4012TA", 4.0, 0, 4, 6, 1e-3), ("SRP4020TA", 4.0, 0, 4, 6, 1e-3), ("SRP5030T", 5.0, 0, 1, 2, 1e-3),
        ("SRP6060FA", 6.0, 0, 3, 6, 1e-3), ("SRP6540", 6.5, 0, 1, 2, 1e-3), ("SRP7028A", 7.0, 0, 4, 6, 1e-3),
        ("SRR0604", 6.0, 0, 5, 6, 1), ("SRR1050A", 10.0, 0, 3, 5, 1), ("SRR1260", 12.0, 0, 5, 6, 1e-3)]
DCR_K = (1.7e5, 2.9e5, 6.1e5)          # haslam.excite.models.DCR_K (inductor_dcr_fit.py)


def rows(d):
    out = []
    for s, a, il, idc, irms, u in SPEC:
        p = os.path.join(d, s + ".pdf")
        fetch(BOURNS.format(s), p)
        seen = set()
        for line in text(p).splitlines():
            m = re.match(r"\s*(" + s + r"-[0-9R]+[A-Z]*)\s+(.*)", line)
            if not m or m.group(1) in seen:
                continue
            nums = [float(x) for x in re.findall(r"(?<![\w.])(\d+(?:\.\d+)?)(?![\w.])",
                                                 m.group(2).replace("±", " ").replace("%", " "))]
            if len(nums) > irms:
                seen.add(m.group(1))
                out.append(dict(series=s, part=m.group(1), side_mm=a, L_H=nums[il] * 1e-6, DCR_ohm=nums[idc] * u,
                                I_rms_A=nums[irms], source=BOURNS.format(s)))
    s, url, a = MURATA
    p = os.path.join(d, s + ".pdf")
    fetch(url, p)
    for line in text(p).splitlines():
        # DCR "max(typ)" mOhm, then the saturation and the temperature-rise currents "rated(typ)"
        m = re.match(r"\s*(DFE252012F-[0-9R]+M)=P2\s+([\d.]+)\s+\S+\s+\d+\s+(\d+)\((\d+)\)\s+[\d.]+\([\d.]+\)\s+"
                     r"([\d.]+)\(([\d.]+)\)", line)
        if m:
            out.append(dict(series=s, part=m.group(1), side_mm=a, L_H=float(m.group(2)) * 1e-6,
                            DCR_ohm=float(m.group(4)) * 1e-3, I_rms_A=float(m.group(6)), source=url))
    return out


def q(xs, p):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(p * len(xs)))]


def fit(rs):
    ok = []
    for r in rs:
        if r["DCR_ohm"] > 0 and r["I_rms_A"] > 0 and r["L_H"] > 0:
            r["R_th"] = T_RISE / (r["I_rms_A"] ** 2 * r["DCR_ohm"])
            ok.append(r)
    # drop parse errors: R_th more than 4x off its series' median (a merged drawing dimension)
    keep = []
    for s in sorted({r["series"] for r in ok}):
        g = [r for r in ok if r["series"] == s]
        med = statistics.median(r["R_th"] for r in g)
        for r in g:
            (keep.append(r) if med / 4 <= r["R_th"] <= med * 4 else print("dropped (parse):", r, file=sys.stderr))
    x = [math.log(r["side_mm"]) for r in keep]
    y = [math.log(r["R_th"]) for r in keep]
    mx, my = statistics.fmean(x), statistics.fmean(y)
    b = sum((xi - mx) * (yi - my) for xi, yi in zip(x, y)) / sum((xi - mx) ** 2 for xi in x)
    a0 = my - b * mx
    res = [yi - (a0 + b * xi) for xi, yi in zip(x, y)]
    sig = statistics.stdev(res)
    out = dict(n=len(keep), series=len({r["series"] for r in keep}), R_1mm=math.exp(a0), p=-b, sigma_ln=sig,
               resid_5=q(res, 0.05), resid_95=q(res, 0.95),
               series_median_Rth={s: round(statistics.median(r["R_th"] for r in keep if r["series"] == s), 1)
                                  for s in sorted({r["series"] for r in keep})})
    # the estimate the evaluator makes: with the table's DCR (R_th prior alone) and with the DCR prior K L / a^2
    rth = lambda a: math.exp(a0) * a ** b
    own = [math.sqrt(T_RISE / (rth(r["side_mm"]) * r["DCR_ohm"])) / r["I_rms_A"] for r in keep]
    pri = [math.sqrt(T_RISE / (rth(r["side_mm"]) * DCR_K[1] * r["L_H"] / r["side_mm"] ** 2)) / r["I_rms_A"]
           for r in keep]
    for name, v in (("estimate_over_rating_with_table_DCR", own), ("estimate_over_rating_with_DCR_prior", pri)):
        out[name] = {f"q{int(p * 100)}": round(q(v, p), 3) for p in (0.05, 0.25, 0.5, 0.75, 0.95)}
        out[name]["sigma_ln"] = round(statistics.stdev(math.log(t) for t in v), 3)
    return keep, out


if __name__ == "__main__":
    keep, f = fit(rows(sys.argv[1]))
    print(json.dumps(f, indent=1))
