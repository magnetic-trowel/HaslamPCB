# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Signal chain shortcuts, including redundant through-via pairs on two layers."""
from collections import defaultdict
import json
import math
import re
import shutil
import shapely as sh
from . import dispatch


def propose(b,protected,gap=.2):
    from haslam.route.critical_recheck import pad_poly
    from .integrate import board_inside
    layers=b.stackup.copper
    if len(layers)!=2:
        return {}
    keep=board_inside(b)
    fixed=defaultdict(list)
    stops=defaultdict(list)
    routes=defaultdict(list)
    for f in b.footprints:
        for p in f.pads:
            for l in layers:
                if l in p.layers or "*.Cu" in p.layers:
                    g=pad_poly(f,p,l)
                    fixed[l].append((p.net,g))
                    stops[p.net,l].append(g)
    for v in b.vias:
        for l in layers:
            fixed[l].append((v.net,sh.Point(v.x,v.y).buffer(v.size/2)))
        routes[v.net].append((v,*[(l,v.x,v.y) for l in layers]))
    for t in b.tracks:
        fixed[t.layer].append((t.net,sh.LineString([t.start,t.end]).buffer(t.width/2)))
        routes[t.net].append((t,(t.layer,*t.start),(t.layer,*t.end)))
    edits={}
    for n,edges in sorted(routes.items(),key=lambda x:str(x[0])):
        if not n or n in protected or any(t.locked or getattr(t,"mid",None) for t,_,_ in edges):
            continue
        graph=defaultdict(list)
        for t,a,z in edges:
            graph[a].append((t,z))
            graph[z].append((t,a))
        def terminal(pt):
            return len(graph[pt])!=2 or any(g.covers(sh.Point(pt[1:])) for g in stops[n,pt[0]])
        used=set()
        for start in sorted(k for k in graph if terminal(k)):
            for t,end in graph[start]:
                if t.uuid in used:
                    continue
                chain=[t]
                used.add(t.uuid)
                pts=[start,end]
                while not terminal(end):
                    opts=[(u,q) for u,q in graph[end] if u.uuid not in used]
                    if not opts:
                        break
                    u,end=opts[0]
                    chain.append(u)
                    used.add(u.uuid)
                    pts.append(end)
                i=0
                while i<len(chain)-1:
                    a=pts[i]
                    l=a[0]
                    for j in range(len(chain),i+1,-1):
                        z=pts[j]
                        if z[0]!=l or a==z:
                            continue
                        part=chain[i:j]
                        widths={u.width for u in part if hasattr(u,"width")}
                        if len(widths)!=1:
                            continue
                        line=sh.LineString([a[1:],z[1:]])
                        length=sum(math.dist(u.start,u.end) for u in part if hasattr(u,"width"))
                        if length<=line.length+1e-6 and all(hasattr(u,"width") for u in part):
                            continue
                        metal=line.buffer(next(iter(widths))/2)
                        if not keep.covers(metal) or any(m!=n and metal.distance(g)<gap-1e-6 for m,g in fixed[l]):
                            continue
                        fixed[l].append((n,metal))
                        edits.update({u.uuid:None for u in part})
                        u=next(u for u in part if hasattr(u,"width"))
                        edits[u.uuid]=(a,z)
                        i=j
                        break
                    else:
                        i+=1
    return edits


def rewrite(text,edits):
    from haslam.route.critical_write import _blocks
    spans=[]
    last=0
    seen=set()
    for kind,a,z in _blocks(text,("via","segment")):
        raw=text[a:z]
        uid=re.search(r'\(uuid "?([\w-]+)"?\)',raw)
        if not uid or uid[1] not in edits:
            continue
        change=edits[uid[1]]
        seen.add(uid[1])
        spans.append(text[last:a])
        if change and kind=="via":
            x,y=change
            spans.append(re.sub(r"\(at [^)]*\)",f"(at {x:.6f} {y:.6f})",raw))
        elif change:
            for key,(l,x,y) in zip(("start","end"),change):
                raw=re.sub(r"\("+key+r" [^)]*\)",f"({key} {x:.6f} {y:.6f})",raw)
            spans.append(re.sub(r'\(layer "[^"]*"\)',f'(layer "{l}")',raw))
        last=z
    if seen!=edits.keys():
        raise ValueError("missing signal geometry")
    return "".join(spans)+text[last:]


def expand(root,r,*,joint=False):
    from .population import save,evaluate_member
    src=root/r["tag"]
    p=src/"out.kicad_pcb"
    if dispatch.digest(p)!=r["output"]:
        raise ValueError("changed signal parent")
    b=dispatch.load(p)
    modules=[json.loads(f.read_text()) for f in (src/"offers").glob("*.module.json")]
    protected={n for c in dispatch.recognize(b) for n in c["nets"].values()}
    protected.update(n for m in modules for n in m["nets"].values())
    protected.update(n for c in dispatch.recognize(b) for n in c.get("sensitive",()))
    details={}
    if joint:
        from . import bus
        edits,details=bus.propose(b,protected)
    else:
        edits=propose(b,protected)
    if not edits:
        return None
    tag=r["tag"]+("-bus" if joint else "-signals")
    d=root/tag
    d.mkdir(exist_ok=True)
    out=d/p.name
    if (d/"member.json").exists():
        if json.loads((d/"member.json").read_text())["parent_sha"]!=r["output"]:
            raise ValueError("changed signal member")
        return evaluate_member(root,tag)
    shutil.copytree(src/"offers",d/"offers",dirs_exist_ok=True)
    for ext in (".kicad_pro",".kicad_dru",".haslam_intent.json"):
        if p.with_suffix(ext).exists():
            shutil.copyfile(p.with_suffix(ext),out.with_suffix(ext))
    out.write_text(rewrite(p.read_text(),edits))
    board=dispatch.load(out)
    held=all(dispatch.measure(board,m)["retained"] for m in modules)
    child=dict(r,tag=tag,parent=r["tag"],parent_sha=r["output"],retained=held,
               bus=details,shortcuts=sum(bool(v) for v in edits.values()),output=dispatch.digest(out))
    child.pop("axes",None)
    save(d/"member.json",child)
    return evaluate_member(root,tag)
