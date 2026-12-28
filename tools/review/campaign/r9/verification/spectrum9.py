# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent prescribed-current wideband check on approved pilot boards."""
from __future__ import annotations

import argparse
from pathlib import Path
from time import perf_counter

import numpy as np

import cold8
import measure9
import verify


def distribution(c, hs, n=4095):
    k = np.arange(1, n+1)
    freq = k * c["frequency_Hz"]
    d = c["duty"]
    a, b = c["rise_s"], c["fall_s"]
    amps = c["current_A"]
    # Integrate a trapezoid over one period. D refers to mid-edge crossings.
    # The two linear ramps have mean square 1/3 of the pulse amplitude.
    ac2 = amps**2 * (d*(1-d) - (a+b)*c["frequency_Hz"]/6)
    terms = np.sinc(freq*a) - np.sinc(freq*b) * np.exp(-2j*np.pi*k*d)
    rms2 = (np.abs(terms) * amps / (np.pi*k))**2 / 2
    if ac2 <= 0:
        raise ValueError("invalid trapezoid")
    R = [dict(R_mohm=x["watts"]*1e3, f_MHz=x["Hz"]/1e6) for x in hs]
    assert len(R) >= 3
    total = measure9.pulse_loss(c,R,n)
    prefix = {}
    for order in (1,3,5,9,20,50,199,799,4095):
        if order > n:
            continue
        partial = measure9.pulse_loss(c, R, order)
        prefix[order] = dict(rms2=float(rms2[:order].sum()), fraction_ac=partial/total,
                             fraction_rms2=float(rms2[:order].sum()/ac2), pulse_W=partial)
    return dict(ac2_A2=ac2, ac2_harmonics_A2=float(rms2.sum()),
                fundamental_rms_A=float(np.sqrt(rms2[0])), pulse_W=total,
                via_sqrt_tail_W=measure9.pulse_loss(c,R[:3],n), cumulative=prefix)


def study(folder, pitch, nsub=2, all_nets=False):
    path = folder / "native" / "board.kicad_pcb"
    e = cold8.read(folder / "evidence.json")
    if verify.sha(path) != e["native"]["refilled_sha256"]:
        raise ValueError("unsealed input")
    cfg = e["config"]
    b, fills = measure9.read_board(path)
    b, model = measure9.model_board(b, cfg)
    b.stackup, _, _ = measure9.evaluate.assume_stackup(b)
    bm = measure9.BoardMesh(str(path), measure9.evaluate.board_window(b), pitch,
                           nsub=nsub, b=b, fills=fills)
    orders = (1,3,5,9,20,50)
    raw = measure9.terminals(bm, cfg, orders, nsub=nsub, all_nets=all_nets)
    for sw, row in raw["drives"].items():
        row["weights"] = distribution(cfg["points"]["nominal"][sw], row["harmonics"])
    return verify.plain(dict(source=verify.sha(path), model=model, orders=orders, nsub=nsub,
                             all_nets=all_nets, mesh=bm.m.pitch, topology=bm.topology, **raw))


def main(index, cache, out, arm, pitches, nsub, all_nets):
    out.mkdir(parents=True, exist_ok=True)
    for pitch in pitches:
        for row in cold8.read(index)["candidates"]:
            if row["arm"] != arm:
                continue
            tag = f'{row["board"]}-{row["seed"]}-{row["code"][:8]}-{pitch}-{nsub}-{int(all_nets)}'
            p = out/(tag+".json")
            if p.exists():
                continue
            s = perf_counter()
            try:
                z = study(cache/row["code"], pitch, nsub, all_nets)
            except Exception as exc:
                print(tag, "unresolved", repr(exc), flush=True)
                continue
            z["elapsed_s"] = perf_counter()-s
            cold8._write(p, z)
            for sw, drive in z["drives"].items():
                w = drive["weights"]
                print(tag, sw, [round(h["watts"]*1000,3) for h in drive["harmonics"]],
                      "extended", round(w["pulse_W"]*1000,4),
                      "from-5f", round(w["via_sqrt_tail_W"]*1000,4),
                      "seconds", round(z["elapsed_s"],2), flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("index", type=Path)
    cli.add_argument("cache", type=Path)
    cli.add_argument("out", type=Path)
    cli.add_argument("--arm", default="r8-input")
    cli.add_argument("--pitch-mm", type=float, nargs="+", default=(.2, .15))
    cli.add_argument("--nsub", type=int, default=2)
    cli.add_argument("--all-nets", action="store_true")
    args = cli.parse_args()
    main(args.index, args.cache, args.out, args.arm, args.pitch_mm, args.nsub, args.all_nets)
