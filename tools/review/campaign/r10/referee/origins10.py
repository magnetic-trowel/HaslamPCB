# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Secondary direct nodal DC stress test on original and translated grids.

Use a separate directory and retain every primary score. A changed origin
cannot silently replace a primary result or affect its mesh schedule.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import math
import os
from pathlib import Path
import time

import lock10 as lock
from run10 import independent, fingerprint, read_cached, native_sources


def solve(path, board, fills, cfg, pitch, nsub, phase):
    """Solve the grounded incidence equations with a fresh sparse factorization."""
    import numpy as np
    from scipy import sparse
    from scipy.sparse.linalg import spsolve
    import fields10 as f

    f.canonical_order(board)
    board.stackup, _, _ = f.evaluate.assume_stackup(board)
    edges = f.evaluate.board_window(board)
    # Expand on both ends, so the translated grid cannot clip copper.
    window = tuple(x + (-phase if i < 2 else phase)*pitch for i,x in enumerate(edges))
    bm = f.BoardMesh(str(path), window, pitch, nsub=nsub, b=board, fills=fills, topology="check")
    conflict = {k:bm.topology[k] for k in ("splits","joins","unresolved") if bm.topology[k]}
    if bm.n_bridges:
        conflict["lumped_links"] = bm.n_bridges
    if conflict:
        return dict(unsupported=conflict)
    with f.em.Operator.temporary_kernels():
        _, maps = f.ports(bm, cfg, nsub)
    n = maps.n
    rhs = np.zeros(n.n_nodes)
    for pins in cfg["loads"].values():
        for token, amps in pins.items():
            rhs[n.term_node[token]] += amps
    components = np.unique(n.comp[rhs != 0])
    active = np.isin(n.comp, components)
    for component in components:
        active[np.flatnonzero(n.comp == component)[0]] = False
    cols = np.repeat(np.arange(n.n_br), 2)
    rows = np.column_stack((n.br_a, n.br_b)).ravel()
    signs = np.tile([1.,-1.], n.n_br)
    d = sparse.coo_matrix((signs,(rows,cols)), shape=(n.n_nodes,n.n_br)).tocsr()
    reduced = d[active]
    matrix = reduced @ sparse.diags(1/n.R) @ reduced.T
    volts = np.zeros(n.n_nodes)
    volts[active] = spsolve(matrix.tocsc(), rhs[active])
    amps = (d.T @ volts)/n.R
    power = amps**2*n.R
    watts = float(power.sum())
    if not math.isfinite(watts) or watts <= 0:
        raise ArithmeticError("nonphysical power")
    kcl = float(np.linalg.norm(d @ amps-rhs)/np.linalg.norm(rhs))
    energy = abs(float(volts @ rhs)-watts)/watts
    if not max(kcl,energy) <= math.sqrt(f.SOLVE_TOL):
        raise ArithmeticError("failed nodal closure")
    drop = {}
    for net,pins in cfg["loads"].items():
        hi = max(volts[n.term_node[k]] for k,i in pins.items() if i>0)
        lo = min(volts[n.term_node[k]] for k,i in pins.items() if i<0)
        drop[net] = float(hi-lo)
    driven = {net:loss for net,loss in maps.by_net(power).items() if net in cfg["loads"]}
    return dict(loss_W=watts, rail_W=driven, max_drop_V=max(drop.values()), kcl=kcl,
                energy_relative=energy, concentration_A_mm2=f.extrema(
                   amps, power, maps.section, n.off["v"], n.m.nets, maps.labels,
                   maps.mid)["loss_weighted_rms_A_mm2"])


def stress(path, board, fills, cfg, field):
    grids = []
    for grid in field["grids"]:
        pitch, nsub = grid["pitch_mm"], grid["nsub"]
        primary = grid["terminal"]["dc"]
        entry = dict(pitch_mm=pitch, primary_W=primary["loss_W"])
        for key,phase in (("original",0.), ("half",.5)):
            try:
                q = solve(path, board, fills, cfg, pitch, nsub, phase)
            except (ArithmeticError, ValueError, RuntimeError, KeyError) as e:
                q = dict(unsupported=str(e))
            entry[key] = q
        if "loss_W" in entry["original"]:
            entry["replay_relative"] = abs(entry["original"]["loss_W"]/entry["primary_W"]-1)
        grids.append(entry)
    return dict(grids=grids)


def worker(root, output, key, tag, test):
    independent()
    start = time.perf_counter()
    dest = output/(key+".json")
    if dest.exists():
        receipt = lock.read(dest)
        checksum = receipt.pop("sha256")
        if (lock.digest(receipt) != checksum or receipt["code"] != tag or
                receipt["job"] != key):
            raise ValueError("invalid secondary receipt")
        return "cached"
    native = read_cached(root/key, fingerprint("native"), key, "native")
    field = read_cached(root/key, fingerprint("field"), key, "field")
    if not native or not native["strict"] or not field or any(
            "terminal" not in g for g in field["grids"]):
        return "unsupported"
    path, board, fills = native_sources(root/key, native)
    result = test(path, board, fills, field["inputs"], field)
    from verify import plain
    packet = dict(job=key, code=tag, result=plain(result), seconds=time.perf_counter()-start)
    lock.write(dest, dict(packet, sha256=lock.digest(packet)))
    return packet["seconds"]


def run(root, output, workers, test, script):
    independent()
    manifest = lock.read(root/"manifest.json")
    stamp = manifest["manifest_sha256"]
    if stamp != lock.digest(manifest["rows"]):
        raise ValueError("changed primary manifest")
    timing = lock.read(root/"field-timing.json")
    if timing["manifest_sha256"] != stamp:
        raise ValueError("missing completed primary run")
    for stage in ("native","dc","field"):
        if timing["programs"][stage] != fingerprint(stage):
            raise ValueError("run against the exact primary implementation")
    tag = lock.digest([timing["programs"],lock.sha(__file__),lock.sha(script)])
    info = dict(code=tag, manifest_sha256=stamp)
    output.mkdir(exist_ok=True, parents=True)
    if (output/"source.json").exists() and lock.read(output/"source.json") != info:
        raise ValueError("use a new secondary output")
    lock.write(output/"source.json", info)
    keys = []
    for r in manifest["rows"]:
        if lock.digest(r["lock"]) != r["job"]:
            raise ValueError("changed artifact")
        if r["chosen"] and (root/r["job"]/"field.json").is_file():
            keys.append(r["job"])
    keys = list(dict.fromkeys(keys))
    with ProcessPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(worker,root,output,key,tag,test):key for key in keys}
        for i,future in enumerate(as_completed(futures),1):
            print(i, futures[future][:12], future.result(), flush=True)


def cli(test=stress, script=__file__):
    for key in ("OPENBLAS_NUM_THREADS","MKL_NUM_THREADS","HASLAM_EM_THREADS",
                "OMP_NUM_THREADS","NUMBA_NUM_THREADS"):
        os.environ[key] = "1"
    ap = argparse.ArgumentParser(description=test.__doc__)
    ap.add_argument("primary", type=Path)
    ap.add_argument("output", type=Path)
    ap.add_argument("--workers", type=int, default=1)
    args = ap.parse_args()
    run(args.primary.resolve(), args.output.resolve(), args.workers, test, script)


if __name__ == "__main__":
    cli()
