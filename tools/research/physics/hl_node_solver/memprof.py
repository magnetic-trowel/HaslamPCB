# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Stage-by-stage memory profile of the hot-loop window solves (research instrumentation, not for main).

install(ES, HL, EV) wraps the solver's stages with labels; a sampler thread reads VmRSS every 5 ms and keeps, per
label, the peak RSS and the RSS at the stage's entry. Labels nest (a stack); the innermost one gets the sample.
report() returns the per-stage table plus the sizes of the objects each stage left (sizes()).
"""
import json
import os
import threading
import time
from contextlib import contextmanager

import numpy as np
import scipy.sparse as sp

_stack = ["start"]
_peak = {}            # label -> peak RSS (bytes) while it was the innermost label
_entry = {}           # label -> list of RSS at entry
_dur = {}             # label -> seconds
_sizes = []           # (label, {name: bytes})
_timeline = []        # (t, rss, label) every 0.5 s
_wcall = [0]          # peak RSS of the window solve in progress
_t0 = time.time()
# research guard: the process ends itself (exit 3, profile dumped) above this RSS (the shared host's 30 GB job rule)
KILL_GB = float(os.environ.get("HLR_KILL_GB", "28"))
# dry mode: a window solve over this many nodes records its sizes and is refused (MemoryError: the evaluator then
# coarsens it), so a board's windows can be listed without solving the big ones
DRY_NODES = int(os.environ.get("HLR_DRY_NODES", "0"))
DUMP = os.environ.get("HLR_DUMP")


def cur():
    with open("/proc/self/statm") as fh:
        return int(fh.read().split()[1]) * 4096


def _sampler():
    last = 0.0
    while True:
        r = cur()
        lab = _stack[-1]
        if r > KILL_GB * 1e9:
            if DUMP:
                dump(DUMP)
            print(f"memprof: RSS {r / 1e9:.1f} GB over {KILL_GB} GB in stage {lab}: exit", flush=True)
            os._exit(3)
        if r > _peak.get(lab, 0):
            _peak[lab] = r
        if "window" in _stack and r > _wcall[0]:
            _wcall[0] = r
        t = time.time() - _t0
        if t - last > 0.5:
            _timeline.append((round(t, 1), r, lab))
            last = t
        time.sleep(0.005)


threading.Thread(target=_sampler, daemon=True).start()


@contextmanager
def stage(lab):
    if lab == "window":
        e0 = cur()
        _wcall[0] = e0
        n0 = len(_sizes)
        try:
            with _stage(lab):
                yield
        finally:
            pre = [s for l_, s in _sizes[n0:] if l_ == "precond"]
            _sizes.append(("window_call", dict(entry=e0, peak=_wcall[0], nodes=max((s["nodes"] for s in pre), default=0),
                                              lu_nnz=max((s["lu_nnz"] for s in pre), default=0),
                                              Zn_nnz=max((s["Zn_nnz"] for s in pre), default=0),
                                              n_br=max((s["n_br"] for s in pre), default=0),
                                              layers=max((s["layers"] for s in pre), default=0),
                                              all_nodes=max((s["all_nodes"] for s in pre), default=0))))
        return
    with _stage(lab):
        yield


@contextmanager
def _stage(lab):
    _entry.setdefault(lab, []).append(cur())
    _stack.append(lab)
    t = time.time()
    try:
        yield
    finally:
        _dur[lab] = _dur.get(lab, 0.0) + time.time() - t
        _stack.pop()
        # the sample in flight belongs to the parent from here on
        r = cur()
        if r > _peak.get(_stack[-1], 0):
            _peak[_stack[-1]] = r


def nbytes(x, seen=None, depth=0):
    seen = seen if seen is not None else set()
    if id(x) in seen or depth > 4:
        return 0
    seen.add(id(x))
    if isinstance(x, np.ndarray):
        return x.nbytes if x.base is None else 0
    if sp.issparse(x):
        return sum(getattr(x, a).nbytes for a in ("data", "indices", "indptr", "row", "col") if hasattr(x, a))
    if isinstance(x, dict):
        return sum(nbytes(v, seen, depth + 1) for v in x.values())
    if isinstance(x, (list, tuple)):
        return sum(nbytes(v, seen, depth + 1) for v in x)
    if hasattr(x, "__dict__") and depth < 2:
        return sum(nbytes(v, seen, depth + 1) for v in vars(x).values())
    return 0


def record(lab, **objs):
    _sizes.append((lab, {k: nbytes(v) for k, v in objs.items()}))


def report():
    out = dict(stages={}, sizes=_sizes, timeline=_timeline[-4000:])
    for lab in set(_peak) | set(_entry):
        e = _entry.get(lab) or [0]
        out["stages"][lab] = dict(peak_GB=round(_peak.get(lab, 0) / 1e9, 3), entry_max_GB=round(max(e) / 1e9, 3),
                                  n=len(e), seconds=round(_dur.get(lab, 0.0), 1))
    return out


def dump(path):
    with open(path, "w") as fh:
        json.dump(report(), fh, default=float)


def _precond(self, patch=None):
    """haslam.em.solve.System._precond with stage labels (same code as main at 21f58276)."""
    import time as _t
    from haslam.em import solve as ES
    from haslam import budget
    PATCH = ES.PATCH
    net, op, w = self.net, self.op, self.w
    rows, cols, vals = [], [], []
    C0 = {}
    b = patch or PATCH
    cut = PATCH - b
    dense = 0
    with stage("zn_blocks"):
        for o in ("x", "y"):
            C0[o] = np.zeros((len(net.subs), len(net.subs), 2 * b - 1, 2 * b - 1))
            for (r, q), c in op.centre[o].items():
                C0[o][r, q] = c[cut:c.shape[0] - cut, cut:c.shape[1] - cut] if cut else c
        for o in ("x", "y"):
            f = net.fil[o]
            a0 = net.off[o]
            n = len(f["a"])
            if not n:
                continue
            key = (f["j"] // b) * (net.m.nx // b + 1) + f["i"] // b
            order = np.argsort(key, kind="stable")
            ks = key[order]
            starts = np.r_[0, np.nonzero(np.diff(ks))[0] + 1]
            sizes = np.diff(np.r_[starts, n])
            for size in np.unique(sizes):
                grp = starts[sizes == size]
                idx = order[grp[:, None] + np.arange(size)[None]]
                ss, jj, ii = f["s"][idx], f["j"][idx], f["i"][idx]
                dj = jj[:, None, :] - jj[:, :, None] + b - 1
                di = ii[:, None, :] - ii[:, :, None] + b - 1
                B = 1j * w * C0[o][ss[:, :, None], ss[:, None, :], dj, di]
                B[:, np.arange(size), np.arange(size)] += self.zdiag[a0 + idx]
                if net.Lc_off is not None:
                    ll = net.layer_of_sub[ss]
                    stack = ((ll[:, :, None] == ll[:, None, :]) & (jj[:, :, None] == jj[:, None, :])
                             & (ii[:, :, None] == ii[:, None, :]))
                    stack[:, np.arange(size), np.arange(size)] = False
                    B += 1j * w * stack * f["Lc"][idx][:, :, None]
                Bi = np.linalg.inv(B * self.kap)
                dense += int(grp.shape[0]) * int(size) ** 3
                gi = a0 + idx
                rows.append(np.repeat(gi, size, axis=1).ravel())
                cols.append(np.tile(gi, (1, size)).ravel())
                vals.append(Bi.ravel())
        for o in ("v", "l"):
            lo = net.off[o]
            hi = net.off["l"] if o == "v" else net.n_br
            if hi > lo:
                d = self.zdiag[lo:hi].copy()
                if o == "v":
                    d = d + 1j * w * np.diag(op.Lv)
                rows.append(np.arange(lo, hi)), cols.append(np.arange(lo, hi)), vals.append(1 / (self.kap * d))
        record("zn_blocks", rows=rows, cols=cols, vals=vals)
    with stage("zn_csr"):
        self.Zn_inv = sp.csr_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))),
                                    shape=(net.n_br, net.n_br))
        del rows, cols, vals
    budget.charge("em_precond", dense)
    with stage("sn"):
        Sn = (self.DT @ self.Zn_inv @ self.D).tocsc()
    record("sn", Zn_inv=self.Zn_inv, Sn=Sn, D=self.D, DT=self.DT)
    t = _t.time()
    with stage("factor"):
        self.lu = (ES.NodeAMG(Sn, ES.TOL) if ES.NODE_SOLVER.get() == "amg" else ES.splu_node_system(Sn))
    self.t_factor = _t.time() - t
    lu = self.lu
    record("factor", lu=(lu.L, lu.U) if hasattr(lu, "L") and sp.issparse(lu.L) else getattr(lu, "ml", None),
           nnz=np.zeros(0))
    _sizes[-1][1]["lu_nnz"] = int(getattr(lu, "nnz", None) or lu.L.nnz + lu.U.nnz)
    _sizes[-1][1]["nodes"] = int(Sn.shape[0])
    _sizes[-1][1]["Sn_nnz"] = int(Sn.nnz)
    _sizes[-1][1]["Zn_nnz"] = int(self.Zn_inv.nnz)
    _sizes[-1][1]["n_br"] = int(net.n_br)
    budget.charge("em_factor", getattr(self.lu, "nnz", None) or self.lu.L.nnz + self.lu.U.nnz)


def wrap(obj, name, lab, after=None):
    f = getattr(obj, name)

    def g(*a, **kw):
        with stage(lab):
            r = f(*a, **kw)
        if after:
            after(a, r)
        return r
    g.__wrapped__ = f
    setattr(obj, name, g)


def install(ES, HL=None, EV=None):
    if hasattr(ES, "BlockInverse"):
        def after(a, r):
            sy = a[0]
            _sizes.append(("precond", dict(Zn_inv=sy.Zn_inv.nbytes, lu_nnz=int(getattr(sy.lu, "nnz", 0)),
                                           nodes=int(sy.nfree), n_br=int(sy.net.n_br), Zn_nnz=int(sy.Zn_inv.nnz),
                                           layers=len(sy.net.m.layers), all_nodes=int(sy.net.n_nodes))))
        wrap(ES.System, "_precond", "precond", after)
        wrap(ES.BlockInverse, "schur", "sn")
        wrap(ES, "splu_node_system", "factor")
        if hasattr(ES, "NodeAMG"):
            wrap(ES.NodeAMG, "__init__", "factor")
    else:
        ES.System._precond = _precond
    s_init = ES.System.__init__

    def sys_init(self, op, f):
        if DRY_NODES and "window" in _stack and op.net.n_nodes > DRY_NODES:
            _sizes.append(("dry", dict(nodes=int(op.net.n_nodes), n_br=int(op.net.n_br), ny=op.net.m.ny, nx=op.net.m.nx,
                                       subs=len(op.net.subs), layers=len(op.net.m.layers), pitch=op.net.m.pitch, f=f)))
            raise MemoryError(f"dry: {op.net.n_nodes} nodes")
        with stage("system"):
            s_init(self, op, f)
    ES.System.__init__ = sys_init
    wrap(ES.System, "solve_many", "cocg")
    if hasattr(ES.System, "_incidence"):
        wrap(ES.System, "_incidence", "incidence")
    o_init = ES.Operator.__init__

    def op_init(self, net):
        with stage("operator"):
            o_init(self, net)
        record("operator", kernels=getattr(self, "_full_kh", None), Lv=self.Lv)
    ES.Operator.__init__ = op_init
    n_init = ES.Network.__init__

    def net_init(self, m):
        with stage("network"):
            n_init(self, m)
        record("network", net={k: v for k, v in vars(self).items() if k != "m"}, mesh=vars(m))
    ES.Network.__init__ = net_init
    wrap(ES, "stored_inductance", "lcu")
    if HL is not None:
        wrap(HL, "_solve_window", "window")
        wrap(HL, "cell_rows", "cell_rows")
        from haslam.em import kicad as KI
        wrap(KI.BoardMesh, "__init__", "boardmesh")
