# SPDX-License-Identifier: GPL-3.0-or-later
"""A one-volt electrostatic comparison on the same tiles before and after.

The switch model still owns waveform and hard-edge energy calculations.
This read-only test needs only the identity of the changing conductor and
optionally the conductors that could pick up its field.
"""
from math import isfinite, sqrt
from statistics import median
from sys import float_info

import numpy as np
import shapely as sh

from . import __version__, electric
from .summary import digest


def validate(request):
    if (not isinstance(request,dict) or set(request)!={"sources"} or
            not isinstance(request["sources"],list) or not request["sources"]):
        raise ValueError("expected a nonempty sources list")
    seen=set()
    for v in request["sources"]:
        if (not isinstance(v,dict) or "net" not in v or
                set(v)-{"net","victims","reference","dv_dt_V_s"}):
            raise ValueError("expected net with optional victims, reference and dv_dt_V_s")
        victims,refs=v.get("victims",[]),v.get("reference",[])
        if not isinstance(victims,list) or not isinstance(refs,list):
            raise ValueError("victims and reference must be lists of nets")
        nets=[v["net"],*victims,*refs]
        if (not all(isinstance(n,str) and n.strip() for n in nets) or
                v["net"] in seen or len(set(nets))!=len(nets)):
            raise ValueError("use distinct named sources and disjoint probe roles within each test")
        seen.add(v["net"])
        if "dv_dt_V_s" in v:
            rate=v["dv_dt_V_s"]
            if type(rate) not in (int,float) or rate<=0 or not rate<=float_info.max:
                raise ValueError("supply a positive slew magnitude in V/s or omit dv_dt_V_s")
    return request["sources"]


def issues(snapshot):
    conn=snapshot.connectivity
    holds=[]
    for name in ("possible_shorts","split_nets","refill_required","fill_precision"):
        if conn.get(name):
            holds.append(name)
    for net,states in snapshot.zones.items():
        if states-{"saved_unverified"}:
            holds.append("check zone fill on "+net)
    for net,findings in snapshot.issues.items():
        holds.extend((net or "unnamed copper")+": "+f for f in sorted(findings))
    return sorted(set(holds))


class _PanelBudget(ValueError):
    """No common partition within the panel count at this resource level."""


def _common(sets,shift):
    try:
        return _grids(sets,shift,scale=1)
    except _PanelBudget:
        if not shift:
            raise
        # A request for refinement can recover a geometry budget failure.
        # Select the shared grids before solving. Never respond to a sign
        # or a direction by changing the grid and discarding the evidence.
        return _grids(sets,shift,scale=3)


def _grids(sets,shift,*,scale,focus=frozenset()):
    """Keep registration identical across copies, including moved source edges."""
    target=sh.union_all([g for faces in sets for code,_,g in faces if code==1])
    if not target.area:
        raise ValueError("no driven copper")
    x0,y0,x1,y1=target.bounds
    centre=np.array([(x0+x1)/2,(y0+y1)/2])
    step=max(sqrt(target.area)/18,max(x1-x0,y1-y0)/96)
    # A comparison can move the driven pad across most of a board.
    # A long empty gap is not part of either local source scale.
    if 1 in focus:
        def local_step(faces):
            copper=sh.union_all([g for code,_,g in faces if code==1])
            a,b,c,d=copper.bounds
            return max(sqrt(copper.area)/18,max(c-a,d-b)/96)
        step=min(map(local_step,sets))
    if focus:
        target=sh.union_all([target,*[g for faces in sets for code,_,g in faces if code in focus]])
    sh.prepare(target)
    for faces in sets:
        for _,_,g in faces:
            sh.prepare(g)
    # Reuse the bounded dense-panel budget. Choose pitch on geometry
    # alone. Use nested cells at the centred origin and an optional
    # independent half-step registration to expose alignment sensitivity.
    for _ in range(12):
        levels=[]
        for pitch,offset,limit in ((2*step,0.,1040),(step,0.,electric.STANDARD_PANELS),(step,.5,electric.STANDARD_PANELS))[:3 if shift else 2]:
            origin=centre+offset*pitch
            span=2*max(abs(x-origin[i%2]) for faces in sets for _,_,g in faces
                       for i,x in enumerate(g.bounds))
            series=[]
            for faces in sets:
                panels=[]
                left=limit*scale
                for code,z,g in faces:
                    part=electric._panels(code,z,g,target,origin,span,pitch,left)
                    if part is None or not len(part):
                        break
                    panels.append(part)
                    left-=len(part)
                else:
                    series.append(np.vstack(panels))
                    continue
                break
            else:
                levels.append((pitch,origin.tolist(),series))
                continue
            break
        else:
            # Count by role on each copy. A new ground cell alone says
            # nothing about resolution of a small emitter or receiver.
            missing=set()
            for initial,refined in zip(levels[0][2],levels[1][2],strict=True):
                missing.update(k for k in set(initial[:,4]) if k and
                               np.count_nonzero(initial[:,4]==k)>=np.count_nonzero(refined[:,4]==k))
            if missing:
                if not focus:
                    # One geometry-only retry, shared and independent of
                    # the measured direction. Never enlarge the solve.
                    return _grids(sets,shift,scale=scale,focus=missing)
                raise ValueError("no distinct finer charge mesh on every named electrode")
            return levels
        step*=1.25
    raise _PanelBudget("common conductors exceed the dense panel budget")


