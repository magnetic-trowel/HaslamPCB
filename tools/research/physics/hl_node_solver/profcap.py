# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Profile (memprof) and optionally capture every hot-loop window solve of one board's evaluation as a standalone linear problem.

    capture.py BOARD_ID OUTDIR     (cwd: repo root of the code to run; PYTHONPATH set by the caller)

Runs haslam.excite.evaluate in-process on the stored human layout (as ab.py one does) with
haslam.excite.hotloop's potentials_many call wrapped: each call pickles (network with lumped parts frozen at f,
the skin-corrected R it solves with, injections, f, leak) plus the baseline solution's branch currents, iterations,
time and the LU's nonzeros to OUTDIR/<k>.pkl. Results are not changed.
"""
import copy
import gzip
import os
import pickle
import shutil
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

CORPUS = Path.home() / "haslam-boards" / "boards"
STORE = Path.home() / "haslam-baselines"


def main():
    board, outdir = sys.argv[1], Path(sys.argv[2])
    dump_caps = os.environ.get("HLR_CAPTURE") == "1"
    os.environ.setdefault("HLR_DUMP", str(outdir / "memprof.json"))
    import memprof as MP
    outdir.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="hlr-", dir=os.environ.get("HASLAMQ_SCRATCH") or None))
    b = tmp / "board.kicad_pcb"
    with gzip.open(STORE / "boards" / board / "runs" / "human.537e5ef2.a0" / "output.kicad_pcb.gz", "rb") as f, \
            open(b, "wb") as g:
        shutil.copyfileobj(f, g)
    src = CORPUS / board
    for ext in (".kicad_pro", ".kicad_dru"):
        if (src / ("board" + ext)).exists():
            shutil.copy2(src / ("board" + ext), tmp / ("board" + ext))
    os.environ["HASLAM_CELL_WINDOW_GB"] = "0"
    from haslam.em import solve as ES
    from haslam.em.mesh import Lumped
    from haslam.excite import hotloop as HL
    orig_pm = ES.potentials_many
    orig_sw = HL._solve_window
    ctx = {}
    k = [0]

    def sw(path, b_, bd, s, o, win, pitch, *a, **kw):
        ctx.update(cell=s.name, pitch=pitch, win=win)
        ctx["active"] = True
        try:
            return orig_sw(path, b_, bd, s, o, win, pitch, *a, **kw)
        finally:
            ctx["active"] = False

    def pm(mesh, inj_list, f, *a, **kw):
        if not ctx.get("active"):
            return orig_pm(mesh, inj_list, f, *a, **kw)
        net = kw["net"]
        t0 = time.time()
        res = orig_pm(mesh, inj_list, f, *a, **kw)
        dt = time.time() - t0
        (v, info), = res
        print(f"solve {k[0]}: {ctx['cell']} {ctx['pitch']} f={f:g} nodes={net.n_nodes} br={net.n_br} layers={len(net.m.layers)} "
              f"subs={len(net.subs)} ny,nx={net.m.ny},{net.m.nx} iters={info.get('iters')} {dt:.1f}s t_factor={info.get('t_factor')}", flush=True)
        MP.dump(outdir / "memprof.json")
        if not dump_caps:
            k[0] += 1
            return res
        w = 2 * np.pi * f
        n2 = copy.copy(net)
        lump = []
        nonzf_L = []
        for na, nb, q in net.lump:
            if q.zf is not None:
                z = q.z(w)
                lump.append((na, nb, Lumped(q.a, q.b, R=z.real, L=z.imag / w, name=q.name)))
                nonzf_L.append(0.0)
            else:
                lump.append((na, nb, q))
                nonzf_L.append(q.L)
        m2 = copy.copy(net.m)
        m2.lumped = [q for _, _, q in lump]
        n2.m = m2
        n2.lump = lump
        n2.R = net.R.copy()
        op = info.get("op")
        dump = dict({k_: v_ for k_, v_ in ctx.items() if k_ != 'active'}, f=f, inj=inj_list[0], leak=kw.get("leak"), net=n2, nonzf_L=np.array(nonzf_L),
                    I=info.get("I"), iters=info.get("iters"), t_factor=info.get("t_factor"), seconds=dt,
                    converged=info.get("converged"), unbalanced=info.get("unbalanced"))
        if v is not None and op is not None:
            dump["lcu"] = ES.stored_inductance(net, op, info["I"])
            nl = net.off["l"]
            dump["rcu"] = float(np.sum(net.R[:nl] * np.abs(info["I"][:nl]) ** 2))
        if dump_caps:
            with open(outdir / f"{k[0]:03d}.pkl", "wb") as fh:
                pickle.dump(dump, fh, protocol=5)
        MP.dump(outdir / "memprof.json")
        print(f"captured {k[0]}: {dump['cell']} {dump['pitch']} f={f:g} nodes={net.n_nodes} br={net.n_br} iters={dump['iters']} "
              f"{dt:.1f}s lcu={dump.get('lcu')}", flush=True)
        k[0] += 1
        return res

    HL._solve_window = sw
    ES.potentials_many = pm
    MP.install(ES, HL)
    from haslam.excite import evaluate as EV
    argv = [str(b), "-o", str(outdir / "eval.json")]
    intent = src / "board.haslam_intent.json"
    if intent.exists():
        argv += ["--intent", str(intent)]
    try:
        with MP.stage("evaluate"):
            EV.main(argv)
    finally:
        MP.dump(outdir / "memprof.json")
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
