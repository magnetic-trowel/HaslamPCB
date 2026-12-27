# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Bind terminal impedance surfaces and per-reference mounts to the M5 fixture."""
from io import StringIO
import numpy as np
from scipy.interpolate import RegularGridInterpolator
from banks5 import Bank,Branch
from caps5 import INPUT,OUTPUT
from impedance5 import Conditions,load_sweep


class Surface:
    """Interpolate positive-real coefficients on a common pole basis."""
    def __init__(self,answer,part,tolerance):
        groups = {}
        for row in answer['rows']:
            if row['plane_text']!='terminal':
                raise ValueError("separate mounting requires terminal data")
            key = row['bias_V'],row['temperature_C']
            groups.setdefault(key,[]).append((row['Hz'],row['real_ohm'],row['imag_ohm']))
        axes = tuple(np.unique(values) for values in zip(*groups))
        shape = tuple(len(axis) for axis in axes)
        if len(groups)!=shape[0]*shape[1]:
            raise ValueError("incomplete impedance grid")
        grid = None
        coefficients = []
        self.error = 0.
        for key in sorted(groups):
            data = np.array(sorted(groups[key]),float)
            if grid is None:
                grid = data[:,0]
            if not np.array_equal(grid,data[:,0]) or grid[0]>5e5 or grid[-1]<1e9:
                raise ValueError("incompatible sweep grid or missing switching band")
            stream = StringIO()
            np.savetxt(stream,data,delimiter=',',header='Hz,real_ohm,imag_ohm',comments='')
            stream.seek(0)
            cond = Conditions(part,answer['source'],answer['revision'],*key,tolerance,'terminal')
            fit = load_sweep(stream,cond)
            # A complex residual alone can hide large errors in Re Z.
            modeled = fit.impedance(grid,bias_V=key[0],temperature_C=key[1])
            err = max(abs(modeled.real/data[:,1]-1))
            if err>.05:
                raise ArithmeticError("capacitor ESR fit exceeds 5 percent")
            self.error = max(self.error,err,fit.withheld_error)
            coefficients.append(fit.coefficients)
        self.poles = fit.poles
        self.interpolate = RegularGridInterpolator(axes,np.array(coefficients).reshape(*shape,-1))

    def branch(self,mount,v,t):
        weights = self.interpolate([[v,t]])[0]
        r,l,c = weights[:3]
        rl,rc = np.split(weights[3:],2)
        def terms(a):
            return tuple((tau,w) for tau,w in zip(self.poles,a,strict=True) if w>0)
        return Branch(mount['ref_text'],1/c,r,l,mount['mount_ohm'],mount['mount_H'],
                      terms(rl),terms(rc))


class Sweeps:
    def __init__(self,answers):
        paths = answers['capacitor_paths']['rows']
        self.paths = {p['ref_text']:p for p in paths}
        if len(paths)!=5 or set(self.paths)!={'C1','C2','C3','C6','C7'}:
            raise ValueError("need five distinct capacitor paths")
        self.models = {}
        for group,pair in ((('C1','C2'),INPUT),(('C3',),None),(('C6','C7'),OUTPUT)):
            path = self.paths[group[0]]
            if pair and any(self.paths[r]['part_text']!=pair.part or
                            self.paths[r]['tolerance_fraction']!=pair.tolerance for r in group):
                raise ValueError("part or tolerance differs from study")
            model = Surface(answers[group[0]+'.impedance'],path['part_text'],path['tolerance_fraction'])
            for ref in group:
                self.models[ref] = model

    def bank(self,refs,voltage,temp):
        parts,mutual = [],[]
        for i,ref in enumerate(refs):
            p = self.paths[ref]
            t = temp[ref] if isinstance(temp,dict) else temp
            parts.append(self.models[ref].branch(p,voltage,t))
            other = p['coupled_ref_text']
            if other=='none' and p['mutual_H']==0:
                continue
            if other not in refs or other==ref or p['mutual_H']==0:
                raise ValueError("invalid mount coupling")
            j = refs.index(other)
            mutual.append((min(i,j),max(i,j),p['mutual_H']))
        return Bank(tuple(parts),tuple(mutual))

    def __call__(self,vin,vout,ci,co):
        return self.bank(('C1','C2','C3'),vin,ci),self.bank(('C6','C7'),vout,co)
