# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""M2 numerical gates. Single BLAS thread, SI, one ampere RMS per experiment."""
import numpy as np

from adapt2 import adaptive, adaptive_charge
from coupons2 import trace, over_plane, transition, loops, notched_plane
from electric import solve as panel_reference
from fem2 import reference
from field2 import Dense, skin_ratio, MU0
from magnetic import partial
from mesh2 import build
from strips import pair, Stack, Strip, Terminal

GRANT = 1800 << 20
F = 500e3


def check(label, result, expected, limit, floor=0.):
    delta = abs(result-expected)
    cutoff = max(limit*abs(expected), floor)
    print(f"{label}: {result:.8g} / {expected:.8g}  error {delta:.3g} allowed {cutoff:.3g}", flush=True)
    if not delta < cutoff:
        raise ArithmeticError(label)


def diffusion():
    # Solve E'' = j omega mu sigma E with equal boundary fields and integrate
    # current across thickness using a finite-difference grid, independently.
    from scipy.linalg import solve_banded
    rho, t = 1.72e-8, 35e-6
    n = 256
    for ratio in (.02, .5, 1.):
        f = ratio**2*rho/(np.pi*MU0*t*t)
        band = np.ones((3, n-1), complex)
        band[1] = -2-2j*np.pi*f*MU0/rho*(t/n)**2
        rhs = np.zeros(n-1)
        rhs[[0,-1]] = -1.
        E = solve_banded((1, 1), band, rhs)
        control = n/(1+E.sum())
        result = skin_ratio(t, rho, f)
        check("internal impedance / DC", result, control, 5e-6)
        check("static internal L approximation", ratio**2/6, control.imag, .01)


def m1():
    for broad in (False, True):
        tag = "broadside" if broad else "lateral"
        a, p = trace("A", 0., .0001, length=.01, t=35e-6)
        b, q = trace("B", .000075 if broad else 0., .0001, 0. if broad else .00014,
                     length=.01, t=35e-6)
        m = build([a,b], p+q, span=.0001)
        for f in (0., 1000.):
            op = Dense(m, f, grant=GRANT, loads=[("A1", "B1", .001)])
            v = op.solve("A0","B0").voltage
            z = v["A0"]-v["B0"]
            if f:
                L = partial(*pair(broad), grant=GRANT)
                check(tag+" partial pair H", z.imag/(2*np.pi*f), L.trace()-2*L[0,1], .01)
            else:
                check(tag+" DC ohm", z.real-.001, 2*1.72e-8*.01/(.0001*35e-6), 1e-6)
        # Wider electrostatic coupons span several panel rows across each strip.
        z, y = (.0004, 0.) if broad else (0., .00085)
        a,p = trace("A", 0., .0006)
        b,q = trace("B", z, .0006, y)
        s = [Strip(t,t,int(i and broad),Terminal(0,y*i),Terminal(.006,y*i),.0006)
             for i,t in enumerate("AB")]
        stack = Stack((0.,z) if z else (0.,),18e-6)
        control = panel_reference(stack,s,(48,12),grant=GRANT)
        report = adaptive_charge(build([a,b],p+q,span=.00023),grant=GRANT)
        if report["state"] != "converged":
            raise ArithmeticError(str(report))
        C = report["levels"][-1]["C"]
        print("charge faces", [r["faces"] for r in report["levels"]])
        for i in range(2):
            for j in range(2):
                check(tag+f" C{i}{j} F", C[i,j], control.maxwell[i,j], .01)


def cases():
    common = [("T1", "P1", .001)]
    for angle in (None, 0, 31, 65):
        yield (f"plane {angle}", over_plane(angle), ("T0", "P0"), {"load": ("T1","P1")},
               common, .00055, (.0003, .000235))
    yield ("notch and clearance", notched_plane(), ("T0","P0"), {"load": ("T1","P1")},
           common, .00055, (.0003, .000235))
    yield ("via", transition(), ("A0","A1"), {}, [], .00030, (.00018, .00015))
    yield ("coupled loops", loops(), ("A0","B0"), {"victim": ("C0","D0")},
           [("A1","B1",.001), ("C1","D1",.001), ("C0","D0",50.)], .00055, (.00018,.00015))
    yield ("31 deg with receiver", over_plane(31, victim=True), ("T0","P0"),
           {"load": ("T1","P1"), "victim": ("V0","P0")},
           common+[("V0","P0",50.), ("V1","P1",50.)], .00055, (.000235,.0002))


def compare(case):
    label, shapes, drive, probes, loads, span, refs = case
    report = adaptive(build(*shapes, span=span), F, drive, probes, loads=loads,
                      grant=GRANT, voltage_floor=1e-6, edge_s=100e-9)
    rows = report["levels"]
    print(label, report["state"], [r["faces"] for r in rows],
          [round(max(r["ratios"].values(), default=0), 4) for r in rows], flush=True)
    if report["state"] != "converged":
        raise ArithmeticError(report["reason"])
    if any(r["kcl_A"] > 1e-9 or abs(r["balance_W"]) > 1e-10 for r in rows):
        raise ArithmeticError("conservation")
    m = rows[-1]["metrics"]
    voltages = [reference(build(*shapes, span=h), F, drive, loads, grant=GRANT) for h in refs]
    for key, (a,b) in {"input": drive, **probes}.items():
        coarse, fine = (v[a]-v[b] for v in voltages)
        observed = complex(m[key+"_real_V"], m[key+"_imag_V"])
        check(label+" FEM stability "+key, coarse, fine, .02, 2e-6)
        check(label+" RMS V "+key, observed, fine, .04 if key == "victim" else .02, 2e-6)
    v = voltages[-1]
    power = (v[drive[0]]-v[drive[1]]).real-sum(abs(v[a]-v[b])**2/R for a,b,R in loads)
    check(label+" copper W", m["loss_W"], power, .025)
    return m["loss_W"], power


if __name__ == "__main__":
    diffusion()
    m1()
    runs = [compare(case) for case in cases()]
    for losses in zip(*runs):
        if not losses[1] > losses[2] > losses[3] > losses[0]:
            raise ArithmeticError("return-plane ranking changed")
    print("M2 numerical qualification passed")
