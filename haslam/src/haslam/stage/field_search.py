# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Use local PEEC for acquisitions only. Promotion always solves independently."""
from pathlib import Path
from functools import lru_cache
import math


def pressure(board,hint,field):
    """Blend port overlap from actual sheets with the existing path burden."""
    pads=field["pads"]
    refs={f.ref:f for f in board.footprints}
    rows=hint["paths"]
    for p in rows:
        p["field"]=sum(pads.get(ref+"."+pad.number,0.) for ref in (p["a"],p["b"])
                        for pad in refs[ref].pads if pad.net==p["net"])
    total=sum(p["field"] for p in rows)
    if total:
        for p in rows:
            p["weight"]=.5*(p["weight"]+len(rows)*p["field"]/total)


def metric(field):
    """Mesh discrepancy penalizes a lucky coarse cancellation."""
    a,b=field["coarse"]["rows"],field["rows"]
    if not a or a.keys()!=b.keys():
        raise ValueError("unmatched sensitive observations")
    def cost(k):
        x,y=a[k]["risk_V"],b[k]["risk_V"]
        if not all(math.isfinite(t) and t>=0 for t in (x,y)):
            raise ValueError("invalid field estimate")
        return max(x,y)+abs(x-y)
    return max(map(cost,b))


def overlap_floor(field):
    return max(min(v["risk_V"],field["coarse"]["rows"][k]["risk_V"])
               -abs(v["risk_V"]-field["coarse"]["rows"][k]["risk_V"])
               for k,v in field["rows"].items())


def nominate(front,live):
    """Only a nomination. The challenger still receives fresh full verification."""
    scores={}
    for tag in front:
        record=live[tag]
        r=record.get("field_search") or {}
        if (r.get("status")=="screened" and r["output"]==record.get("output")
                and math.isfinite(r["estimate"]) and r["estimate"]>=0):
            scores[tag]=r["estimate"]
    return min(scores,key=scores.get) if scores else None


def edge_candidates(rows,fields,turn):
    """Cycle between peak, fundamental and minimax fractional regret.

    The two measurements have different bandwidths. Keep them separate
    and use relative regret only for allocating a trial.
    """
    costs={k:(fields[k]["estimate"],r["axes"]["pickup.peak"]) for k,r in rows.items()}
    if not all(math.isfinite(x) and x>=0 for pair in costs.values() for x in pair):
        raise ValueError("invalid pickup estimates")
    front=[k for k,x in costs.items() if not any(
        a<=x[0] and b<=x[1] and (a,b)!=x for a,b in costs.values())]
    best=list(map(min,zip(*costs.values())))
    def order(k):
        x=costs[k]
        regret=[(u-v)/(u+v) if u else 0. for u,v in zip(x,best)]
        return (x[0],x[1],max(regret))[turn%3],sum(regret),k
    return min(front,key=order),front


def edge_intervals(bounds,phases):
    """Include grid origin and mesh excursions in every edge comparison."""
    intervals={}
    for k,values in phases.items():
        if len(values)!=4 or not all(math.isfinite(x) and x>=0 for x in values):
            raise ValueError("incomplete phase sweep")
        low,high=bounds[k]["pickup.peak"]
        delta=max(values)-min(values)
        intervals[k]=[max(0.,min(low,min(values)-delta)),max(high,max(values)+delta)]
    return intervals


def joint_front(coupled,edges,refinement=None):
    """Only claim improvement on both independently resolved noise measures."""
    tags=coupled["shortlist"]
    if not set(tags)<=edges.keys() or "intervals" not in coupled:
        return dict(status="unverified",front=tags)
    unstable=sorted(k for k,v in (refinement or {}).items() if k in tags and
                    (not v["inside_previous"] or v["spread_V"]>v["coarse_spread_V"]))
    wins=[[a,b] for a,b in coupled["separated"] if a not in unstable and b not in unstable
          and edges[a][1]<edges[b][0]]
    return dict(status="unresolved" if unstable else "evaluated",unstable=unstable,front=[t for t in tags if not any(t==b for a,b in wins)],
                separated=wins)


def signature(field):
    return sorted((k,r["hz"],r["I"],r["V"],r["D"]) for k,r in field["rows"].items())


def fingerprint(root,p,output):
    """Invalidate on model code, intent, controller evidence or design-rule changes."""
    import hashlib
    h=hashlib.sha256(output.encode())
    for f in (root/"components.json",*(p.with_suffix(s) for s in (
            ".haslam_intent.json",".kicad_pro",".kicad_dru"))):
        h.update(f.name.encode())
        h.update(hashlib.sha256(f.read_bytes()).digest() if f.exists() else b"-")
    h.update(model_digest())
    return h.hexdigest()


@lru_cache(maxsize=1)
def model_digest():
    import hashlib
    h=hashlib.sha256()
    base=Path(__file__).resolve().parents[1]
    for f in sorted(base.rglob("*.py")):
        h.update(f.relative_to(base).as_posix().encode())
        h.update(hashlib.sha256(f.read_bytes()).digest())
    return h.digest()


def restored(path,key,output):
    import json,hashlib
    try:
        blob=json.loads(path.read_text())
        data=blob["data"]
        if (data["output"]==output and data["key"]==key and
                hashlib.sha256(json.dumps(data,sort_keys=True).encode()).hexdigest()==blob["digest"]
                and data["estimate"]==metric(data["field"])):
            return data
    except (OSError,ValueError,KeyError,TypeError):
        pass
    return None


