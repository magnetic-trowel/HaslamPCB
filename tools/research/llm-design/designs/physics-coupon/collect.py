# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Join the solvers' outputs into one dated prediction file, with the board files' hashes and what each comparison can decide.

    python collect.py DATE OUTDIR BOARDDIR PEEC_DIR HEAT3D.txt LABEL=EM.json[,EM.json][:TH.json] ...

PEEC_DIR holds the lines peec.py printed, in files named peec-NAME-REFINE.txt; LABEL names a haslam version, its JSON files
come from predict_haslam.py. Writes OUTDIR/predictions-DATE.json and .md.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

import structures as S
import uncertainty as U

ALPHA, AMPS, WATTS = 0.00393, 3.0, 0.5


def ipc2152(w, i, t=0.035):
    """K: Brooks and Adam's fit to IPC-2152's still-air chart, one trace, no plane term (report 13, section 3.2)."""
    return 215.3 * i ** 2 * (w / 0.0254) ** -1.15 * (t / 0.0254) ** -1


def main(date, out, boards, peec_dir, heat, *versions):
    em, th, shas = {}, {}, {}
    fine = {}
    for f in sorted(Path(peec_dir).glob("peec-*.txt")):
        name, ref = re.match(r"peec-(\w+)-([\d.]+)\.txt", f.name).groups()
        m = re.search(r"R\s+([\d.]+) mohm\s+L\s+([\d.]+) nH", f.read_text())
        if m:
            fine.setdefault(name, {})[float(ref)] = float(m.group(2))
    known = {s["name"] for s in S.structures("em")}
    fine = {n: q for n, q in fine.items() if n in known}
    for n, q in fine.items():
        em[n] = dict(independent=q[max(q)])
    for twin in ("D45", "S050R"):                       # the same copper turned or moved: equal by symmetry
        em[twin] = dict(em["S050"])
    loops = {s["name"]: s["dut"] for s in S.structures("em") if s.get("dut")}
    for n, d in loops.items():                          # L = mu0 h l / w, no fringing (tools/research/physics/rb_board_passports.py)
        if n != "SHORT":
            em[n]["plate"] = 0.4 * 3.14159 * (1.38 if d["deep"] else 0.0994) * d["length"] / d["w"]
    em["DSIDE"]["via_count"], em["DBOTH"]["via_count"] = em["DSIDE"]["independent"], em["DSIDE"]["independent"] / 2     # L / N
    mode = None
    heat_rows = {}
    for line in Path(heat).read_text().splitlines():
        if line.startswith("#"):
            mode = line[1:].strip()
        elif "{" in line:
            n, d = line.split(" ", 1)
            heat_rows.setdefault(mode, {})[n] = json.loads(d.replace("'", '"'))
    for n, d in heat_rows["film"].items():
        th[n] = dict(independent=d["rise"], independent_h10=heat_rows["h10"][n]["rise"])
        if n.startswith("T"):
            th[n]["ipc2152"] = ipc2152(1.0, AMPS)
    for v in versions:
        label, files = v.split("=", 1)
        ems, _, ths = files.partition(":")
        for f in ems.split(","):
            d = json.loads(Path(f).read_text())
            shas[label] = d["haslam"]
            for n, per in d["values"].items():
                for p, vals in per.items() if n in known else ():
                    ok = [q["L_nH"] for q in vals if q["converged"] and not q["unbalanced"]]
                    if len(ok) == len(vals):
                        em[n][f"{label}@{p}"] = ok
        if ths:
            for n, per in json.loads(Path(ths).read_text())["values"].items():
                for p, by_h in per.items():
                    c = by_h["10.0"]
                    th[n][f"{label}@{p}"] = c * AMPS ** 2 / (1 - ALPHA * c * AMPS ** 2) if n.startswith("T") else c * WATTS
    numerical = {n: abs(q[max(q)] - q[min(q)]) / q[max(q)] for n, q in fine.items() if n != "SHORT"}
    pred = dict(date=date, status="registered before any board was ordered", haslam=shas,
                boards={f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(Path(boards).glob("*.kicad_pcb"))},
                peec_refinement=fine, numerical=numerical, em=em, th=th)
    rows = pred["comparisons"] = U.report(pred)
    Path(out, f"predictions-{date}.json").write_text(json.dumps(pred, indent=1) + "\n")

    def cell(x):
        if x is None:
            return "-"
        x = x if isinstance(x, list) else [x]
        lo, hi = min(x), max(x)
        return f"{lo:.2f}" if hi - lo < 0.02 * abs(hi) else f"{lo:.2f} to {hi:.2f}"

    def away(d):
        return f"{d[0]:.0f}" if round(d[0]) == round(d[1]) else f"{d[0]:.0f} to {d[1]:.0f}"

    def table(vals, unit):
        cols = ["independent"] + sorted({k for q in vals.values() for k in q if k != "independent"})
        sig = {r["single"]: r["sigma"] for r in rows if "single" in r}
        o = [f"| Structure ({unit}) | " + " | ".join(cols) + " | bench + fab sigma |", "|---" * (len(cols) + 2) + "|"]
        return o + [f"| {n} | " + " | ".join(cell(q.get(c)) for c in cols) + f" | {sig[n]:.2f} |" for n, q in vals.items()]

    def pairs(kinds):
        sel = [r for r in rows if "pair" in r and r["pair"][0] in kinds]
        cols = sorted({k for r in sel for k in r if k not in ("pair", "independent", "sigma", "numerical") and not k.endswith("_sep")})
        o = ["| Ratio | independent | bench sigma | numerical | " + " | ".join(cols) + " |", "|---" * (len(cols) + 4) + "|"]
        for r in sel:
            o.append(f"| {r['pair']} | {r['independent']:.3f} | {r['sigma']:.3f} | {r['numerical']:.3f} | " +
                     " | ".join(f"{cell(r[c])} ({away(r[c + '_sep'])} s)" if c in r else "-" for c in cols) + " |")
        return o
    md = [f"# Registered predictions, {date}", "",
          "Scope: every number predicted for the two physics coupon boards before they were ordered. Generated by collect.py; do not edit, add a new dated file. Not here: how to measure -> [TEST.md](TEST.md); what the methods are -> [DESIGN.md](DESIGN.md).",
          "Keys: physics coupon, blind prediction, inductance, temperature rise, PEEC, haslam.em, IPC-2152", "",
          "Status: computed, nothing measured. haslam versions: " + ", ".join(f"`{k}` = {v}" for k, v in shas.items()) + ". `@0.25` is the raster pitch in mm; a range covers three alignments of the raster to the copper.",
          "Board files (sha256, first 16): " + ", ".join(f"{k} {v[:16]}" for k, v in pred["boards"].items()) + ".", "",
          "## Ratios: what the coupon decides", "", "`(n s)`: distance of a prediction from the independent one in sigma of the measured ratio and the independent value's numerical scatter together; below 3 the bench cannot tell them apart. "
          "`plate`: L = mu0 h l/w without fringing. `via_count`: inductance divided by the number of vias. `ipc2152`: one trace, no plane term.", "",
          *pairs("SDH"), "", "## Temperature-rise ratios", "", *pairs("TP"), "",
          "## Inductance at 30 MHz", "", *table(em, "nH"), "",
          "## Temperature rise: T cells at 3 A, P cells at 0.5 W", "", *table(th, "K"), ""]
    Path(out, f"predictions-{date}.md").write_text("\n".join(md))


if __name__ == "__main__":
    main(*sys.argv[1:])
