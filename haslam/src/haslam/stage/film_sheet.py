# SPDX-License-Identifier: GPL-3.0-or-later
"""Experimental single-layer fixed-current sheet with distributed contact films."""
import numpy as np
import shapely as sh
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import splu

from haslam.materials import RHO_CU_OHM_MM
from haslam.physics.copper_sheet import _triangles


def _weights(tri, nodes, xy, grad, pad):
    """Integrate linear basis functions over clipped contact area in mm²."""
    x, y, u, v = pad.bounds
    ix = np.flatnonzero(((tri.max(1) >= (x, y)) & (tri.min(1) <= (u, v))).all(1))
    pieces = sh.intersection(sh.polygons(tri[ix]), pad)
    area = sh.area(pieces)
    keep = area > 0
    ix = ix[keep]
    center = sh.get_coordinates(sh.centroid(pieces[keep]))
    bary = np.einsum("ijk,ik->ij", grad[ix], center - tri[ix, 0])
    bary[:, 0] += 1
    a = np.bincount(nodes[ix].ravel(), (area[keep, None] * bary).ravel(), minlength=len(xy))
    if a.min() < -1e-10 or not np.isclose(a.sum(), pad.area, rtol=1e-6, atol=1e-10):
        raise ValueError("contact outside copper or unresolved")
    return np.maximum(a, 0)


class FilmSheet:
    """One connected copper polygon including lands, keyed by physical pad ID.

    Use mm, A, ohms and ohm mm². Each pad is an independent equipotential
    terminal connected to the sheet by a mass-lumped Robin boundary.
    Input resistivity is a scenario, never inferred from layout alone.
    """

    def __init__(self, polygon, pads, *, thickness_mm, pitch_mm, refine=False):
        if (polygon.geom_type != "Polygon" or polygon.is_empty or not polygon.is_valid
                or not 0 < thickness_mm < np.inf or not 0 < pitch_mm < np.inf
                or len(pads) < 2 or not all(pads)):
            raise ValueError("invalid sheet or contacts")
        union = sh.union_all(list(pads.values()))
        if any(p.is_empty or not p.is_valid or p.area <= 0 for p in pads.values()) or (
                sum(p.area for p in pads.values()) - union.area > 1e-10):
            raise ValueError("empty or overlapping contacts")
        tri = _triangles(polygon, pitch_mm)
        if refine:
            # Split all shared edges identically, preserving the clipped boundary.
            a, b, c = tri.transpose(1, 0, 2)
            ab, bc, ca = (a + b) / 2, (b + c) / 2, (c + a) / 2
            tri = np.concatenate([np.stack(t, axis=1) for t in
                                  [(a, ab, ca), (b, bc, ab), (c, ca, bc), (ab, bc, ca)]])
        xy, inv = np.unique(tri.reshape(-1, 2), axis=0, return_inverse=True)
        self.nodes = inv.reshape(-1, 3)
        edge = np.roll(tri, -1, axis=1) - np.roll(tri, 1, axis=1)
        det = np.linalg.det(tri[:, 1:] - tri[:, :1])
        if np.any(abs(det) < 1e-15):
            raise ValueError("degenerate triangle")
        self.area = abs(det) / 2
        self.aspect = (edge**2).sum(2).max(1) / abs(det)
        self.grad = edge[:, :, ::-1] * [1., -1.] / det[:, None, None]
        self.sigma = 1. / RHO_CU_OHM_MM
        self.thickness = thickness_mm
        k = self.grad @ self.grad.transpose(0, 2, 1)
        k *= (self.area * self.sigma * thickness_mm)[:, None, None]
        i, j = np.broadcast_arrays(self.nodes[:, :, None], self.nodes[:, None, :])
        self.ids = tuple(pads)
        n = len(xy)
        self.size = n + len(pads)
        self.sheet = coo_matrix((k.ravel(), (i.ravel(), j.ravel())),
                                shape=(self.size, self.size)).tocsc()
        self.contact = []
        for name, pad in pads.items():
            w = _weights(tri, self.nodes, xy, self.grad, pad)
            ix = np.flatnonzero(w > 0)
            if len(ix) < 3:
                raise ValueError("unresolved pad")
            self.contact.append((ix, w[ix]))

    def solve(self, loads, *, rho, window_mm2=.25):
        """Factor once per film. Report worst fixed-area RMS sheet density.

        The window is an upper bound over any region of that area, allowing
        disconnected triangles. It is not a pointwise ampacity rating.
        """
        if (not loads or any(set(row) != set(self.ids) for row in loads)
                or not 0 < window_mm2 <= self.area.sum()):
            raise ValueError("unmatched terminals or area")
        amps = np.array([[row[k] for row in loads] for k in self.ids], float)
        if (not np.isfinite(amps).all() or np.any(abs(amps.sum(0)) > 1e-10)
                or np.any(amps.max(0) <= 0)):
            raise ValueError("undriven or unbalanced state")
        n = self.size - len(self.ids)
        if not 0 < rho < np.inf:
            raise ValueError("invalid contact resistivity")
        i = np.concatenate([ix for ix, _ in self.contact])
        j = np.repeat(np.arange(n, self.size), [len(ix) for ix, _ in self.contact])
        w = np.concatenate([a for _, a in self.contact])
        g = w / rho
        film = coo_matrix((np.r_[g, g, -g, -g],
                           (np.r_[i, j, i, j], np.r_[i, j, j, i])), shape=self.sheet.shape)
        rhs = np.zeros((self.size, len(loads)))
        rhs[n:] = amps
        v = np.zeros_like(rhs)
        v[1:] = splu((self.sheet + film)[1:, 1:]).solve(rhs[1:])
        delta = v[j] - v[i]
        field = np.einsum("tij,tis->tjs", self.grad, v[self.nodes])
        density2 = (field**2).sum(1) * self.sigma**2
        copper = self.area @ density2 * self.thickness / self.sigma
        contact = g @ (delta**2)
        power = (amps * v[n:]).sum(0)
        if (not np.isfinite(v).all() or np.any(power <= 0)
                or not np.allclose(power, copper + contact, atol=1e-12, rtol=1e-6)
                or np.max(abs((self.sheet + film) @ v - rhs)) > 1e-6):
            raise ArithmeticError("unresolved current or energy balance")
        starts = np.cumsum([0] + [len(ix) for ix, _ in self.contact[:-1]])
        land_area = np.add.reduceat(w, starts)
        joint = np.add.reduceat(g[:, None] * delta**2, starts, axis=0)
        contact_rms = np.sqrt(joint / (rho * land_area[:, None]))
        for s in range(len(loads)):
            order = np.argsort(-density2[:, s])
            area = self.area[order]
            share = np.diff(np.minimum(window_mm2, np.r_[0., area.cumsum()]))
            rms = np.sqrt(share @ density2[order, s] / window_mm2)
            yield dict(loss_mW=power[s]*1000, copper_mW=copper[s]*1000,
                       contact_mW=contact[s]*1000, drop_mV=np.ptp(v[n:, s])*1000,
                       rms_A_mm2=rms, peak_A_mm2=np.sqrt(density2[:, s].max()),
                       rms_contact_A_mm2=dict(zip(self.ids, contact_rms[:, s])),
                       peak_element_mm2=self.area[order[0]],
                       peak_aspect=self.aspect[order[0]],
                       terminal_mV=dict(zip(self.ids, v[n:, s]*1000)))


