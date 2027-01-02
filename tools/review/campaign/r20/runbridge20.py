# SPDX-License-Identifier: GPL-3.0-or-later
"""Separate single pad-to-trace open diagnostic. Native clearance remains binding."""
from collections import defaultdict
import heapq,json,math,os,re,shutil,subprocess,sys,time
from pathlib import Path
import shapely as sh
from haslam.review.dc import Snapshot,track_coords
from haslam.review.probe import _clearance
from run18 import read,save,sha


def visibility(a,b,free):
    """Shortest taut centerline through the finite buffered polygon vertices."""
    for piece in sh.get_parts(free):
        if not piece.covers(sh.MultiPoint([a,b])):
            continue
        nodes=[a,b]+list(dict.fromkeys(map(tuple,sh.get_coordinates(piece))))
        sh.prepare(piece)
        queue=[(0.,0,[a])]
        seen=set()
        best={}
        while queue:
            length,i,path=heapq.heappop(queue)
            if i in seen:
                continue
            if i==1:
                return path
            seen.add(i)
            options=[(j,t,length+math.dist(nodes[i],t)) for j,t in enumerate(nodes) if j not in seen]
            candidates=[z for z in options if z[2]<best.get(z[0],math.inf)]
            if candidates:
                lines=sh.linestrings([[nodes[i],t] for _,t,_ in candidates])
                for (j,t,cost),ok in zip(candidates,sh.covers(piece,lines)):
                    if ok:
                        best[j]=cost
                        heapq.heappush(queue,(cost,j,path+[t]))


def propose(src,items):
    if len(items)!=2:
        return
    first,other=sorted(items,key=lambda r:not r["description"].startswith("Pad "))
    m=re.match(r"Pad (\S+) \[(.+)\] of (\S+) on ([FB]\.Cu)",first["description"])
    if not m or not other["description"].startswith("Track ["+m[2]+"]"):
        return
    ref,net,layer=m[3]+"."+m[1],m[2],m[4]
    s=Snapshot(src)
    lands=[g for pin,g,faces in s.pads[net] if pin==ref and layer in faces]
    b=tuple(other["pos"][k] for k in ("x","y"))
    matches=[t for t in s.board.tracks if t.layer==layer and t.net==net]
    if len(lands)!=1 or not matches:
        return
    end,width=min(((p,t.width) for t in matches for p in (t.start,t.end)),key=lambda x:math.dist(x[0],b))
    if math.dist(end,b)>.001:
        return
    a=tuple(lands[0].representative_point().coords[0])
    radius=width/2
    board=s.board
    envelope=sh.LineString([a,end]).envelope.buffer(2*math.dist(a,end),join_style="mitre")
    clearance=_clearance(board,net)
    def buffer(geom,n):
        margin=max(clearance,_clearance(board,n) if n else clearance)+radius
        # Circumscribe rounded edges and allow for KiCad's nanometre snap.
        return geom.buffer(margin/math.cos(math.pi/32)+2e-6,quad_segs=8)
    obstacles=[buffer(g,n) for n,rows in s.pads.items() if n!=net
               for _,g,ll in rows if layer in ll and g.intersects(envelope)]
    for t in board.tracks:
        if t.net!=net and t.layer==layer:
            g=sh.LineString(track_coords(t))
            if g.intersects(envelope):
                obstacles.append(buffer(g.buffer(t.width/2,quad_segs=16),t.net))
    for v in board.vias:
        if v.net!=net:
            g=sh.Point(v.x,v.y).buffer(v.size/2,quad_segs=16)
            if g.intersects(envelope):
                obstacles.append(buffer(g,v.net))
    free=sh.union_all(board.outline).buffer(-board.rules.edge_clearance-radius).intersection(envelope)
    path=visibility(a,end,free.difference(sh.union_all(obstacles)))
    if path:
        return dict(geometry=dict(tracks=[dict(net=net,layer=layer,start=list(map(float,x)),end=list(map(float,y)),width=width)
                                          for x,y in zip(path,path[1:])]))


def run(root,cad):
    reports=[]
    manifests=defaultdict(list)
    for p in sorted((root/"runs").glob("*/fit/result.json")):
        r=read(p)
        if r.get("opens")!=1 or r.get("errors") or not r.get("sha256"):
            continue
        start=time.monotonic()
        src=p.parent/"board.kicad_pcb"
        if sha(src)!=r["sha256"]:
            raise ValueError("changed board")
        out=root/"bridge"/p.parts[-3]
        out.mkdir(parents=True)
        d=read(p.parent/"drc.json")
        payload=propose(src,d["unconnected_items"][0]["items"])
        row=dict(case=p.parts[-3],source_sha256=sha(src),status="no supported path")
        reports.append(row)
        if payload:
            dst=out/src.name
            for side in (".kicad_pro",".kicad_dru"):
                if src.with_suffix(side).exists():
                    shutil.copyfile(src.with_suffix(side),dst.with_suffix(side))
            save(out/"edit.json",payload)
            subprocess.run([os.environ["HASLAM_KICAD_PYTHON"],cad,src,dst,json.dumps(payload)],check=True)
            # pcbnew may rewrite the destination project on save. The
            # independent check must use exactly the enrolled rule files.
            for side in (".kicad_pro",".kicad_dru"):
                if src.with_suffix(side).exists():
                    shutil.copyfile(src.with_suffix(side),dst.with_suffix(side))
            result=out/"check.json"
            subprocess.run([os.environ["HASLAM_KICAD_CLI"],"pcb","drc","--format","json","--severity-error","-o",result,dst],check=True)
            for side in (".kicad_pro",".kicad_dru"):
                original,actual=src.with_suffix(side),dst.with_suffix(side)
                if original.exists()!=actual.exists() or original.exists() and sha(original)!=sha(actual):
                    raise ValueError("native check changed rule files")
            report=read(result)
            n=len(report["unconnected_items"])
            errors=len(report["violations"])
            row.update(board_sha256=sha(dst),status="native hold" if n or errors else "native clean",opens=n,errors=errors,
                       segments=len(payload["geometry"]["tracks"]))
            manifests[r["name"]].append(dict(board=r["name"],seed=r["seed"],arm="bridge",file=str(dst),sha256=sha(dst)))
        row["wall_s"]=time.monotonic()-start
        print(row["case"],row["status"])
    save(root/"bridge.json",reports)
    for board,entries in manifests.items():
        p=root/("bridge-"+board+".json")
        save(p,entries)
        print(board,sha(p))

if __name__=="__main__":
    run(*map(Path,sys.argv[1:]))
