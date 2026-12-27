# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Resolve fundamental pickup only for separated, independently checked finalists."""
from itertools import combinations
import math

SPANS=(1.,.72,.52,.44)


def interval(levels):
    if tuple(r["span"] for r in levels)!=SPANS:
        raise ValueError("missing refinement")
    keys=levels[0]["rows"].keys()
    if not keys or any(r["rows"].keys()!=keys for r in levels):
        raise ValueError("different terminal coverage")
    lo,hi=[],[]
    confirmed=True
    series=[]
    for k in keys:
        values=[level["rows"][k]["risk_V"] for level in levels]
        if not all(math.isfinite(x) and x>=0 for x in values):
            raise ValueError("invalid susceptibility")
        step=max(abs(x-y) for x,y in zip(values[:2],values[1:3]))
        confirmed &= min(values[:3])-step<=values[3]<=max(values[:3])+step
        delta=max(step,abs(values[3]-values[2]))
        lo.append(max(0.,min(values)-delta))
        hi.append(max(values)+delta)
        series.append(values)
    return dict(low_V=max(lo),high_V=max(hi),held_out=confirmed,
                worst_V=list(map(max,zip(*series))))


def compare(runs,screen):
    """Require agreement with the independent stress screen. Never prune."""
    if not runs or runs.keys()!=screen.keys():
        raise ValueError("incomplete comparisons")
    bands={k:interval(levels) for k,levels in runs.items()}
    def stamp(level):
        return {key:tuple(row.get(x) for x in ("hz","I","V","D")) for key,row in level["rows"].items()}
    if any(stamp(level)!=stamp(next(iter(runs.values()))[0]) for levels in runs.values() for level in levels):
        raise ValueError("unmatched excitations")
    if not all(math.isfinite(x) and x>=0 for x in screen.values()):
        raise ValueError("invalid screen")
    wins=[]
    unclear=[]
    for a,b in combinations(sorted(bands),2):
        if screen[a]>screen[b]:
            a,b=b,a
        x,y=bands[a],bands[b]
        if x["held_out"] and y["held_out"] and x["high_V"]<y["low_V"] and screen[a]<screen[b]:
            wins.append([a,b])
        else:
            unclear.append([a,b])
    best=next((k for k in bands if len(bands)>1 and sum(a==k for a,b in wins)==len(bands)-1),None)
    return dict(status="resolved" if best else "unresolved",preferred=best,intervals=bands,
                separated=wins,ambiguous=unclear,scope="nominal fundamental pickup on shortlist")


def ladder(root,p,fills,calculate):
    """Resume exact levels, preserving all four independent meshes and holdout."""
    import hashlib,json
    from . import dispatch,field_search,population
    source=field_search.fingerprint(root,p,dispatch.digest(p))
    h=hashlib.sha256(source.encode())
    for net,layers in sorted(fills.items()):
        for layer,parts in sorted(layers.items()):
            h.update(json.dumps([net,layer]).encode())
            for part in parts:
                h.update(hashlib.sha256(part.wkb).digest())
    folder=root/"verified-fields"/h.hexdigest()
    folder.mkdir(parents=True,exist_ok=True)
    levels=[]
    hits=[]
    for span in SPANS:
        file=folder/f"{span}.json"
        def signature(row):
            return hashlib.sha256((folder.name+json.dumps(row,sort_keys=True)).encode()).hexdigest()
        try:
            entry=json.loads(file.read_text())
            row=entry["row"]
            if row["span"]!=span or signature(row)!=entry["digest"]:
                raise ValueError("stale mesh")
            hits.append(span)
        except (KeyError,ValueError,TypeError,OSError):
            row=json.loads(json.dumps(calculate(span),default=lambda v:v.item()))
            if row["span"]!=span:
                raise ValueError("wrong mesh")
            population.save(file,dict(row=row,digest=signature(row)),compact=True)
        levels.append(row)
    return levels,hits


def verify(root,selected,refills,representative):
    from . import polygon,dispatch,evidence
    from shapely.errors import GEOSException
    from haslam.excite.beliefs import board_facts
    scores=selected["scores"]
    tags=sorted({representative,selected["balanced"],selected["quiet"],
                 min(scores,key=lambda k:scores[k]["loss.copper"]),selected.get("field_nominee"),
                 selected.get("edge")}-{None})
    runs={}
    hits={}
    try:
        for k in tags:
            p=root/k/"out.kicad_pcb"
            b=dispatch.load(p)
            intent=board_facts(None,p)
            components=evidence.inputs(root,p)
            runs[k],hits[k]=ladder(root,p,refills[k],lambda h:polygon.extract(
                b,refills[k],h,intent=intent,components=components))
        result=compare(runs,{k:scores[k]["fundamental_V"] for k in tags})
    except (ValueError,ArithmeticError,RuntimeError,KeyError,MemoryError,ImportError,GEOSException) as exc:
        result=dict(status="unverified",preferred=None,reason=f"{type(exc).__name__} {exc}")
    return dict(result,shortlist=tags,runs=runs,reused_levels=hits)
