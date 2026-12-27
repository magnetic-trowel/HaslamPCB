# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Bind the preset buck's two switching states to actual host terminals."""
from collections import defaultdict
import numpy as np
from haslam.optimization import CoverageError


def span_for(pitch):
    """Pair host raster levels with the separately verified polygon hierarchy."""
    if not np.isfinite(pitch) or pitch<=0:
        raise CoverageError("invalid host pitch")
    levels=(.14,.18,.24,.32)
    spans=(.36,.52,.72,1.)
    # Preserve the same relative resolution outside the sampled range.
    if pitch<levels[0]:
        return pitch*spans[0]/levels[0]
    if pitch>levels[-1]:
        return pitch*spans[-1]/levels[-1]
    return float(np.interp(pitch,levels,spans))


def deck(recipe,module):
    from haslam.physics.coverage import check_recipe
    check_recipe(recipe)
    winner=recipe["selection"]["choices"][0]
    parts=recipe["parts"]
    from .converter import net_roles
    roles=net_roles(recipe)
    nets=module["nets"]
    cells={name:dict(ref=part["ref"],value=part["value"],
                     pins={pad["number"]:nets[roles[pad["net"]]] for pad in part["pads"]})
           for name,part in parts.items()}
    return dict(request=recipe["profile"],design=winner["design"],
                host=dict(boundary="capacitor terminals",members=cells,cell=module["source"]["cell"]))


def terminal_drives(board,host,drives,design):
    if host["boundary"]!="capacitor terminals" or len(drives)!=4:
        raise CoverageError("unrecognized source or load boundary")
    members=host["members"]
    if len({part["ref"] for part in members.values()})!=len(members):
        raise CoverageError("duplicate bound reference")
    for k,key in (("U1","part"),("L1","coil"),("C1","C1"),("C2","C2")):
        if members[k]["value"]!=design[key]:
            raise CoverageError("bound part does not match the electrical model")
    for name,part in members.items():
        found=[f for f in board.footprints if f.ref==part["ref"]]
        if len(found)!=1:
            raise CoverageError("missing or duplicate host member")
        f=found[0]
        value=f.fields.get("MPN") or f.value
        # The programming resistor is bound by resistance in converter.bind.
        if part["value"]!=value and not (name=="R1" and part["value"]==f.value):
            raise CoverageError("changed host BOM "+f.ref)
        if ({p.number:p.net for p in f.pads}!=part["pins"] or
                any(p.net!=part["pins"][p.number] for p in f.pads)):
            raise CoverageError("changed host pins "+f.ref)
    def bind(t):
        ref,pin=t.rsplit(".",1)
        if pin not in members[ref]["pins"]:
            raise CoverageError("missing switching terminal "+t)
        return members[ref]["ref"]+"."+pin
    # The last two fixture drives end at J1 and J2. No such connections
    # can be inferred on a host. Keep only the internal state currents.
    return [[(bind(a),bind(b)) for a,b in group] for group in drives[:2]]


def network(board,fills,drives,span=1.,*,reduced=True):
    """DC port resistance and magnetic energy of the same state currents."""
    from .polygon import geometry,elevations,terminals
    from haslam.physics.peec import Green,Coupled
    patterns=[]
    for group in drives:
        inj=defaultdict(float)
        for a,b in group:
            inj[a]+=1.
            inj[b]-=1.
        patterns.append(dict(inj))
    mesh,pads=geometry(board,fills,span,return_pads=True)
    required=set().union(*patterns)
    contacts=terminals(mesh,{k:v for k,v in pads.items() if k[0] in required},elevations(board.stackup))
    if contacts.keys()!=required:
        raise CoverageError("unresolved host contacts")
    stack=board.stackup
    er=sum(stack.gaps)/sum(d/e for d,e in zip(stack.gaps,stack.er))
    green=Green(mesh,.00026*span,er,3<<30,reduced=reduced)
    model=Coupled(mesh,green,contacts)
    z,solutions=model.solve(0.,patterns)
    currents=np.column_stack([x[1].real for x in solutions])
    magnetic=currents.T @ np.column_stack([model.flux(j).real for j in currents.T])
    def embed(m):
        if not np.allclose(m,m.T,rtol=1e-6,atol=1e-16) or not np.isfinite(m).all():
            raise CoverageError("nonreciprocal or invalid port matrix")
        np.linalg.cholesky((m+m.T)/2)
        # Restore the original four-state basis with exactly zero voltage
        # across the two ideal external connections at this model boundary.
        return np.pad(m,((0,2),(0,2)))
    return dict(R=embed(z.real),L=embed(magnetic),faces=len(mesh.xyz),span_mm=span,
                residual=max(x[2] for x in solutions),kcl=max(x[3] for x in solutions))
