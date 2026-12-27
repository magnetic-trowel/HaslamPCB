# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Field-derived commutation costs and coordinated escape demand."""
from collections import defaultdict
from itertools import combinations
import numpy as np
from . import operating, routed_feedback


def ports(board,net,paths):
    """One balanced column per transfer, including compound pad numbers."""
    pins=defaultdict(set)
    for f in board.footprints:
        for p in f.pads:
            if p.net==net:
                pins[f.ref].add(f.ref+"."+p.number)
    result={}
    for i,path in enumerate(paths):
        for sign,ref in ((1,path["a"]),(-1,path["b"])):
            if not pins[ref]:
                raise ValueError("missing terminal "+ref)
            for key in sorted(pins[ref]):
                result.setdefault(key,np.zeros(len(paths)))[i]+=sign/len(pins[ref])
    return result


def transfers(board,fills,paths,hz,pitch=.32):
    """Use terminal work to attribute the shared part of equal-phase losses."""
    grouped=defaultdict(list)
    for branch in paths:
        grouped[branch["net"]].append(branch)
    result={}
    for net,rows in grouped.items():
        count=len(rows)
        profile=ports(board,net,rows)
        field=operating.operating(board,fills,{net:profile},np.full(count,1/count),
                                  pitch=pitch,hz=hz,moments=True)
        for i,row in enumerate(rows):
            moment,span=field["flows"][net,i]
            row.update(moment=moment.tolist(),span=span.tolist())
        matrix=np.array([[sum(v[i]*field["potentials"][net,j][k] for k,v in profile.items())
                          for j in range(count)] for i in range(count)])
        if not np.allclose(matrix.diagonal(),field["cases"][net],rtol=1e-5,atol=1e-10):
            raise ArithmeticError("port work mismatch")
        matrix=(matrix+matrix.T)/2
        if np.linalg.eigvalsh(matrix).min() < -1e-9:
            raise ArithmeticError("nonpassive transfer")
        for row,diag,shared in zip(rows,matrix.diagonal(),matrix.mean(axis=1)):
            row.update(self_ohm=float(diag),shared_ohm=float(shared))
        result[net]=dict(matrix_ohm=matrix.tolist(),mean_ohm=float(matrix.mean()),
                         barrel_W=sum(field["barrels"].values()))
    return result


def bundles(board,power):
    """Group multi-drop signals by physical interface pair, independent of names."""
    pins=defaultdict(list)
    for f in board.footprints:
        if f.locked:
            for p in f.pads:
                if p.net and p.net not in power:
                    pins[p.net].append((f.ref,p.x,p.y))
    groups=defaultdict(list)
    for net,ends in sorted(pins.items()):
        for a,b in combinations(sorted(ends),2):
            if a[0]!=b[0] and not any(e[0]==net for e in groups[a[0],b[0]]):
                groups[a[0],b[0]].append((net,*a[1:],*b[1:]))
    return [group for group in groups.values() if len(group)>1]


def analyze(board,cell,fills,hz=0.):
    hint=routed_feedback.analyze(board,cell)
    paths=hint["paths"]
    hint["hz"]=hz
    hint["transfers"]=transfers(board,fills,paths,hz)
    from . import loop_response,commutation
    hint["response"]=loop_response.response(board,paths,commutation.cycles(board,cell))
    total=sum(p["self_ohm"]+abs(p["shared_ohm"]) for p in paths)
    for p in paths:
        field=len(paths)*(p["self_ohm"]+abs(p["shared_ohm"]))/(total or 1.)
        p["weight"]=(p["weight"]+field)/2 if p["burden"] is not None else field
    buses=bundles(board,set(cell["nets"].values()))
    hint["buses"]=[[p[0] for p in group] for group in buses]
    # Reserve interpolated lanes between adjacent members on both interfaces.
    for group in buses:
        lanes=sorted(group,key=lambda p:p[1:])
        for a,b in zip(lanes,lanes[1:]):
            hint["links"].append(tuple((x+y)/2 for x,y in zip(a[1:],b[1:])))
    return hint
