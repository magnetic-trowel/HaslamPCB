# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only follow-up on the R14 Chime and Rails mechanical holds."""
import argparse
from collections import Counter
import csv
from fractions import Fraction
from hashlib import sha256
import json
import math
from pathlib import Path

from haslam.board.sexpr import first, kids, parse, value


def integer(x):
    q=Fraction(x)
    if q.denominator!=1:
        raise ValueError("unsupported grid")
    return int(q)


def nm(s):
    return integer(Fraction(s)*10**6)


def xy(p):
    return nm(p[1]),nm(p[2])


def transform(point,center,rotation):
    # KiCad front side, clockwise in board (downward y) coordinates.
    n=integer(Fraction(rotation)/90)%4
    x,y=point
    for _ in range(n):
        x,y=y,-x
    return center[0]+x,center[1]+y


def world(f,p):
    at=first(f,"at")
    if value(f,"layer")!="F.Cu":
        raise ValueError("unsupported side")
    return transform(xy(p),xy(at),at[3] if len(at)>3 else 0)


def footprints(p):
    out={}
    for f in kids(parse(p.read_text(encoding="utf8")),"footprint"):
        refs=[r[2] for r in kids(f,"property") if r[1]=="Reference"]
        if refs:
            if refs[0] in out and list(kids(f,"pad")):
                raise ValueError("ambiguous ref")
            out[refs[0]]=f
    return out


def primitives(f,layer):
    return [i for i in f if isinstance(i,list) and i[0].startswith("fp_")
            and i[0]!="fp_text" and value(i,"layer")==layer]


def lines(f):
    segments=[]
    for p in primitives(f,"F.CrtYd"):
        if p[0]!="fp_line":
            raise ValueError("expected lines")
        a,b=[world(f,first(p,k)) for k in ("start","end")]
        if (a[0]==b[0])==(a[1]==b[1]):
            raise ValueError("expected rectilinear outline")
        segments.append((a,b))
    if set(Counter(pt for line in segments for pt in line).values())!={2}:
        raise ValueError("open contour")
    return segments


def circle(f):
    p,=primitives(f,"F.CrtYd")
    if p[0]!="fp_circle":
        raise ValueError("expected circle")
    c,e=[world(f,first(p,k)) for k in ("center","end")]
    d2=sum((x-y)**2 for x,y in zip(c,e))
    r=math.isqrt(d2)
    if r*r!=d2:
        raise ValueError("nonintegral radius")
    return c,r


def distance(edge,c):
    a,b=edge
    pt=tuple(min(max(x,min(i,j)),max(i,j)) for x,i,j in zip(c,a,b))
    return sum((x-y)**2 for x,y in zip(pt,c)),pt


def bounds(x,y,r,n=65536):
    # Monotonically decreasing circular cap over [x,sqrt(r²-y²)].
    # Scale to sub-nm integers and bound every strip by exact square roots.
    s=10**6
    x,y,r=x*s,y*s,r*s
    end=math.isqrt(r*r-y*y)
    if end<=x:
        raise ValueError("no resolvable cap")
    lo=hi=0
    a=x
    for i in range(1,n+1):
        b=x+(end-x)*i//n
        lo+=(b-a)*(math.isqrt(r*r-b*b)-y)
        hi+=(b-a)*(math.isqrt(r*r-a*a)+1-y)
        a=b
    hi+=math.isqrt(r*r-end*end)+1-y
    return Fraction(lo,s*s),Fraction(hi,s*s)


def chord(x,y,r,n=71):
    points=[(round(r*math.cos(2*math.pi*j/n)),round(r*math.sin(2*math.pi*j/n)))
            for j in range(n)]
    (a,b),(c,d)=next((u,v) for u,v in zip(points,points[1:]) if u[0]>x>v[0] and u[1]<y<v[1])
    return round(a+Fraction((c-a)*(y-b),d-b))-x,round(b+Fraction((d-b)*(x-a),c-a))-y


