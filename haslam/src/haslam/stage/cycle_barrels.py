# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Signed, quasi-static via section currents for the closed CCM export model."""
import math
from haslam.route.critical_physics import via_current
from haslam.route.critical_modules import DT_MAX_K


def collect(rows):
    """Match sections by position and layer pair, never by solve order."""
    flows, missing, nets = {}, set(), set()
    for row in rows:
        net = row["net"]
        if row["state"] != "nominal":
            raise ValueError("missing driven sheet")
        nets.add(net)
        if "sections" not in row:
            missing.add(net)
        if row.get("unrepresented"):
            missing.add(net)
        for x, y, top, bottom, drill, value in row.get("sections", ()):
            key = (net, x, y, top, bottom, drill)
            if (key in flows or not all(map(math.isfinite, (x, y, drill, value)))
                    or drill <= 0 or not top or not bottom or top == bottom):
                raise ValueError("invalid section identity or flow")
            flows[key] = value
    return flows, missing, nets


def moments(a, b, c, winding, fraction, ripple):
    """A*i + B*k*I + C*(s*i - k*I) for signed unit responses A, B, C."""
    if (not all(map(math.isfinite, (a, b, c, winding, fraction, ripple)))
            or not 0 < fraction < 1 or not 0 <= ripple < 2*winding):
        raise ValueError("invalid continuous conduction state")
    k = fraction
    mean = (a + k*b)*winding
    variance = k*(1-k)*(c*winding)**2 + ripple**2/12*((1-k)*a*a + k*(a+c)**2)
    ends = [(a+s*c)*i + (b-c)*k*winding
            for s in (0, 1) for i in (winding-ripple/2, winding+ripple/2)]
    return mean, math.hypot(mean, math.sqrt(variance)), min(ends), max(ends)


def evaluate(records, winding, fraction, ripple):
    """Reuse A, B, A+B, C, A+C. Only unexcited nets have implicit zero flows."""
    if len(records) != 5:
        raise ValueError("incomplete response")
    keys = set().union(*(row[0] for row in records))
    missing = set().union(*(row[1] for row in records))
    nets = set().union(*(row[2] for row in records))
    rows = []
    for key in sorted(keys):
        net, x, y, top, bottom, drill = key
        if any(net in driven and key not in flows for flows, _, driven in records):
            missing.add(net)
            continue
        a, b, ab, c, ac = [row[0].get(key, 0.) for row in records]
        if not all(math.isclose(u, v, abs_tol=1e-6, rel_tol=1e-6)
                   for u, v in ((a+b, ab), (a+c, ac))):
            missing.add(net)
            continue
        mean, rms, low, high = moments(a, b, c, winding, fraction, ripple)
        # Phase endpoints follow increasing winding current. The boost
        # port conducts during the falling ramp, so reverse both for time order.
        phases = [[(a+s*c)*i + (b-c)*fraction*winding
                   for i in (winding-ripple/2, winding+ripple/2)] for s in (0, 1)]
        capacity = via_current(drill, dT=DT_MAX_K)
        rows.append(dict(net=net, x_mm=x, y_mm=y, start=top, end=bottom, drill_mm=drill,
                         port_off_A=phases[0], port_on_A=phases[1],
                         mean_A=mean, rms_A=rms, min_A=low, max_A=high, capacity_A=capacity,
                         utilization=rms/capacity))
    worst = max((r["utilization"] for r in rows), default=None)
    state = ("over_limit" if worst is not None and worst > 1 else
             "unresolved" if missing or not nets else "screened" if rows else "no_barrels")
    return dict(state=state, port_fraction=fraction, sections=rows, unresolved_nets=sorted(missing),
                no_barrel_nets=sorted(nets - {key[0] for key in keys} - missing),
                max_utilization=worst, verified=False,
                scope="driven via sections only, ideal through-hole pads")


def coefficients(winding, fraction, ripple, buck, count):
    """Complex RMS harmonics of the winding and local capacitor currents.

    Begin with the port-conducting state. Its ramp rises on a buck and
    falls on a boost. Integrate the linear ramp exactly on both intervals.
    """
    import numpy as np
    moments(0., 0., 0., winding, fraction, ripple)
    if not isinstance(count, int) or count < 1:
        raise ValueError("invalid harmonic count")
    n = np.arange(1, count + 1)
    sign = 1 if buck else -1

    def piece(start, length, slope):
        x = math.pi*n*length
        sinc = np.sinc(n*length)
        derivative = (np.cos(x)-sinc)/x
        small = x < 1e-4
        derivative[small] = -x[small]/3
        phase = np.exp(-2j*math.pi*n*(start+length/2))
        return math.sqrt(2)*length*phase*(winding*sinc + .5j*slope*derivative)

    first = piece(0, fraction, sign*ripple)
    other = piece(fraction, 1-fraction, -sign*ripple)
    return first+other, first


def tag(board, fills, audit, rails):
    """Attach native UUIDs and the barrel portion of already deposited heat."""
    from haslam import materials
    from haslam.route.critical_recheck import RoutedBoard
    if not audit["sections"]:
        return
    z = RoutedBoard(board, fills, brief={}).z
    ids = {(v.net, v.x, v.y): getattr(v, "uuid", None) for v in board.vias}
    totals = {}
    for row in audit["sections"]:
        net = row["net"]
        identity = ids.get((net, row["x_mm"], row["y_mm"]))
        length = z[row["end"]] - z[row["start"]]
        resistance = materials.RHO_CU_OHM_MM * length / materials.barrel_area_mm2(row["drill_mm"])
        watts = row["rms_A"]**2 * resistance
        row.update(via_uuid=identity, reference_W=watts, resistance_ohm=resistance)
        totals[net] = totals.get(net, 0.) + watts
    for net, watts in totals.items():
        if not 0 <= watts <= rails[net]*(1+1e-5) + 1e-10:
            raise ArithmeticError("section power exceeds rail")