def _column(panels,depth,er,receivers,refs):
    """A shared symmetric factorization also supplies reciprocal tests."""
    codes=panels[:,4]
    masks=[codes==-i for i in range(1,len(receivers)+len(refs)+1)]
    if any(not v.any() for v in masks) or not (codes==1).any():
        raise ValueError("a requested electrode has no resolved metal")
    cap,q,residual,_=electric._maxwell(panels,depth,er,observe=masks[:len(receivers)])
    charge=q[:,0]
    values={"source_pF":[float(cap[0])]}
    held=[]
    for j,name in enumerate(receivers):
        direct=-float(charge[masks[j]].sum())
        reverse=-float(q[codes==1,j+1].sum())
        label="victim_pF/"+name
        if min(direct,reverse)>0:
            values[label]=[direct,reverse]
        else:
            held.append(label)
    if refs:
        values["reference_pF"]=[-float(charge[m].sum()) for m in masks[len(receivers):]]
    other=codes==0
    # Charge leaving the set of modelled planar conductors under the
    # fixed-potential boundary condition. Never label this a leakage current.
    world=float(charge.sum())
    if (held or world<=0 or other.any() and charge[other].sum()>0 or
            refs and min(values["reference_pF"])<=0):
        held.append("world_pF")
        if refs:
            held.append("reference_pF")
            values.pop("reference_pF")
    else:
        values["world_pF"]=[world]
        if refs:
            values["reference_pF"]=[sum(values["reference_pF"])]
    return dict(values=values,invalid_sign=held,panels=len(panels),residual_V=residual,
                driven_panels=int((codes==1).sum()),
                clamped_panels={n:int(m.sum()) for n,m in zip(receivers+refs,masks,strict=True)})


def limits(values):
    return dict(low=min(values),high=max(values),median=median(values))


def compare(left,right):
    if left["high"]<right["low"]:
        return "lower"
    if left["low"]>right["high"]:
        return "higher"
    return "overlap"


def columns(copies,test,shift):
    """Use one registered support for every eligible drawing of the same design."""
    receivers=test.get("victims",[])
    refs=test.get("reference",[])
    surfaces=[electric._faces(s,test["net"],receivers+refs) for s in copies]
    _,depth,er=surfaces[0]
    if any((d,h)!=(depth,er) for _,d,h in surfaces):
        raise ValueError("different dielectric conditions")
    supports=_common([f for f,_,_ in surfaces],shift)
    panels=[(pitch,origin,[_column(m,depth,er,receivers,refs) for m in variants])
            for pitch,origin,variants in supports]
    return depth,er,panels


