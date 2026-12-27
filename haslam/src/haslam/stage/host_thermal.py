# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Steady collocated pad contacts on the host's refilled thermal network."""
import numpy as np
from shapely.ops import unary_union

from haslam.em.kicad import BoardMesh
from haslam.em.thermal import Thermal
from haslam.excite.heat import _substrate_mask
from haslam.optimization import CoverageError
from .interfaces import _check, _array, _number


PROPERTIES = ("h_W_m2K","k_cu_W_mK","k_in_W_mK","k_z_W_mK")


def _contacts(bm, active, ports, contacts):
    """Area average within each resolved terminal. Use these weights for heat and sensing."""
    if (not isinstance(contacts,dict) or not ports or len(set(ports))!=len(ports)
            or set(contacts)!=set(ports)):
        raise CoverageError("bind each thermal port exactly once")
    m = bm.m
    b = np.zeros((len(m.layers), int(active.sum()),len(ports)))
    for j, port in enumerate(ports):
        pads = contacts[port]
        if not isinstance(pads,dict) or not pads:
            raise CoverageError("missing thermal pad weights")
        for name, weight in pads.items():
            w = _number(weight)
            records = bm.pads.get(name, [])
            if w<=0 or not records or len({id(p) for _,_,p in records})!=1:
                raise CoverageError("unknown, ambiguous or nonpositive thermal contact "+str(name))
            # A drilled pad is one physical terminal on several copper layers.
            areas = []
            for layer, shape, pad in records:
                if not pad.net or pad.net not in m.nets or layer not in bm.li:
                    raise CoverageError("unresolved thermal pad "+name)
                k = bm.li[layer]
                coverage = m.coverage(shape)[active]*(m.lab[k,active]==m.nets.index(pad.net))
                if not coverage.any():
                    raise CoverageError("thermal pad absent at this pitch "+name)
                areas.append((k,coverage))
            total = sum(c.sum() for _,c in areas)
            for k,c in areas:
                b[k,:,j] += w*c/total
    b = b.reshape(-1,len(ports))
    if not np.allclose(b.sum(axis=0),1.,rtol=0.,atol=1e-12):
        raise CoverageError("thermal contact weights must sum to one per port")
    return b


def _edge_links(m, sheet, lam, cu):
    """Restore the EM mesh's narrow-bar widths and avoid conducting copper between nets."""
    for (layer,axis,j,i),(width,scale) in m.thin.items():
        x = layer,j,i
        y = layer,j+int(axis=="y"),i+int(axis=="x")
        if m.lab[x]>=0 and m.lab[x]==m.lab[y]:
            conductance = cu*m.layers[layer].t*1e-3*width/(m.pitch*scale)
            yield x,y,lam+conductance-2./(1./sheet[x]+1./sheet[y])
    for axis in (1,2):
        left = [slice(None)]*3
        right = list(left)
        left[axis],right[axis] = slice(None,-1),slice(1,None)
        a,b = m.lab[tuple(left)],m.lab[tuple(right)]
        for i in np.argwhere((a>=0)&(b>=0)&(a!=b)):
            j = i.copy()
            j[axis] += 1
            x,y = tuple(i),tuple(j)
            # Thermal adds links to its default harmonic half-cell conductance.
            yield x,y,lam-2./(1./sheet[x]+1./sheet[y])


def assemble(model,ports,board,fills,pitch):
    """Return the factored Thermal network and the n_cells × n_ports unit heat map."""
    _check(model,(*PROPERTIES,"contacts","samples"),("plating_mm","allow_default_stackup"))
    h,cu,kin,kz = (_number(model[k]) for k in PROPERTIES)
    if min(h,cu,kin,kz,_number(pitch))<=0:
        raise CoverageError("positive conductivities, ambient path and pitch required")
    if board is None or fills is None or not board.outline or not board.stackup:
        raise CoverageError("thermal extraction requires outline, stackup and refilled board")
    stack = board.stackup
    allow = model.get("allow_default_stackup",False)
    if type(allow) is not bool or not (stack.source=="file" or (stack.source=="default" and allow)):
        raise CoverageError("thermal stackup must be known or explicitly accepted")
    n = len(stack.copper)
    if (n<2 or len(stack.gaps)!=n-1 or len(stack.cu_thickness)!=n or
            min(_number(x) for x in (*stack.gaps,*stack.cu_thickness))<=0):
        raise CoverageError("invalid thermal stackup")
    outline = unary_union(board.outline)
    if outline.is_empty or not outline.is_valid or outline.area<=0:
        raise CoverageError("invalid thermal outline")
    bm = BoardMesh(board.path,outline.bounds,pitch,b=board,fills=fills,topology=False)
    m = bm.m
    active = _substrate_mask(m,board)
    if not active.any():
        raise CoverageError("unresolved board material")
    if m.vias or "plating_mm" in model:
        plating = _number(model.get("plating_mm",0))
        if plating<=0:
            raise CoverageError("thermal via barrels require plating_mm")
        for v in m.vias:
            v.plating = plating*1e-3
    b = _contacts(bm,active,ports,model["contacts"])
    lam = kin*sum(stack.gaps)*1e-3/n
    sheet = lam + cu*np.asarray(stack.cu_thickness)[:,None,None]*1e-3*m.cov
    thermal = Thermal(m,stack.gaps,h=h,k_cu=cu,k_fr4=kz,k_fr4_in=kin,substrate=active,
                      sheet=sheet,links=_edge_links(m,sheet,lam,cu))
    return thermal,b


def evaluate(model,ports,board,fills,pitch):
    thermal,b = assemble(model,ports,board,fills,pitch)
    if not isinstance(model["samples"],list) or not model["samples"]:
        raise CoverageError("missing thermal samples")
    t = thermal._solve(b)
    residual = float(np.max(abs(thermal.A @ t-b)))
    balance = float(np.max(abs(thermal.diag @ t-1.)))
    r = b.T @ t
    if (not np.isfinite(t).all() or not np.isfinite(r).all() or not np.isfinite([residual,balance]).all()
            or max(residual,balance)>1e-7 or r.min()<0 or not np.allclose(r,r.T,atol=1e-10,rtol=1e-8)
            or np.linalg.eigvalsh((r+r.T)/2).min() < -1e-10*np.linalg.norm(r)):
        raise CoverageError("invalid thermal response, reciprocity or heat balance")
    r = (r+r.T)/2
    samples = []
    for sample in model["samples"]:
        _check(sample,("heat_W",),("max_rise_K",))
        watts = _array(sample["heat_W"],(len(ports),))
        rise = r @ watts
        if watts.min()<0 or not np.isfinite(rise).all():
            raise CoverageError("invalid DC heat or nonfinite rise")
        row = dict(heat_W=watts.tolist(),rise_K=rise.tolist())
        if "max_rise_K" in sample:
            limits = _array(sample["max_rise_K"],(len(ports),))
            if limits.min()<0:
                raise CoverageError("negative temperature rise limit")
            row.update(max_rise_K=limits.tolist(),within_limits=(rise<=limits).tolist())
        samples.append(row)
    return dict(pitch_mm=pitch,contacts=model["contacts"],R_K_W=r.tolist(),samples=samples,
                residual_W=residual,balance_W=balance,cells=thermal.n_cells,
                stackup_source=board.stackup.source,properties={k:model[k] for k in PROPERTIES},
                plating_mm=model.get("plating_mm"),barrels=len(thermal.m.vias),
                validity="steady pad rise above ambient, prescribed contact heat, two exposed faces")


def peak(receipt):
    return max(max(x["rise_K"]) for x in receipt["samples"])
