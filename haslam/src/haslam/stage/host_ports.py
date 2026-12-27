# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Extract the board's DC multiport at explicit feed and return terminal pairs."""
from collections import defaultdict
import math

import numpy as np
from haslam.optimization import CoverageError


def terminal_matrix(ports,terminals,nets):
    """Columns are paired +1/-1 A excitations, balanced on each conductor."""
    if not isinstance(terminals,dict) or set(terminals)!=set(ports):
        raise CoverageError("bind each named DC port exactly once")
    by_net=defaultdict(dict)
    for i,name in enumerate(ports):
        pair=terminals[name]
        if not isinstance(pair,dict) or set(pair)!={"feed","return"}:
            raise CoverageError("DC port needs a feed and return")
        conductors=set()
        for side in ("feed","return"):
            pins=pair[side]
            if (not isinstance(pins,list) or len(pins)!=2 or pins[0]==pins[1] or
                    not all(isinstance(k,str) and nets.get(k) for k in pins)):
                raise CoverageError("unknown or coincident port terminals")
            a,b=pins
            net=nets[a]
            if net!=nets[b] or net in conductors:
                raise CoverageError("each terminal pair must span one distinct net")
            conductors.add(net)
            for key,sign in ((a,1.),(b,-1.)):
                by_net[net].setdefault(key,np.zeros(len(ports)))[i]=sign
    return dict(by_net)


def extract(columns,n,unit):
    """Read every port voltage per 1 A solve, including off-diagonal terms."""
    matrices={}
    for net,bindings in columns.items():
        basis=np.stack(list(bindings.values()))
        matrix=np.zeros((n,n))
        for j in np.flatnonzero(basis.any(axis=0)):
            inj={k:float(v[j]) for k,v in bindings.items() if v[j]}
            row=unit(net,inj)
            values=row["pad_V"]
            if not bindings.keys()<=values.keys():
                raise CoverageError("separate islands on "+net)
            v=np.array([complex(values[k]) for k in bindings])
            if not np.isfinite(v).all() or np.any(v.imag):
                raise CoverageError("invalid DC terminal voltage")
            matrix[:,j]=basis.T @ v.real
            if not matrix[j,j]>0 or not math.isclose(matrix[j,j],row["power"],rel_tol=1e-6):
                raise CoverageError("inconsistent DC port energy")
        scale=np.linalg.norm(matrix,ord=2)
        if (np.linalg.norm(matrix-matrix.T,ord=2)>1e-7*scale or
                np.linalg.eigvalsh((matrix+matrix.T)/2)[0]<-1e-9*scale):
            raise CoverageError("nonreciprocal or nonpassive DC port response on "+net)
        matrices[net]=(matrix+matrix.T)/2
    return matrices


def evaluate(spec,ports,board,fills,pitch):
    from haslam.physics import copper_sheet
    from haslam.route.power_copper import PowerCopper
    from .interfaces import _check,_array
    _check(spec,("terminals","samples"))
    if not isinstance(spec["samples"],list) or not spec["samples"]:
        raise CoverageError("missing DC port excitations")
    pc=PowerCopper(str(board.path),{},log=lambda *a,**kw:None)
    nets={}
    contacts=defaultdict(list)
    for pads in pc.sp.pads_by_fp.values():
        for pad in pads:
            if pad.kind!="pad" or not isinstance(pad.owner,tuple) or not pad.net:
                continue
            name=f"{pad.owner[0]}.{pad.owner[1]}"
            if name in nets and nets[name]!=pad.net:
                raise CoverageError("ambiguous terminal "+name)
            nets[name]=pad.net
            contacts[pad.net].append((name,pad.geom,pad.layers))
    def unit(net,inj):
        try:
            return copper_sheet.evaluate(net,pc.board.tracks,pc.board.vias,contacts[net],
                fills.get(net,{}),inj,dict(pc.sp.tcu),pc.sp.thickness,
                dict.fromkeys(pc.sp.tcu,0.),pitch=pitch,z=pc.sp.z,electrical_only=True,loss_map="ports")
        except (copper_sheet.Unsupported,copper_sheet.OpenCircuit) as exc:
            raise CoverageError(f"{net}: {exc}") from exc
    n=len(ports)
    columns=terminal_matrix(ports,spec["terminals"],nets)
    matrices=extract(columns,n,unit)
    resistance=sum(matrices.values())
    samples=[]
    for sample in spec["samples"]:
        _check(sample,("injection_A",),("max_V",))
        current=_array(sample["injection_A"],(n,))
        drop=resistance @ current
        watts={net:float(current @ matrix @ current) for net,matrix in matrices.items()}
        if not np.isfinite(drop).all() or not all(math.isfinite(x) for x in watts.values()):
            raise CoverageError("nonfinite host DC solution")
        point=dict(injection_A=current.tolist(),drop_V=drop.tolist(),net_W=watts)
        if "max_V" in sample:
            limit=_array(sample["max_V"],(n,))
            if np.any(limit<0):
                raise CoverageError("negative host drop limit")
            point.update(max_V=limit.tolist(),within_limits=(np.abs(drop)<=limit).tolist())
        samples.append(point)
    return dict(terminals=spec["terminals"],pitch_mm=pitch,R_ohm=resistance.tolist(),
                conductors={k:m.tolist() for k,m in matrices.items()},samples=samples,
                validity="DC sheet with ideal equipotential lands and explicit terminal currents")


def peak(report):
    return max(abs(x) for point in report["samples"] for x in point["drop_V"])