def evaluate(copies,test,shift):
    if len(copies) not in (1,2):
        raise ValueError("expected one or two saved copies")
    depth,er,panels=columns(copies,test,shift)
    rows=[]
    for pitch,origin,records in panels:
        item=dict(pitch_mm=pitch,origin_mm=origin,after=records[-1])
        if len(copies)==2:
            item["before"]=records[0]
        rows.append(item)
    axes={}
    held=sorted({label for r in rows for c in ("after","before") if c in r
                 for label in r[c]["invalid_sign"]})
    for name in sorted(rows[0]["after"]["values"]):
        if name in held:
            continue
        result={}
        for k in ("after","before"):
            if k in rows[0]:
                values=[x for r in rows for x in r[k]["values"][name]]
                if not all(isfinite(v) for v in values):
                    raise ValueError("nonfinite charge")
                result[k]=limits(values)
        if "before" in result:
            result["direction"]=compare(result["after"],result["before"])
        axes[name]=result
        if name.startswith("victim_pF/") and "dv_dt_V_s" in test:
            factor=test["dv_dt_V_s"]*1e-12
            current={key:{k:v*factor for k,v in result[key].items()}
                     for key in ("before","after") if key in result}
            if not all(isfinite(v) and v>0 for q in current.values() for v in q.values()):
                raise ValueError("unrepresentable displacement current")
            if "direction" in result:
                current["direction"]=result["direction"]
            axes[name.replace("victim_pF/","clamped_A/",1)]=current
    result=dict(spec=test,held=held,axes=axes,levels=rows,dielectric_mm=depth,effective_er=er)
    if expanded(panels):
        result["expanded_panel_budget"]=True
    return result


def expanded(panels):
    return any(col["panels"]>(electric.STANDARD_PANELS if i else 1040)
               for i,(_,_,group) in enumerate(panels) for col in group)


def run(after,request,*,before=None,shift=False):
    """Source by source. Incomplete evidence is never a board verdict."""
    from .__main__ import _design
    sources=validate(request)
    copies=[before,after] if before else [after]
    doc=dict(schema="haslam.review.charge/1",solver_version=__version__,request_sha256=digest(request),
             model=electric.MODEL,board_sha256=after.saved.board_sha256,design_sha256=_design(after.board),
             conditions="One source at 1 V, every other conductor clamped at zero, including islands. "
                        "Reference names identify a subset of the clamped charges. world_pF is the "
                        "net free charge per volt. Clamped current uses only a supplied slew magnitude.",
             limits="Screen of saved copper only. Ranges span successive meshes and reciprocal victim "
                    "measurements. They do not bound model error. No receiver impedance, leakage current, "
                    "radiation, thermal or native verification. Confirm fills and DRC on each copy.",
             conditional_fills=sorted({net for s in copies for net in s.connectivity["conditional_nets"]}),
             warnings=list(dict.fromkeys(w for s in copies for w in s.warnings)),tests={},holds={})
    if before:
        doc["before_sha256"]=before.saved.board_sha256
        if _design(before.board)!=doc["design_sha256"]:
            doc["holds"]["identity"]=["different electrical design, rules, outline or stack"]
    for key,s in zip(("before","after")[-len(copies):],copies):
        found=issues(s)
        evidence=getattr(s,"refill_evidence",None)
        if evidence:
            doc.setdefault("refill_evidence",{})[key]=evidence
        elif before and key=="after" and "refill_required" not in found:
            # Library callers may have loaded the copies separately.
            if any(r.status=="refill_required" for r in s.saved.compared_to(before.saved).layers):
                found.append("refill_required")
        if found:
            doc["holds"][key]=found
    if doc["holds"]:
        return doc
    for test in sources:
        source=test["net"]
        try:
            record=evaluate(copies,test,shift)
        except (ValueError,sh.errors.GEOSException) as err:
            doc["holds"]["source/"+source]=[str(err)]
            continue
        doc["tests"][source]=record
        if record["held"]:
            doc["holds"]["source/"+source]=["unresolved charge sign for "+s for s in record["held"]]
    return doc
