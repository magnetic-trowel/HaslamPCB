# SPDX-License-Identifier: GPL-3.0-or-later
"""Reconstruct first strict availability under any single per-start budget.

This replay never reruns a partial router step or gives a timed-out attempt
an extension. Waits, cached inputs and shared stages are charged exactly
as recorded by the registered experiment. The independent referee is offline.
"""
from argparse import ArgumentParser
from math import ceil,isfinite
from pathlib import Path

from compare14 import PRIMARY, SMALL,LARGE,SEEDS,write
from policy14 import rows,flag,indexed
from showcase14 import label,paint


def receipts(payments):
    book=indexed(payments,lambda v:(v["case"],v["method"],v["policy"]))
    for b in sorted(SMALL|LARGE):
        for s in SEEDS:
            for m in PRIMARY:
                a,d=[book.pop((f"{b}-{s}",m,p)) for p in ("first","both")]
                sec=[float(v["elapsed_s"]) for v in (a,d)]
                tok=[int(v["tokens"]) for v in (a,d)]
                v,w=flag(a["any_strict"]),flag(d["any_strict"])
                if (v and not w or flag(a["first_strict"])!=v or flag(d["first_strict"])!=v
                      or (a["calls"],d["calls"])!=("1","2") or not all(map(isfinite,sec))
                      or not 0<sec[0]<sec[1] or not 0<tok[0]<tok[1]):
                    raise ValueError("invalid cumulative timing or conflicting verdict")
                step=0 if v else 1 if w else None
                yield dict(board=b,seed=s,complexity="simple" if b in SMALL else "complex",
                           method=m,attempt=step+1 if w else None,
                           first_valid_s=sec[step] if w else None,
                           first_valid_tokens=tok[step] if w else None,final_s=sec[1],final_tokens=tok[1])
    if any(k[2] in ("first","both") for k in book):
        raise ValueError("unknown charges")


def attain(cases,resource):
    valid="first_valid_"+resource
    events={0}|{v[valid] for v in cases if v[valid] is not None}
    events.add(max(v["final_"+resource] for v in cases))
    methods={m:sorted(v[valid] for v in cases if v["method"]==m and v[valid] is not None)
             for m in PRIMARY}
    for value in sorted(events):
        yield dict(resource=resource,budget=value,
                   **{m:sum(cost<=value for cost in times) for m,times in methods.items()})


def curve(entries):
    for scope in ("all","simple","complex"):
        sample=[r for r in entries if scope=="all" or scope==r["complexity"]]
        for res in ("s","tokens"):
            for v in attain(sample,res):
                yield dict(scope=scope,starts=len(sample)//len(PRIMARY),**v)


def costs(times):
    for scope in ("all","simple","complex"):
        for res in ("s","tokens"):
            entries=[r for r in times if r["scope"]==scope and r["resource"]==res]
            for n in range(1,entries[0]["starts"]+1):
                yield dict(scope=scope,valid=n,resource=res,
                    **{m:next((v["budget"] for v in entries if v[m]>=n),None) for m in PRIMARY})


def chart(times):
    s=['<svg xmlns="http://www.w3.org/2000/svg" width="1690" height="780" viewBox="0 0 1690 780">',
       '<rect width="1690" height="780" fill="#f1f6f6"/>',
       label(42,53,"Valid layouts at equal time or token budgets",35,bold=True),
       label(42,95,"Each circuit has three starts. Count the first verified layout per start. The token curves for R13 and R14 overlap through 22 starts.",21)]
    colors={"Astra":"#975014","R13":"#6551ad","R14":"#037969"}
    styles={"Astra":"8 4","R13":"14 5","R14":"none"}
    for m,x in zip(PRIMARY,[1112,1320,1487]):
        s.extend([f'<path d="M{x},43h60" stroke="{colors[m]}" stroke-width="5" fill="none" stroke-dasharray="{styles[m]}"/>',
                  label(x+68,52,m,24,colors[m],bold=True)])
    for x,resource,caption in ((40,"s","Cumulative seconds"),(862,"tokens","Cumulative model tokens, thousands")):
        data=[v for v in times if v["scope"]=="all" and v["resource"]==resource]
        step=100 if resource=="s" else 10000
        maximum=step*ceil(data[-1]["budget"]/step)
        left=x+64
        def X(b):
            return left+648*b/maximum
        def Y(n):
            return 601-16.5*n
        s.append(f'<rect x="{x}" y="130" width="786" height="545" rx="12" fill="white"/>')
        s.append(label(x+24,173,caption,23,bold=True))
        for n in (0,6,12,18,24):
            s.extend([f'<path d="M{left},{Y(n)}h648" stroke="#c4d4d5" stroke-width="1.5"/>',
                      label(left-14,Y(n)+7,str(n),20,right=True)])
        for b in range(0,maximum+1,step):
            s.extend([f'<path d="M{X(b)},601v9" stroke="#849699" stroke-width="1.5"/>',
                      label(X(b)+8,639,str(int(b/(1 if resource=="s" else 1000))),20,right=True)])
        for m in colors:
            d=f"M{left},601"+"".join(f'H{X(v["budget"]):.2f}V{Y(v[m]):g}' for v in data)+f"H{X(maximum)}"
            s.append(f'<path d="{d}" stroke="{colors[m]}" stroke-width="4" fill="none" stroke-dasharray="{styles[m]}"/>')
            n=data[-1][m]
            dy=0 if n!=data[-1]["R14"] else -6
            if m=="R13":
                dy+=5
            s.append(label(x+766,Y(n)+6+dy,str(n),20,colors[m],bold=True,right=True))
    s.extend([label(42,718,"Two attempts per method. No credit for unfinished work. The router, native checks and model waits count toward time.",20),
        label(42,751,"Token totals include cached inputs. Shared work is charged to each method. Independent field grading is separate.",20),
        "</svg>"])
    return "".join(s)


def main(stops,out):
    received=list(receipts(rows(stops)))
    times=list(curve(received))
    minimum=list(costs(times))
    out.mkdir()
    write(out/"first-available.csv",received)
    write(out/"by-budget.csv",times)
    write(out/"budgets.csv",minimum)
    paint(chart(times),out/"budget")
    for v in minimum:
        if v["scope"]=="all" and v["valid"] in {12,18,23,24}:
            print(v)


if __name__=="__main__":
    p=ArgumentParser()
    p.add_argument("stops",type=Path)
    p.add_argument("out",type=Path)
    main(**vars(p.parse_args()))