class Search:
    def __init__(self,root):
        self.root=Path(root)
        self.cache=None
        self.results={}

    def evaluate(self,row):
        from . import dispatch,evidence,polygon
        from .population import save
        from haslam.route.critical_recheck import fills_of
        from haslam.excite.beliefs import board_facts
        from shapely.errors import GEOSException
        p=self.root/row["tag"]/"out.kicad_pcb"
        output=row["output"]
        if dispatch.digest(p)!=output:
            raise ValueError("changed field parent")
        key=fingerprint(self.root,p,output)
        folder=self.root/"field-cache"
        folder.mkdir(exist_ok=True)
        file=folder/(key+".json")
        if key not in self.results:
            cached=restored(file,key,output)
            if cached:
                self.results[key]=dict(cached,reused=True)
        if key not in self.results:
            try:
                from haslam.physics.peec import NearCache
                if self.cache is None:
                    self.cache=NearCache()
                field=polygon.extract(dispatch.load(p),fills_of(p),1.0,adaptive=True,cache=self.cache,
                                      intent=board_facts(None,p),components=evidence.inputs(self.root,p))
                receipt=dict(status="screened",estimate=metric(field),field=field)
            except (ValueError,KeyError,RuntimeError,ImportError,ArithmeticError,MemoryError,GEOSException) as exc:
                receipt=dict(status="unavailable",reason=f"{type(exc).__name__} {exc}")
            data=dict(receipt,output=output,key=key)
            self.results[key]=data
            if "field" in data:
                import json,hashlib
                data=json.loads(json.dumps(data,default=lambda v:v.item()))
                save(file,dict(data=data,digest=hashlib.sha256(json.dumps(data,sort_keys=True).encode()).hexdigest()),compact=True)
        row["field_search"]={k:v for k,v in self.results[key].items() if k!="field"}
        save(p.parent/"field.json",self.results[key],compact=True)
        return self.results[key]

    def choose(self,records,parent,exploit):
        from .population import archive
        front=[r for r in archive(records) if not r["errors"] and "pickup.peak" in r["axes"]]
        if not front or parent["tag"] not in {r["tag"] for r in front}:
            return parent
        # Alternate the established acquisition policy with a field tournament.
        # Challenge with both physics extremes and the newest survivor.
        pool=[next(r for r in front if r["tag"]==parent["tag"])]
        if exploit:
            pool.extend([front[-1],max(front,key=lambda r:r["axes"]["pickup.peak"]),*(min(front,key=lambda r:r["axes"][axis])
                        for axis in ("pickup.peak","loss.copper"))])
        choices={r["tag"]:r for r in pool}
        data={k:self.evaluate(r) for k,r in choices.items()}
        if any("field" not in d for d in data.values()):
            return parent
        if any(signature(d["field"])!=signature(data[parent["tag"]]["field"]) for d in data.values()):
            return parent
        turn=sum(bool(r.get("edge_search")) for r in records)
        tag,pareto=edge_candidates(choices,data,turn)
        # Keep the previous acquisition when the two mesh estimates overlap.
        if (parent["tag"] in pareto and tag!=parent["tag"] and
                choices[tag]["axes"]["pickup.peak"]>=parent["axes"]["pickup.peak"] and
                data[tag]["estimate"]>=overlap_floor(data[parent["tag"]]["field"])):
            tag=parent["tag"]
        target=parent["mutate"]
        if target not in choices[tag]["selected"]:
            return parent
        return dict(choices[tag],mutate=target,
                    selection=parent.get("selection"),acquisition=parent.get("acquisition"),
                    edge_search=dict(turn=turn%3,front=pareto,selected=tag,
                                     peaks={k:r["axes"]["pickup.peak"] for k,r in choices.items()}),
                    field_hint=data[tag]["field"]["pads"],
                    field_tournament={k:v["estimate"] for k,v in data.items()})


def widths(board,field):
    """Monotone per-net scaling of proposed pour growth, never a trace minimum."""
    from collections import defaultdict
    span=field["span"]
    bins={(net,i,j):v for net,i,j,v in field["hotspots"]}
    peak=defaultdict(float)
    scores=[]
    for t in board.tracks:
        n=max(1,math.ceil(2*math.dist(t.start,t.end)/span))
        def coord(axis,k):
            return int((t.start[axis]+(t.end[axis]-t.start[axis])*k/n)//span)
        w=max(bins.get((t.net,coord(0,k),coord(1,k)),0.) for k in range(n+1))
        peak[t.net]=max(peak[t.net],w)
        scores.append(w)
    return [(.5+math.sqrt(w/peak[t.net])) if peak[t.net] else 1.
            for t,w in zip(board.tracks,scores)]


def grow(root,records,search=None):
    """Explore new copper from the best field estimate alongside old operators."""
    from . import planes,population
    search=search or Search(root)
    front=[r for r in population.archive(records) if not r["errors"] and "pickup.peak" in r["axes"]]
    if not front:
        return None
    parent=population.mutation(front)[0]
    selected=search.choose(records,parent,True)
    if not selected.get("field_hint"):
        return None
    receipt=search.evaluate(selected)
    child=planes.expand(root,selected,distribute=True,close_loop=True,field=receipt)
    if child and child.get("axes") and not child["errors"] and not child["opens"] and child["retained"]:
        search.evaluate(child)
    return child
