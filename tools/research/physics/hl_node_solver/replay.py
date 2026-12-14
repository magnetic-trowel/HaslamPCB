# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Replay one captured window solve (capture.py) with a chosen node-system solver and report memory, time, agreement.

    replay.py CAP.pkl VARIANT [OUT.jsonl]     VARIANT: lu (main: SuperLU) | amg | ...

Prints/appends one JSON line: stage RSS peaks (GB), seconds (operator, system, solve), COCG iterations,
lcu/rcu (stored inductance, copper dissipation) and their relative change against the captured main solution.
"""
import json
import pickle
import resource
import sys
import time

import numpy as np


def rss():
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024 / 1e9


def cur_rss():
    for ln in open("/proc/self/status"):
        if ln.startswith("VmRSS:"):
            return int(ln.split()[1]) * 1024 / 1e9


def main():
    cap, variant = sys.argv[1], sys.argv[2]
    out = sys.argv[3] if len(sys.argv) > 3 else None
    d = pickle.load(open(cap, "rb"))
    from haslam.em import solve as ES
    import nodesolvers as NS
    NS.install(ES, variant)
    import memprof as MP
    MP.install(ES)
    net = d["net"]
    I0 = d.get("I")
    d["I"] = None
    r = dict(cap=cap, variant=variant, cell=d["cell"], pitch=d["pitch"], f=d["f"], nodes=int(net.n_nodes),
             n_br=int(net.n_br), layers=len(net.m.layers), main_iters=d["iters"], main_seconds=round(d["seconds"], 2),
             main_t_factor=d["t_factor"])
    m0 = cur_rss()
    t = time.time()
    op = ES.Operator(net)
    r["t_op"] = round(time.time() - t, 2)
    m1 = cur_rss()
    r["op_GB"] = round(m1 - m0, 3)
    t = time.time()
    (v, info), = ES.potentials_many(net.m, [d["inj"]], d["f"], net=net, op=op, light=True, leak=d["leak"],
                                    skip_open=True)
    r["t_solve"] = round(time.time() - t, 2)
    r["peak_above_op_GB"] = round(rss() - m1, 3)
    r["peak_GB"] = round(rss(), 3)
    r["base_GB"] = round(m0, 3)
    if v is None:
        r["open"] = True
    else:
        I = info["I"]
        r["iters"] = info["iters"]
        r["converged"] = info["converged"]
        r["t_factor"] = info.get("t_factor")
        nl = net.off["l"]
        LI = op.L_apply(I) + net.Lc_apply(I)
        E = float(np.vdot(I[:nl], LI[:nl]).real)
        for k, (_, _, q) in enumerate(net.lump):
            if d["nonzf_L"][k]:
                E += abs(I[nl + k]) ** 2 * d["nonzf_L"][k]
        r["lcu"] = E
        r["rcu"] = float(np.sum(net.R[:nl] * np.abs(I[:nl]) ** 2))
        if d.get("lcu") is not None:
            r["dL_rel"] = (E - d["lcu"]) / d["lcu"] if d["lcu"] else None
            r["dR_rel"] = (r["rcu"] - d["rcu"]) / d["rcu"] if d["rcu"] else None
        if I0 is not None:
            r["dI_rel"] = float(np.linalg.norm(I - I0) / max(np.linalg.norm(I0), 1e-300))
        r.update(NS.stats())
    r["stages"] = {k: v for k, v in MP.report()["stages"].items()}
    s = json.dumps(r, default=float)
    print(s, flush=True)
    if out:
        with open(out, "a") as fh:
            fh.write(s + "\n")


if __name__ == "__main__":
    main()
