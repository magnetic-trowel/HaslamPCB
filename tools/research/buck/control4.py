# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent M4 controls. Only the monolithic M2 matrix is used here."""
from dataclasses import replace
from math import pi
import numpy as np
from shapely.geometry import box
from coupons2 import loops, over_plane, transition
from mesh2 import build
from field2 import Dense

GRANT = 768 << 20
BAND = 10e6
CASES = ('sparse','plane','vias')
METHODS = ('dense','tree','fft')


def fixture(name,edit=False):
    if name=='sparse':
        c,p = loops()
        # Change the depth of an ideal pad on the driven conductor.
        p[0] = replace(p[0],shape=box(0,-.00025,.00042 if edit else .00028,.00025))
        return (c,p),.00047,('A0','B0'),[('C0','D0'),('A1','B1'),('B0','B1')]
    if name=='plane':
        return over_plane(38 if edit else 31,victim=True),.00059,('T0','P0'),[
            ('V0','P0'),('T1','P1'),('P0','P1')]
    if name=='vias':
        c,p,v = transition(10)
        barrels = [replace(v[0],radius=.00012,xy=(x,y))
                   for x in (-.00021,.00021) for y in (-.00021,.00021)]
        if edit:
            barrels[0] = replace(barrels[0],xy=(-.00027,-.00023))
        return (c,p,barrels),.00038,('A0','A1'),[]
    raise ValueError(name)


def coupon(name,edit=False):
    shapes,h,drive,probes = fixture(name,edit)
    return build(*shapes,span=h),drive,probes


def termination(name,variant):
    r = (.001,.027,.1)[variant]
    y = 1/(50.,7.,1000.)[variant]
    if name=='sparse':
        return [('A1','B1',1/r),('C1','D1',100.),('C0','D0',y)]
    if name=='plane':
        return [('T1','P1',1/r),('V0','P0',y),('V1','P1',y)]
    return [('A0','A1',y)]


def direct(mesh,f,drive,loads):
    """Stamp complex terminations directly into the full M2 KCL rows."""
    op = Dense(mesh,f,grant=GRANT,loads=[(a,b,1/y.real) for a,b,y in loads if y.real>0])
    for a,b,y in loads:
        if y.imag:
            i,j = [op.e+op.names.index(n) for n in (a,b)]
            op.matrix[i,i] += 1j*y.imag
            op.matrix[j,j] += 1j*y.imag
            op.matrix[i,j] -= 1j*y.imag
            op.matrix[j,i] -= 1j*y.imag
    sol = op.solve(*drive)
    return sol.voltage,sol.heat_W.sum()


def check(model,f,drive,loads,probes,ref):
    x = model.solve(f,drive,loads)
    v,p = ref
    errors,angles = [],[]
    for a,b in [drive,*probes]:
        control = v[a]-v[b]
        value = x.voltage[a]-x.voltage[b]
        # 1% or 1 microvolt absolute, for 1 A RMS.
        err = abs(value-control)/max(abs(control),1e-4)
        phase = abs(np.angle(value/control,deg=True)) if abs(control)>1e-4 else 0.
        if not (err<.01 and phase<.6):
            raise ArithmeticError((a,b,f,value,control,err,phase))
        errors.append(err)
        angles.append(phase)
    heat = abs(sum(x.copper.values())/p-1)
    if not (heat<.01 and abs(x.balance)<1e-8):
        raise ArithmeticError(("loss or balance",f,heat,x.balance))
    return np.array([max(errors),max(angles),heat])
