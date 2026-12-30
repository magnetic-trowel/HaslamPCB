# SPDX-License-Identifier: GPL-3.0-or-later
"""Replay a single resistive load against an immutable, already graded probe.

Reads existing probe JSONs only. Reconstructs the mesh and copper heat deposition,
never calls the gallery, selector, objective grader, or a field search.
"""
from __future__ import annotations
import argparse
import hashlib
import os
import resource
import time
from pathlib import Path
import numpy as np
from scipy import sparse
from scipy.sparse import linalg as sla
import area12 as area
import probe12 as p
from probe12 import f, g, i, l, plain


def resistive(bm, cfg, record):
    """Reassemble the pinned DC incidence problem, one ground per conductor."""
    if cfg["drives"]:
        raise ValueError("waveform heat requires another study")
    # Reuse actual terminal construction and branch indexing. No L or C solve.
    _, mapping = f.ports(bm, cfg, record["nsub"])
    n = mapping.n
    if not np.all(np.isfinite(n.R) & (n.R > 0)):
        raise ArithmeticError("invalid branch resistance")
    a, b = n.br_a, n.br_b
    conductance = 1. / n.R
    off = sparse.coo_matrix((-conductance, (a, b)), shape=(n.n_nodes, n.n_nodes)).tocsc()
    off += off.T
    graph = (off + sparse.diags(-np.asarray(off.sum(axis=1)).ravel())).tocsc()
    rhs = np.zeros(n.n_nodes)
    for loads in cfg["loads"].values():
        for pin, current in loads.items():
            rhs[n.term_node[pin]] += current
    _, groups = sparse.csgraph.connected_components(graph, directed=False)
    _, anchor = np.unique(groups, return_index=True)
    active = np.isin(groups, groups[rhs != 0])
    active[anchor] = False
    v = np.zeros_like(rhs)
    if not np.any(active):
        raise ArithmeticError("no dissipative network")
    reduced = graph[active][:, active].tocsc()
    v[active] = sla.spsolve(reduced, rhs[active], permc_spec="MMD_AT_PLUS_A")
    current = (v[a] - v[b]) * conductance
    err = np.bincount(a, current, n.n_nodes) - np.bincount(b, current, n.n_nodes) - rhs
    kcl = float(np.linalg.norm(err)/np.linalg.norm(rhs))
    power = n.R*current**2
    truth = record["terminal"]["dc"]
    by_net = mapping.by_net(power)
    assert by_net.keys() == truth["by_net_W"].keys()
    loss = float(power.sum())
    if loss <= 0 or not np.isfinite(power).all():
        raise ArithmeticError("no positive passive power")
    diff = sum(abs(by_net[k]-w) for k,w in truth["by_net_W"].items())
    values = dict(relative_kcl=kcl, relative_energy=abs(float(rhs@v)-loss)/loss,
                  original_W=truth["loss_W"], restored_W=loss,
                  relative_total_error=abs(truth["loss_W"]-loss)/loss,
                  relative_sum_net_error=diff/loss)
    if max(v for k,v in values.items() if k.startswith("relative_")) > np.sqrt(f.SOLVE_TOL):
        raise ArithmeticError("loaded network replay failed original consistency criterion")
    return power, mapping, values


def restore(bm, cfg, record):
    m = bm.m
    shape = area.laminate(bm.b)
    geom = area.Geometry(m, shape)
    settings = cfg["thermal"]
    raw, mapping, values = resistive(bm, cfg, record)
    primary_map = mapping.joule(raw)
    old = f.heat._substrate_mask(m, bm.b)
    copper = area.dissipate(geom, mapping, raw)
    parts, contacts = area.contacts(bm, geom, settings.get("part_W", {}))
    nominal = float(raw.sum() + sum(settings.get("part_W", {}).values()))
    heat = copper + parts
    assert np.allclose(heat.sum(axis=(1,2,3)), nominal, rtol=1e-11, atol=0)
    results = area.solve(m, geom, bm.b.stackup.gaps, settings["h_W_m2K"], heat)
    if "thermal" in record["terminal"]:
        peak = record["terminal"]["thermal"]["rise_K"]
    else:
        peak = None
    return dict(status="solved", surface_mm2=shape.area,
                center_surface_mm2=float(old.sum()*m.pitch**2), area_relative=geom.error,
                positive_fringe_cells=int(np.count_nonzero((primary_map>0)&(~old)[None,:,:])),
                off_center_W=float(primary_map[:, ~old].sum()),
                off_area_W=float(primary_map[:, ~geom.active].sum()),
                heater_contacts_mm2=contacts, part_W=float(parts[0].sum()), dc=values,
                original_rise_K=peak, area_weighted=results[0], equal_supported=results[1])


