# SPDX-License-Identifier: GPL-3.0-or-later
"""Secondary mesh comparison. Run each portfolio in its own process.

Read only authenticated portable measurements. The evaluator in
registration14.py is the sole consumer of independent measurements.
Never change an authoring outcome or clear an existing hold.
"""
from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
import json
from math import sqrt
from pathlib import Path
import resource
import subprocess
import sys
from time import process_time

import numpy as np
import shapely as sh

from haslam.review import electric, charge
from haslam.review.charge import _PanelBudget
from haslam.review.session import Session


METHODS=("released","once","minimum")


def control(sets,receivers,mode):
    if mode=="minimum":
        return tighter(sets,receivers)
    if mode=="released":
        return charge._common(sets,True,receivers=receivers)
    if mode!="once":
        raise ValueError(mode)
    active=electric._panels
    tile=electric._receiver_tiles

    def partial(high,z,shape,target,origin,span,pitch,limit,*,probe=None,_exact=False):
        def selection(cut,parts,owner,keep,areas,total,specific,size):
            if size<=pitch*.5:
                return np.zeros(len(cut),bool)
            return tile(cut,parts,owner,keep,areas,total,specific,size)
        previous=electric._receiver_tiles
        electric._receiver_tiles=selection
        try:
            return active(high,z,shape,target,origin,span,pitch,limit,probe=probe,_exact=_exact)
        finally:
            electric._receiver_tiles=previous
    electric._panels=partial
    try:
        return charge._common(sets,True,receivers=receivers)
    finally:
        electric._panels=active


def tighter(sets, receivers):
    try:
        return _grids(sets,True,scale=1,receivers=receivers)
    except _PanelBudget:
        return _grids(sets,True,scale=3,receivers=receivers)


def _grids(sets,shift,*,scale,receivers,focus=frozenset()):
    """Keep registration identical across copies, including moved source edges."""
    target=sh.union_all([g for faces in sets for code,_,g in faces if code==1])
    if not target.area:
        raise ValueError("no driven copper")
    x0,y0,x1,y1=target.bounds
    centre=np.array([(x0+x1)/2,(y0+y1)/2])
    # A comparison can move the driven pad across most of a board.
    # A long empty gap is not part of either local source scale.
    def local_step(faces):
        copper=sh.union_all([g for code,_,g in faces if code==1])
        a,b,c,d=copper.bounds
        return max(sqrt(copper.area)/18,max(c-a,d-b)/96)
    step=min(map(local_step,sets))
    local=[]
    for faces in sets:
        local_copper = [g for code,_,g in faces if code==1 or code in focus]
        receiver = sh.union_all([g for code,_,g in faces if -receivers<=code<0])
        source = sh.union_all(local_copper)
        sh.prepare(source)
        sh.prepare(receiver)
        local.append((faces, source, receiver))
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
            for faces,source,probe in local:
                panels=[]
                left=limit*scale
                for code,z,g in faces:
                    part=electric._panels(code,z,g,source,origin,span,pitch,left,probe=probe)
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
                    return _grids(sets,shift,scale=scale,focus=missing,receivers=receivers)
                raise ValueError("no distinct finer charge mesh on every named electrode")
            return levels
        step*=1.25
    raise _PanelBudget("common conductors exceed the dense panel budget")



def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def run(path,folder):
    resource.setrlimit(resource.RLIMIT_AS,(1200*1024**2,)*2)
    saved=read(path/"screen.json")
    data=read(path/"bound.json")
    t,=read(path/"charge.json")["sources"]
    views={}
    # Keep the order that the client used for arithmetic, including
    # when serializing the inputs sorted an originally ordered mapping.
    keys=list(data["boards"])
    order=saved["charge"]["order"]
    if set(order)!=set(keys):
        if not saved["holds"] or not set(order)<set(keys):
            raise ValueError("unexplained enrollment")
        order=keys
    if sorted(order)!=sorted(saved["board_sha256"]) or len(order)<2:
        raise ValueError("incomplete comparison")
    for key in order:
        x=Session().snapshot(Path(data["boards"][key]))
        if x.saved.board_sha256!=saved["board_sha256"][key]:
            raise ValueError("different drawing")
        if key in data.get("refill_records",{}):
            x=x.with_refill(data["refill_records"][key])
        views[key]=x
    net=t["net"]
    victims=t["victims"]
    refs=t.get("reference",[])
    objects=[electric._faces(x,net,victims+refs) for x in views.values()]
    _,d,e=objects[0]
    if any((d,e)!=(z,k) for _,z,k in objects):
        raise ValueError("inconsistent stackup")
    sets=[s for s,_,_ in objects]
    for mode in METHODS:
        dest=folder/(path.name+"-"+mode+".json")
        started=process_time()
        try:
            levels=control(sets,len(victims),mode)
        except (ValueError,ArithmeticError) as exc:
            with dest.open("x") as f:
                json.dump(dict(net=net,hold=str(exc),method=mode),f)
            continue
        build=process_time()-started
        samples=[]
        for i,(pitch,origin,variants) in enumerate(levels):
            for name,x in zip(views,variants,strict=True):
                counts=Counter(x[:,4].astype(int).tolist())
                start=process_time()
                r=charge._column(x,d,e,victims,refs)
                samples.append(dict(level=i,pitch_mm=pitch,origin=origin,label=name,
                                    panels=len(x),counts=counts,values=r["values"],
                                    invalid=r["invalid_sign"],seconds=process_time()-start))
        with dest.open("x") as f:
            json.dump(dict(net=net,build=build,method=mode,table=samples),f,allow_nan=False)


def replay(work,out):
    for batch in ("blank-check124","paired-reviews-0.12.4"):
        for screen in sorted((work/batch).glob("*/screen.json")):
            path=screen.parent
            saved=read(screen)
            order=saved["charge"]["order"]
            keys=list(read(path/"bound.json")["boards"])
            reorder=set(order)==set(keys) and order!=keys
            dest=(out.with_name(out.name+"-ordered") if reorder else out)/batch
            dest.mkdir(exist_ok=True,parents=True)
            meta={k:digest(path/k) for k in ("screen.json","charge.json","bound.json")}
            meta["scripts"]=[digest(Path(s)) for s in (__file__,electric.__file__,charge.__file__)]
            lock=dest/(path.name+".stamp")
            if lock.exists():
                if read(lock)!=meta:
                    raise ValueError("source changed")
                continue
            print("panel",batch,path.name,flush=True)
            subprocess.run([sys.executable,__file__,str(path),str(dest),"--child"],check=True)
            for m in METHODS:
                if read(dest/(path.name+"-"+m+".json"))["method"]!=m:
                    raise ValueError("unmatched calculation")
            with lock.open("x") as f:
                json.dump(meta,f,sort_keys=True)


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("work",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("--child",action="store_true")
    a=p.parse_args()
    (run if a.child else replay)(a.work,a.out)