def chime(fps):
    u,t=fps["U1"],fps["TP_VBUS1"]
    c,r=circle(t)
    walls=lines(u)
    if len(walls)!=16 or r!=1000000:
        raise ValueError("unexpected contact geometry")
    candidates=sorted(distance(edge,c) for edge in walls)
    (d2,p),(d3,q)=candidates[:2]
    if d2>=r*r or p!=q or any(d<r*r for d,_ in candidates[2:]):
        raise ValueError("not a single exterior corner")
    x,y=p[0]-c[0],c[1]-p[1]
    if min(x,y)<=0 or (d2,d3)!=(x*x+y*y,)*2:
        raise ValueError("unexpected orientation")
    fab,=primitives(u,"F.Fab")
    polygon=[world(u,k) for k in kids(first(fab,"pts"),"xy")]
    if not polygon:
        raise ValueError("missing Fab outline")
    pad,=kids(t,"pad")
    if (pad[3]!="circle" or world(t,first(pad,"at"))!=c
            or xy(first(pad,"size"))!=(10**6,10**6)):
        raise ValueError("unexpected test pad")
    # The U1 pad boxes are upper bounds for the roundrect copper.
    boxes=[]
    for contact in kids(u,"pad"):
        if contact[3]!="roundrect":
            raise ValueError("unexpected pad")
        at=first(contact,"at")
        center=world(u,at)
        a,b=xy(first(contact,"size"))
        if integer(Fraction(at[3])/90)%2:
            a,b=b,a
        boxes.append(center[1]+b//2)
    dx,dy=chord(x,y,r)
    lo,hi=bounds(x,y,r)
    return dict(center_nm=c,corner_nm=p,radius_nm=r,squared_distance_nm2=d2,
                penetration_um=(r-math.sqrt(d2))/1000,
                area_bounds_um2=[float(lo/10**6),float(hi/10**6)],
                snapped_legs_nm=[dx,dy],snapped_area_mm2=dx*dy/2e12,
                fab_y_clearance_to_courtyard_nm=c[1]-r-max(p[1] for p in polygon),
                pad_y_clearance_to_pad_nm=c[1]-500000-max(boxes))


def rails(fps):
    # Check every reported body pair across the Rails placements.
    hits=[]
    for a,b in (("R6","C1"),("D1","C2"),("D8","D7"),("R6","R5"),("R5","D6"),("D8","U3"),("D5","R4")):
        edges=lines(fps[a])
        if b in ("C1","C2"):
            center,r=circle(fps[b])
            if min(distance(e,center)[0] for e in edges)<r*r:
                hits.append([a,b])
        else:
            def box(edges):
                pts=set(p for line in edges for p in line)
                x,y=map(set,zip(*pts))
                if len(pts)!=4 or len(x)!=2 or len(y)!=2:
                    raise ValueError("expected rectangle")
                return sorted(x),sorted(y)
            if all(max(x,u)<min(y,v) for (x,y),(u,v) in zip(box(edges),box(lines(fps[b])))):
                hits.append([a,b])
    return hits


def test():
    assert [transform((2,3),(0,0),a) for a in (0,90,180,270,-90)]==[(2,3),(3,-2),(-2,-3),(-3,2),(-3,2)]
    assert nm("0.000001")==1 and nm("-1.05")==-1050000
    assert distance(((0,0),(0,5)),(3,9))[0]==25
    assert distance(((0,0),(0,5)),(3,8))[0]<25
    assert distance(((0,0),(0,5)),(3,10))[0]>25
    assert transform((-2050000,-1500000),(104294818,67396373),90)==(102794818,69446373)
    assert chord(294818,953627,1000000)==(3303,977)
    lo,hi=bounds(294818,953627,1000000)
    assert 5968000<lo<hi<5969000
    a,b=bounds(2948180,9536270,10000000)
    assert a/100<hi and lo<b/100


def audit(runner,grade,lead):
    human=runner/"selection/data/chime/human.kicad_pcb"
    result=chime(footprints(human))
    failures={}
    counts={}
    for name in ("primary","ablation","feedback","host","pour","controls"):
        with (grade/(name+"-gates.csv")).open(newline="") as stream:
            rows=list(csv.DictReader(stream))
        held=[r for r in rows if r["mechanical"]=="False"]
        counts[name]=[len(held),len(rows)]
        for row in held:
            board,seed,arm=[row[k] for k in ("board","seed","arm")]
            key=board+"-"+seed
            if arm=="host":
                p=runner/"host"/board/seed/"board.kicad_pcb"
            else:
                path=runner if arm in ("raw","retry") else lead/"supp"
                p=path/"runs"/key/arm/"board.kicad_pcb"
            if sha256(p.read_bytes()).hexdigest()!=row["sha256"]:
                raise ValueError("mismatched gate")
            f=footprints(p)
            if board=="chime":
                if chime(f)!=result:
                    raise ValueError("different contact")
            elif board=="rails":
                pairs=rails(f)
                if not pairs:
                    raise ValueError("unexplained mechanical hold")
                failures[key+"-"+arm]=pairs
            else:
                raise ValueError("additional hold")
    return dict(chime=result,mechanical_holds_and_rows=counts,rails_pairs=failures)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("runner","grade","lead"):
        p.add_argument(name,type=Path,nargs="?")
    args=p.parse_args()
    test()
    if args.runner:
        print(json.dumps(audit(args.runner,args.grade,args.lead),indent=2))
    else:
        print("self-tests passed")
