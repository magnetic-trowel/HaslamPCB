# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Bilinear transfer work of the driven and reciprocal copper solutions."""
import math
import numpy as np


def check_probe(observations, sources, probe):
    """Require both solved bands from each requested source, even for a partial run."""
    measured = {ob["scope"]["source"] for ob in observations if ob["id"] == "pickup.peak"
                and ob["scope"].get("observer") == probe and not ob.get("open")
                and not ob.get("invalid") and not ob.get("invalid_why")
                and all("net_work_ohm" in ob.get("transfer", {}).get(band, {}) for band in ("fund", "edge"))}
    if measured != set(sources):
        raise ArithmeticError(f"unresolved transfer probe {probe} for {sorted(set(sources) ^ measured)}")


def copper_labels(mesh, net):
    """Mesh net indices in the solver's x, y, via branch order."""
    labels = []
    for axis in ("x", "y"):
        fil = net.fil[axis]
        labels.append(mesh.lab[net.layer_of_sub[fil["s"]], fil["j"], fil["i"]])
    labels.append(np.array([mesh.lab[a] for land in net.via_nodes
                            for (_, a), (_, b) in zip(land, land[1:])
                            if net.node[a] != net.node[b]], dtype=np.int64))
    ids = np.concatenate(labels)
    if len(ids) != net.off["l"] or np.any(ids < 0) or np.any(ids >= len(mesh.nets)):
        raise ArithmeticError("unresolved copper branch ownership")
    return ids


def by_net(names, ids, test, voltage):
    """Signed reciprocal work grouped on the receiving side, without conjugation."""
    terms = test[:len(ids)] * voltage[:len(ids)]
    totals = (np.bincount(ids, weights=terms.real, minlength=len(names)) +
              1j * np.bincount(ids, weights=terms.imag, minlength=len(names)))
    if not np.isfinite(totals).all():
        raise ArithmeticError("invalid net transfer")
    return {name: [float(z.real), float(z.imag)] for name, z in zip(names, totals) if z}


def stitch_gradients(mesh, system, drive, reciprocal, sites):
    """Complex dZ/dG for a weak top-to-bottom shunt at each proposed land.

    Use the same reference for the two potentials. An actual plated via
    changes the field and geometry and still requires a refilled solve.
    """
    net = system.net

    def potential(x, node):
        k = system.free_idx[node]
        return 0j if k < 0 else x[net.n_br + k] / system.kap

    out = []
    for site in sites:
        x, y, name = site["x"], site["y"], site["net"]
        row = dict(x=x, y=y, net=name)
        out.append(row)
        j, i = mesh.cell(x, y)
        if not (0 <= j < mesh.ny and 0 <= i < mesh.nx) or len(mesh.layers) < 2:
            row["unresolved"] = "outside mesh or single layer"
            continue
        ends = [(layer, j, i) for layer in (0, len(mesh.layers)-1)]
        if any(mesh.lab[c] < 0 or mesh.nets[mesh.lab[c]] != name for c in ends):
            row["unresolved"] = "missing landing"
            continue
        a, b = (net.node[c] for c in ends)
        if min(a, b) < 0 or net.comp[a] != net.comp[b]:
            row["unresolved"] = "independent references"
            continue
        dv = potential(drive, a) - potential(drive, b)
        adj = potential(reciprocal, a) - potential(reciprocal, b)
        dz = -dv * adj
        if not np.isfinite(dz):
            raise ArithmeticError("invalid stitch gradient")
        row["dZ_dG_ohm2"] = [float(dz.real), float(dz.imag)]
    return out


def work(mesh,net,op,f,source_rows,observers,patterns,*,detail=False,system=None,sites=()):
    from haslam.em.solve import potentials_many
    probes=[o for o in observers if o.kind=="victim"]
    if not probes:
        return
    currents=[{p:v for p,v in patterns[o.name,f].items() if p in net.term_node} for o in probes]
    adj=potentials_many(mesh,currents,f,net=net,op=op,light=True,system=system)
    stop=net.off["l"]
    ids = copper_labels(mesh, net) if detail else None
    for _,info in source_rows:
        if not info.get("converged") or info["unbalanced"]:
            continue
        current=info["I"]
        flux=op.L_apply(current)
        if net.Lc_off is not None:
            flux+=net.Lc_off @ current
        flux+=net.Lc*current
        terms=info.setdefault("signed",{})
        for o,(_,other) in zip(probes,adj):
            if other["unbalanced"] or not other["converged"]:
                raise ArithmeticError("unresolved reciprocal transfer "+o.name)
            test=other["I"]
            if detail:
                if sites:
                    info.setdefault("stitches", {})[o.name] = stitch_gradients(mesh, system, info["x"], other["x"], sites)
                info.setdefault("net_work", {})[o.name] = dict(
                    shared=by_net(mesh.nets, ids, test, net.R * current),
                    magnetic=by_net(mesh.nets, ids, test, 2j * math.pi * f * flux))
            terms[o.name]=(test[:stop] @ (net.R[:stop]*current[:stop]),
                           2j*math.pi*f*(test @ flux),
                           test[stop:] @ (info["sys"].zdiag[stop:]*current[stop:]))


def report(terms,ideal,z):
    r,m,lumped=terms
    parts=dict(shared=r,magnetic=m,redistribution=lumped-ideal)
    residual=z-sum(parts.values())
    if not np.isfinite(residual):
        raise ArithmeticError("invalid adjoint closure")
    parts["residual"]=residual
    return {k:[float(v.real),float(v.imag)] for k,v in parts.items()}
