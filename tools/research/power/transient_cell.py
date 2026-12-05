# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""A one-loop transient of a commutation cell (prototype of a transient precise lane; ngspice through
haslam.sim.ngspice), run on the judged trials of a stored context-free search without a new field solve.

    transient_cell.py run SEARCH_DIR OUT.jsonl [--cells TAG,...]     # one line per (trial, device corner)
    transient_cell.py report OUT.jsonl [--md FILE]

The network: bus (ideal) -- L, R -- high switch -- switch node -- low switch (off, its body diode freewheels) --
ground; the inductor a current source I_off out of the switch node; C_oss (with haslam.sim.autotb's R_OSS) across
each switch; the switch node's copper capacitance to ground. The high switch turns on, then off, each in t_i
(haslam.sim.autotb's switch: its resistance sweeps log-linearly between R_on and off). From the layout, per trial:
L = L_loop and R = R_loop of the judged record (the field solve's copper share), C_sw copper = 2 loss.swnode /
(V^2 f_sw). From the device, as intervals (no vendor model): t_i (haslam.excite.params.T_I by class), C_oss = FOM /
R_on (params.FOM_RC; R_on from the trial's facts, else
haslam.excite.heat.R_ON, the evaluator's integrated-switch prior), package inductance in series
(haslam.stage.ledger's L_pkg_H class intervals; the package class is not in a trial record, so the corners span
flip-chip/QFN low to leaded high). Device corners: every interval at its low end (the hardest edge on the smallest
C and L), at its geometric mean, at its high end, each with a low-side diode without reverse recovery; and the
geometric mean with the recovery of autotb's stand-in diode ("typ+recovery").

Per trial and corner: the peak stress above the bus on either switch with the layout's L and R and with L = R = 0
(the device and package alone); their difference is the layout's share of the overshoot, to set beside the
evaluator's L_loop I_off / t_i. The energy lost over the two edges with and without the layout's L gives the
layout's switching loss per cycle, to set beside 1/2 L I_off^2 (the ratio is what haslam.stage.terms.K_DEV assumes).
The ring frequency is 1 / (2 pi sqrt(L C)) of the same values (linear ring; not measured from the waveform).
"""
import argparse
import json
import math
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


TT_STANDIN = 10e-9     # s: the body diode's transit time in haslam.sim.autotb's stand-in (haslam_body); no datasheet
#                        record has a reverse-recovery charge, so "typ+recovery" shows what that unknown alone does


def deck(V, I, L, R, c_oss, c_sw, r_on, t_i, tt=0.0):
    from haslam.sim.autotb import CELL_MODELS, R_OSS
    Lt = max(L, 1e-13)
    t_ring = 2 * math.pi * math.sqrt(Lt * (c_oss + c_sw))
    t1, hold = 20 * t_i, 30 * max(t_ring, t_i)
    t2 = t1 + t_i + hold
    end = t2 + t_i + hold
    step = min(t_i / 20, t_ring / 40)
    lines = ["* one-loop commutation cell", *CELL_MODELS,
             f"Vbus vb 0 {V:g}", f"Lloop vb n1 {Lt:g}", f"Rloop n1 hd {max(R, 1e-6):g}",
             f"Xhs hd sw ctlh haslam_sw ron={r_on:g}", f"Chs hd xh {c_oss:g}", f"Rhs xh sw {R_OSS:g}",
             f".model cell_body d is=1e-9 n=1.5 rs=0.02 tt={tt:g}", "Dls 0 sw cell_body", f"Cls sw xl {c_oss:g}", f"Rls xl 0 {R_OSS:g}", f"Csw sw 0 {max(c_sw, 1e-15):g}",
             f"Iind sw 0 {I:g}", "Bhs hs 0 V=v(hd)-v(sw)",
             f"Vctl ctlh 0 PWL(0 0 {t1:g} 0 {t1 + t_i:g} 1 {t2:g} 1 {t2 + t_i:g} 0)",
             ".option rshunt=1e12 method=gear", f".tran {step:g} {end:g} 0 {step:g}",
             ".meas tran vsw_max MAX v(sw)", ".meas tran vhs_max MAX v(hs)",
             ".control", "run", f"let ploss = -v(vb)*i(vbus) - v(sw)*{I:g}",
             "meas tran e_loss INTEG ploss", "print e_loss", ".endc", ".end"]
    return "\n".join(lines) + "\n", t_ring


def simulate(work, **kw):
    from haslam.sim import ngspice
    text, t_ring = deck(**kw)
    r = ngspice.run(text, work, ["vsw_max", "vhs_max", "e_loss"])
    if not r.ok:
        return dict(error=(r.problems or r.failed)[:3])
    return dict(peak_V=max(r.meas["vsw_max"], r.meas["vhs_max"]) - kw["V"], e_J=r.meas["e_loss"],
                f_ring_Hz=1.0 / t_ring, seconds=round(r.seconds, 2))


def corners(t_i_typ, r_on):
    """r_on: (typ, lo, hi) of the facts' R_on (haslam.intent.facts.interval), else of haslam.excite.heat.R_ON.
    C_oss = FOM / R_on over both ranges: the lowest FOM on the highest R_on is the smallest C_oss, the highest FOM
    on the lowest R_on the largest."""
    from haslam.excite.params import FOM_RC, T_I
    from haslam.stage.ledger import PRIORS
    klass = min(T_I, key=lambda k: abs(math.log(math.sqrt(T_I[k][0] * T_I[k][1]) / t_i_typ)))
    ti = T_I[klass]
    co = (FOM_RC[0] / r_on[2] * 1e-12, FOM_RC[1] / r_on[1] * 1e-12)
    lp = PRIORS["L_pkg_H"]
    pk = (min(v[0] for v in lp.values()), max(v[1] for v in lp.values()))
    g = lambda iv: math.sqrt(iv[0] * iv[1])     # noqa: E731
    typ = dict(t_i=g(ti), c_oss=g(co), l_pkg=g(pk))
    return klass, {"low": dict(t_i=ti[0], c_oss=co[0], l_pkg=pk[0]), "typ": typ,
                   "high": dict(t_i=ti[1], c_oss=co[1], l_pkg=pk[1]), "typ+recovery": dict(typ, tt=TT_STANDIN)}


def run(a):
    work = Path(os.environ.get("HASLAMQ_SCRATCH") or tempfile.mkdtemp())
    only = set(a.cells.split(",")) if a.cells else None
    for pj in sorted(Path(a.search_dir).glob("*.pareto.json")):
        tag = pj.name[:-len(".pareto.json")]
        if only and tag not in only:
            continue
        d = json.loads(pj.read_text())
        op = d.get("operating_point") or {}
        if not op.get("V") or not op.get("t_i"):
            continue
        V, f, I_off = abs(op["V"]), op["f"], op["I"] + 0.5 * (op.get("dI") or 0.0)
        parts = (d.get("facts") or {}).get("parts") or {}
        from haslam.intent.facts import interval
        from haslam.excite.heat import R_ON
        r_on = next((interval(p["R_on_ohm"], "R_on_ohm") for p in parts.values() if p.get("R_on_ohm")),
                    (R_ON[1], R_ON[0], R_ON[2]))     # without a facts value: the evaluator's own integrated-switch prior
        klass, cs = corners(op["t_i"], r_on)
        rows = [json.loads(x) for x in open(pj.with_name(tag + ".trials.jsonl"))]
        rows = [r for r in rows if isinstance(r.get("trial"), int) and r.get("fidelity") == "full"
                and (r.get("cell_row") or {}).get("L_loop_nH") and r.get("drc_excess") == 0]
        for cname, c in cs.items():
            dev = dict(V=V, I=I_off, c_oss=c["c_oss"], r_on=r_on[0], t_i=c["t_i"], tt=c.get("tt", 0.0))
            base = {}
            for r in rows:
                c_sw = 2 * (r["terms"].get("loss.swnode") or 0.0) / (V * V * f)
                key = round(c_sw * 1e15)
                if key not in base:      # the device and package alone (no layout L or R) at this copper C
                    base[key] = simulate(work / "t", L=c["l_pkg"], R=0.0, c_sw=c_sw, **dev)
                L, R = r["cell_row"]["L_loop_nH"] * 1e-9, r["cell_row"]["R_loop_mohm"] * 1e-3
                got = simulate(work / "t", L=c["l_pkg"] + L, R=R, c_sw=c_sw, **dev)
                out = dict(tag=tag, trial=r["trial"], corner=cname, klass=klass, V=V, I_off=I_off, f=f, L_H=L, R_ohm=R,
                           c_sw_F=c_sw, r_on=r_on, **c, with_layout=got, device_alone=base[key],
                           evaluator=dict(edge_V=L * I_off / op["t_i"], overshoot_V=(r["cell_row"].get("overshoot_V") or {}).get("typ"),
                                          e_J=0.5 * L * I_off ** 2, u=(r.get("limit_u") or {}).get("overshoot")))
                with open(a.out, "a") as fh:
                    fh.write(json.dumps(out, default=float) + "\n")
    return 0


def report(a):
    from haslam.stage.reference import concordance
    rows = [json.loads(x) for x in open(a.out)]
    ok = [r for r in rows if "error" not in r["with_layout"] and "error" not in r["device_alone"]]
    lines = [f"# One-loop transient against the evaluator's edge term ({len(ok)} of {len(rows)} runs converged)\n",
             "| corner | cells | trials | layout share of the peak / (L I_off / t_i at the typical t_i): median (range of "
             "cell medians) | ranking agreement with L I_off / t_i (pair-weighted) | layout peak share of the whole "
             "transient peak, median | e_layout / (1/2 L I_off^2): median (range) | f_ring MHz (range) |",
             "|---|---|---|---|---|---|---|---|"]
    med = lambda v: sorted(v)[len(v) // 2]      # noqa: E731
    for cname in ("low", "typ", "high", "typ+recovery"):
        by = {}
        for r in ok:
            if r["corner"] == cname:
                by.setdefault(r["tag"], []).append(r)
        ratio, kdev, share, fr, agree, pairs, n = [], [], [], [], 0.0, 0, 0
        for tag, rs in by.items():
            dv = [r["with_layout"]["peak_V"] - r["device_alone"]["peak_V"] for r in rs]
            ev = [r["evaluator"]["edge_V"] for r in rs]
            de = [r["with_layout"]["e_J"] - r["device_alone"]["e_J"] for r in rs]
            ratio.append(med([x / y for x, y in zip(dv, ev)]))
            kdev.append(med([x / r["evaluator"]["e_J"] for x, r in zip(de, rs)]))
            share.append(med([x / r["with_layout"]["peak_V"] for x, r in zip(dv, rs) if r["with_layout"]["peak_V"] > 0] or [0]))
            fr += [r["with_layout"]["f_ring_Hz"] for r in rs]
            c, np_ = concordance(dv, ev)
            if c is not None:
                agree += c * np_
                pairs += np_
            n += len(rs)
        if not by:
            continue
        lines.append(f"| {cname} | {len(by)} | {n} | {med(ratio):.2f} ({min(ratio):.2f}-{max(ratio):.2f}) | "
                     f"{agree / pairs if pairs else float('nan'):.3f} ({pairs} pairs) | {med(share):.2f} | "
                     f"{med(kdev):.2f} ({min(kdev):.2f}-{max(kdev):.2f}) | {min(fr) / 1e6:.0f}-{max(fr) / 1e6:.0f} |")
    text = "\n".join(lines) + "\n"
    if a.md:
        Path(a.md).write_text(text)
    print(text)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("run")
    s.add_argument("search_dir")
    s.add_argument("out")
    s.add_argument("--cells", default="")
    s = sp.add_parser("report")
    s.add_argument("out")
    s.add_argument("--md", default="")
    a = ap.parse_args(argv)
    return dict(run=run, report=report)[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
