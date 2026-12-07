# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The inductor winding-resistance prior (haslam.excite.models.DCR_K): DCR = K L / a^2, K fitted on manufacturers'
series tables of shielded SMD power inductors.

    python inductor_dcr_fit.py DIR          # downloads the datasheets into DIR (an empty directory), prints the fit

Physics: one core shape scaled by a (the body's side) has L ~ N^2 a and R ~ N^2 a / a^2, so R / L ~ 1 / a^2 at any
turn count N; K = DCR a^2 / L per part. The typical DCR where a table gives typical and maximum, else its only DCR
column. a: the series' size code (SRP7028A: 7.0 mm; Murata DFE252012F: sqrt(2.5 x 2.0)). Rows that pdftotext merged
with a drawing's dimension (K more than 10x off the series' median) are dropped and printed.
Needs pdftotext (poppler-utils).
"""
from __future__ import annotations

import json
import math
import os
import re
import statistics
import subprocess
import sys
import urllib.request

BOURNS = "https://www.bourns.com/docs/Product-Datasheets/{}.pdf"
# series, side (mm), index of L and of the typical DCR among the row's numbers after the part number, DCR unit (ohm)
SPEC = [("SRN2512", 2.5, 0, 5, 1), ("SRN3015", 3.0, 0, 4, 1), ("SRN4018", 4.0, 0, 5, 1), ("SRN5040", 5.0, 0, 5, 1),
        ("SRN6045", 6.0, 0, 5, 1), ("SRN8040", 8.0, 0, 5, 1), ("SRP1038A", 10.0, 0, 4, 1e-3),
        ("SRP1050WA", 10.0, 0, 4, 1e-3), ("SRP1245A", 12.0, 0, 4, 1e-3), ("SRP1265A", 12.0, 0, 4, 1e-3),
        ("SRP2510A", 2.5, 0, 4, 1e-3), ("SRP3020TA", 3.0, 0, 4, 1e-3), ("SRP4012TA", 4.0, 0, 4, 1e-3),
        ("SRP4020TA", 4.0, 0, 4, 1e-3), ("SRP5030T", 5.0, 0, 1, 1e-3), ("SRP6060FA", 6.0, 0, 3, 1e-3),
        ("SRP6540", 6.5, 0, 1, 1e-3), ("SRP7028A", 7.0, 0, 4, 1e-3), ("SRR0604", 6.0, 0, 5, 1),
        ("SRR1050A", 10.0, 0, 3, 1), ("SRR1260", 12.0, 0, 5, 1e-3)]
MURATA = ("DFE252012F", "https://www.murata.com/-/media/webrenewal/products/inductor/chip/tokoproducts/"
          "wirewoundmetalalloychiptype/m_dfe252012f.ashx", math.sqrt(2.5 * 2.0))


def text(path):
    return subprocess.run(["pdftotext", "-layout", path, "-"], capture_output=True, text=True).stdout


def fetch(url, path):
    if not os.path.exists(path):
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=60) as r, open(path, "wb") as f:
            f.write(r.read())


def rows(d):
    out = []
    for s, a, il, idc, u in SPEC:
        p = os.path.join(d, s + ".pdf")
        fetch(BOURNS.format(s), p)
        for line in text(p).splitlines():
            m = re.match(r"\s*(" + s + r"-[0-9R]+[A-Z]*)\s+(.*)", line)
            if not m:
                continue
            nums = [float(x) for x in re.findall(r"(?<![\w.])(\d+(?:\.\d+)?)(?![\w.])",
                                                 m.group(2).replace("±", " ").replace("%", " "))]
            if len(nums) > idc:
                out.append(dict(series=s, part=m.group(1), side_mm=a, L_H=nums[il] * 1e-6, DCR_ohm=nums[idc] * u,
                                source=BOURNS.format(s)))
    s, url, a = MURATA
    p = os.path.join(d, s + ".pdf")
    fetch(url, p)
    for line in text(p).splitlines():
        # DCR column "max(typ)" in mOhm
        m = re.match(r"\s*(DFE252012F-[0-9R]+M)=P2\s+([\d.]+)\s+\S+\s+\d+\s+(\d+)\((\d+)\)", line)
        if m:
            out.append(dict(series=s, part=m.group(1), side_mm=a, L_H=float(m.group(2)) * 1e-6,
                            DCR_ohm=float(m.group(4)) * 1e-3, source=url))
    return out


def fit(rs):
    ok = []
    for s in sorted({r["series"] for r in rs}):
        g = [r for r in rs if r["series"] == s]
        for r in g:
            r["K"] = r["DCR_ohm"] / r["L_H"] * r["side_mm"] ** 2
        med = statistics.median(r["K"] for r in g)
        for r in g:
            (ok.append(r) if med / 10 <= r["K"] <= med * 10 else print("dropped (parse):", r, file=sys.stderr))
    ks = sorted(r["K"] for r in ok)
    q = {p: ks[min(len(ks) - 1, int(p * len(ks)))] for p in (0.05, 0.5, 0.95)}
    return ok, dict(n=len(ok), series=len({r["series"] for r in ok}), K_5=q[0.05], K_50=q[0.5], K_95=q[0.95],
                    sigma_ln=statistics.stdev(math.log(k) for k in ks),
                    series_median={s: statistics.median(r["K"] for r in ok if r["series"] == s)
                                   for s in sorted({r["series"] for r in ok})})


if __name__ == "__main__":
    ok, f = fit(rows(sys.argv[1]))
    print(json.dumps(f, indent=1))
