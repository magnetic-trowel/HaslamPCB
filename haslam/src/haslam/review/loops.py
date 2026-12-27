# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Signed quasi-static loop screens from the board's solved current paths."""
import math

import numpy as np

from haslam.physics.loop_kernel import compress, mutual


def _link(a, b, pitch):
    # Idealized component path. Subdivide before Neumann quadrature.
    n = max(1, math.ceil(math.dist(a, b)/pitch))
    if n > 100000:
        raise ValueError("component closure exceeds quadrature budget")
    step = (b-a)/n
    return np.c_[a+(np.arange(n)[:, None]+.5)*step, np.broadcast_to(step, (n, 3))]


def _loop(snapshot, legs, pitch):
    if not isinstance(legs, list) or not legs:
        raise ValueError("expected ordered [net, source pad, sink pad] legs")
    rows, voltages, contacts, parts = [], {}, [], []
    for leg in legs:
        if not (isinstance(leg, list) and len(leg) == 3 and all(isinstance(s, str) and s for s in leg)):
            raise ValueError("each leg needs a net and two named terminals")
        net, a, b = leg
        if net in voltages or a == b:
            raise ValueError("use distinct nets and two different terminals per leg")
        response = snapshot.solve(net, {a: 1., b: -1.}, pitch=pitch, _closed=True)
        if "error" in response:
            raise ValueError(f"{net} {a} to {b} — {response['error']}")
        pins = {}
        for key, g, layers in snapshot.pads[net]:
            if key in (a, b):
                if len(layers) != 1:
                    raise ValueError(f"{key} needs an explicit package contact layer")
                pins[key] = np.array([*g.centroid.coords[0], snapshot.z[layers[0]]])
        contacts.append((pins[a], pins[b]))
        parts.append(response["moments"].real)
        voltages[net] = response["pad_V"]
        rows.append(dict(net=net, source=a, sink=b, resistance_ohm=response["power"],
                         nodes=response["nodes"], fills=sorted(snapshot.zones.get(net, ()))))
    for i, (_, stop) in enumerate(contacts):
        j = (i+1) % len(contacts)
        start = contacts[j][0]
        parts.append(_link(stop, start, pitch))
        rows[i]["assumed_link"] = dict(to=legs[j][1], from_mm=stop.tolist(), to_mm=start.tolist())
    m = np.vstack(parts)
    xyz, flow = m[:, :3], m[:, 3:]
    residual = float(np.linalg.norm(flow.sum(axis=0)))
    if not math.isfinite(residual) or residual > 1e-4:
        raise ValueError("current moments do not close")
    # Center the coordinates before forming the signed magnetic moment.
    vector = .5*np.cross(xyz-contacts[0][0], flow).sum(axis=0)
    info = dict(legs=rows, closure_residual_mm=residual, area_vector_mm2=vector.tolist())
    return info, voltages, (xyz, flow)


def _evaluate(snapshot, request, pitch):
    drive, volts, a = _loop(snapshot, request["drive"], pitch)
    out = dict(pitch_mm=pitch, drive=drive,
               drive_area_mm2=math.hypot(*drive["area_vector_mm2"]),
               drive_resistance_ohm=sum(r["resistance_ohm"] for r in drive["legs"]))
    if "receiver" not in request:
        return out
    sense, _, b = _loop(snapshot, request["receiver"], pitch)
    shared = {}
    for net, src, dst in request["receiver"]:
        if net in volts:
            v = volts[net]
            if src not in v or dst not in v:
                raise ValueError(f"unresolved shared path on {net}")
            shared[net] = float((v[src]-v[dst]).real)
    origin = np.minimum(a[0].min(axis=0), b[0].min(axis=0))
    patches = [compress(xyz, flow, pitch, origin) for xyz, flow in (a, b)]
    counts = [len(p[0]) for p in patches]
    if math.prod(counts) > 100_000_000:
        raise ValueError(f"{counts} exceeds magnetic pair budget, try a coarser pitch")
    # Same regularization as stage.susceptibility. Receiver orientation
    # defines the positive voltage drop including the shared copper term.
    radius = pitch*.45
    m = mutual(*patches, radius).real
    out.update(receiver=sense, receiver_area_mm2=math.hypot(*sense["area_vector_mm2"]),
               shared_by_net_ohm=shared, shared_ohm=math.fsum(shared.values()), mutual_nH=m,
               patches=counts, regularization_mm=radius)
    if "di_dt_A_per_s" in request:
        out["magnetic_V"] = m*1e-9*request["di_dt_A_per_s"]
    if "current_A" in request:
        out["shared_V"] = out["shared_ohm"]*request["current_A"]
    if not all(math.isfinite(v) for v in out.values() if isinstance(v, float)):
        raise ValueError("nonfinite coupling")
    return out


def _one(snapshot, request, pitch):
    try:
        if not isinstance(request, dict) or "drive" not in request:
            raise ValueError("expected drive and optional receiver")
        if set(request)-{"drive", "receiver", "di_dt_A_per_s", "current_A"}:
            raise ValueError("unrecognized loop input")
        for k in ("di_dt_A_per_s", "current_A"):
            if k in request:
                if "receiver" not in request:
                    raise ValueError("specify receiver to predict coupling")
                if type(request[k]) not in (float, int) or not math.isfinite(request[k]):
                    raise ValueError(f"expected finite {k}")
        return _evaluate(snapshot, request, pitch)
    except (ValueError, ArithmeticError) as exc:
        return dict(error=str(exc))


def analyze(snapshot, requests, *, pitch=.125, refine=False):
    """By ID, with an explicit ordered drive and optional adjoint receiver."""
    if not isinstance(requests, dict) or not requests:
        raise ValueError("expected a nonempty JSON object keyed by loop ID")
    results = {}
    for key, request in requests.items():
        row = results[key] = _one(snapshot, request, pitch)
        if "error" in row:
            continue
        row["model"] = ("DC current shape, straight pad-center component closures. "
                        "Regularized magnetic and shared DC transfer only. No displacement, "
                        "skin, proximity, transient redistribution or receiver loading. "
                        "Requested pitch may be coarsened on large sheets.")
        row["excitation"] = {k: request[k] for k in ("current_A", "di_dt_A_per_s") if k in request}
        if refine:
            fine = row["refinement"] = _one(snapshot, request, pitch/2)
            if "error" not in fine:
                fine["sign_reversal"] = [k for k in ("mutual_nH", "shared_ohm")
                                         if k in fine and fine[k]*row[k] < 0]
                fine["same_node_counts"] = all(
                    [leg["nodes"] for leg in row[name]["legs"]] ==
                    [leg["nodes"] for leg in fine[name]["legs"]]
                    for name in ("drive", "receiver") if name in row)
    return results