def code():
    return {"schema":"haslam.referee.secondary.cut-cells/1",
            "script":l.sha(__file__), "thermal":l.sha(area.__file__),
            "legacy":l.sha(f.__file__), "mesh":l.sha(g.__file__)}


def run(root, folder, dest, division=0, workers=1, limit=None):
    t0 = time.perf_counter()
    plan = g.pin(folder)
    rows = g.frozen(root,root/"audit.json")
    assert 0 <= division < workers
    unique = {rec["job"]:(row,rec) for row, rec in rows}
    dest.mkdir(parents=True,exist_ok=True)
    jobs = []
    for job,(row,rec) in sorted(unique.items()):
        for path in sorted((root/job).glob("probe-*.json")):
            if not path.name.startswith("probe-") or path.name.startswith("probe-changed"):
                continue
            data = g.readpacket(path)
            if "terminal" not in data:
                continue
            k = len(jobs)
            jobs.append((job,row,rec,path))
    complete = 0
    for job,row,rec,path in jobs[division::workers][:limit]:
        data = g.readpacket(path)
        pitch = data["pitch_mm"]
        stamp = dict(binding=code(), primary=l.sha(path), grid=data["mesh_sha256"],
                     board=rec["board"], job=job, pitch_mm=pitch,
                     original_error=data["terminal"].get("thermal_error"))
        target = dest/job/path.name
        if target.exists():
            old = g.readpacket(target)
            assert all(old[k]==v for k,v in stamp.items())
            continue
        target.parent.mkdir(exist_ok=True)
        start = time.perf_counter()
        cpu = time.process_time()
        binding, cf, _, asked = p.pages(root,folder,row,rec)
        assert data["binding"]==binding and pitch in asked and data["window_mm"]==cf["window_mm"]
        native, saved = g.entry(root,plan,row,rec)
        assert saved
        pcb, board, fills = saved
        g.normal(board,cf)
        cfg = i.inputs(row["data"],board)
        assert plain(cfg)==data["inputs"]
        bm, issues = g.mesh(pcb,board,fills,cf["window_mm"],pitch)
        assert not issues and data["mesh_sha256"]==hashlib.sha256(bm.m.lab.tobytes()+bm.m.cov.tobytes()).hexdigest()
        try:
            with f.em.Operator.temporary_kernels():
                result = restore(bm,cfg,data)
        except (ArithmeticError,ValueError) as exc:
            result = dict(status="unsupported", reason=str(exc))
        del bm, board, fills, saved
        elapsed = time.perf_counter()-start
        document = plain(dict(**stamp,**result,elapsed_s=elapsed,cpu_s=time.process_time()-cpu,
                              peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss))
        g.save(target,document)
        complete += 1
        print(complete, rec["board"], pitch, result["status"], result.get("reason",""), round(elapsed,2), flush=True)
    print("records",len(jobs),"measured",complete,"seconds",round(time.perf_counter()-t0,1))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("root",type=Path)
    parser.add_argument("plan",type=Path)
    parser.add_argument("dest",type=Path)
    parser.add_argument("--division",type=int,default=0)
    parser.add_argument("--workers",type=int,default=1)
    parser.add_argument("--limit",type=int)
    args=parser.parse_args()
    run(args.root,args.plan,args.dest,args.division,args.workers,args.limit)