def terminal_changes(before, after, loads):
    """Report signed changes in absolute source-sink drops in mV.

    Caller must match physical lands, mesh settings, material and excitation.
    A smaller rail maximum alone cannot establish every branch improved.
    """
    if (not loads or set(before) != set(loads) or set(after) != set(loads)
            or not np.isfinite([*loads.values(), *before.values(), *after.values()]).all()
            or abs(sum(loads.values())) > 1e-10 or min(loads.values()) >= 0
            or max(loads.values()) <= 0):
        raise ValueError("unmatched or invalid contact state")
    changes = []
    for src, value in loads.items():
        if value <= 0:
            continue
        for sink, current in loads.items():
            if current < 0:
                old = abs(before[src] - before[sink])
                new = abs(after[src] - after[sink])
                changes.append(dict(source=src, sink=sink, before_mV=old,
                                    after_mV=new, delta_mV=new-old))
    return changes


def share_current(sheet, groups, lead_ohm, loads, *, rho):
    """Solve explicit package groups, recording each physical land separately.

    Each group is an ideal package node with an independent series lead to
    each contact. Zero lead resistance is allowed. Do not infer groups from
    repeated numbers. This does not verify connectivity or legal bonding.
    """
    ids = sheet.ids
    if (set(groups) != set(ids) or set(lead_ohm) != set(ids)
            or not all(groups.values()) or not loads):
        raise ValueError("missing physical contact data")
    keys = tuple(dict.fromkeys(groups.values()))
    if len(keys) < 2 or any(set(row) != set(keys) for row in loads):
        raise ValueError("unmatched package currents")
    lead = np.array([lead_ohm[k] for k in ids], float)
    demand = np.array([[row[k] for row in loads] for k in keys], float)
    if (not np.isfinite(lead).all() or np.any(lead < 0) or not np.isfinite(demand).all()
            or np.any(abs(demand.sum(0)) > 1e-10) or np.any(demand.max(0) <= 0)):
        raise ValueError("invalid lead or package excitation")

    # Independent unit drives against the last land define a reciprocal
    # impedance matrix in a zero-sum basis. Minimize I' (Z + Rlead) I
    # subject to the group currents, omitting one redundant KCL constraint.
    n = len(ids)
    basis = np.eye(n)[:, :-1]
    basis[-1, :] = -1
    drives = [dict(zip(ids, col)) for col in basis.T]
    volts = np.array([[v["terminal_mV"][k] for k in ids]
                      for v in sheet.solve(drives, rho=rho)]).T / 1000
    z = basis.T @ (volts + lead[:, None] * basis)
    if not np.allclose(z, z.T, atol=1e-12, rtol=1e-7):
        raise ArithmeticError("nonreciprocal contact response")
    membership = np.array([[groups[k] == g for k in ids] for g in keys], float)
    c = membership[:-1] @ basis
    y = np.linalg.solve(z, c.T)
    amps = basis @ y @ np.linalg.solve(c @ y, demand[:-1])
    if not np.allclose(membership @ amps, demand, atol=1e-9, rtol=1e-8):
        raise ArithmeticError("unbalanced terminal split")
    states = [dict(zip(ids, col)) for col in amps.T]
    for ix, row in enumerate(sheet.solve(states, rho=rho)):
        v = np.array([row["terminal_mV"][k] for k in ids]) + 1000 * lead * amps[:, ix]
        package = membership @ v / membership.sum(1)
        lead_mW = 1000 * lead @ (amps[:, ix]**2)
        total = lead_mW + row["loss_mW"]
        if (not np.allclose(membership.T @ package, v, atol=1e-7, rtol=1e-7)
                or not np.isclose(demand[:, ix] @ package, total, rtol=1e-6, atol=1e-9)):
            raise ArithmeticError("unresolved package balance")
        yield dict(sheet=row, land_A=states[ix], package_mV=dict(zip(keys, package)),
                   lead_mW=lead_mW, total_mW=total)
