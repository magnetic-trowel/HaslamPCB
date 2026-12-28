# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise signed DC tap observations with the installed no-CAD client.

Pin the physical boards, source currents, tap identities and terminal order
to the independent sense8 study. A second run on the same bytes omits the
tap check. Existing physical samples must remain unchanged. Use a new local
output directory for each release.
"""
import argparse
from collections import Counter, defaultdict
import math
from pathlib import Path
from statistics import median

from fixtures8 import read, save, sha
from runtime8 import invoke


def manifest(location, rows):
    a = read(location/"portfolio.json")
    taps = {f:rows[0][f] for f in ("net","positive","negative")}
    name = rows[0]["label"]
    if a["baseline"]!="input" or "sense" in a["checks"] or a["pitch_mm"]!=.5:
        raise ValueError("unexpected measurement setup")
    if set(a["boards"])!={r["choice"] for r in rows} or len(a["boards"])!=len(rows):
        raise ValueError("missing or duplicate board")
    for row in rows:
        board = (location/a["boards"][row["choice"]]).resolve()
        if (sha(board)!=row["board_sha256"] or a["loads"].get(taps["net"])!=row["injection_A"]
                or any(row[k]!=v for k,v in taps.items()) or row["label"]!=name):
            raise ValueError("different geometry, load or taps")
        a["boards"][row["choice"]] = str(board)
    return a, {name:taps}


def extract(row, record, control):
    name = row["label"]
    axis = "sense_V/"+name
    if (record["board_sha256"]!=row["board_sha256"] or control["board_sha256"]!=row["board_sha256"]
            or any(record["sense"][name][k]!=row[k] for k in ("net","positive","negative"))):
        raise ValueError("measurement identity mismatch")
    if record["issues"] or control["issues"]:
        raise ValueError("need successful portfolio measurements")
    before = control["samples"]
    after = record["samples"]
    if set(before)|{axis}!=set(after):
        raise ValueError("changed axis set")
    for k,seq in before.items():
        if not all(math.isclose(x,y,rel_tol=2e-10,abs_tol=1e-18)
                   for x,y in zip(seq,after[k],strict=True)):
            raise ValueError("measurement changed on "+k)
    taps = record["signed"][axis]
    if after[axis]!=list(map(abs,taps)):
        raise ValueError("different ranking magnitude")
    return dict(key=row["key"],choice=row["choice"],board_sha256=row["board_sha256"],
                signed_V=taps,prior_samples=sum(map(len,before.values())))


def run(exe,host,cases,out):
    data=read(cases)
    groups=defaultdict(list)
    for row in data:
        groups[row["key"]].append(row)
    out.mkdir(parents=True)
    result=[]
    times=[]
    for i,(key,rows) in enumerate(sorted(groups.items())):
        source=host/key/"trials"
        portfolio, tap = manifest(source,rows)
        here=out/key
        here.mkdir()
        observed={}
        elapsed={}
        for mode in (("base","taps") if i%2==0 else ("taps","base")):
            p=here/(mode+"-portfolio.json")
            spec=dict(portfolio)
            if mode=="taps":
                spec["checks"]=dict(spec["checks"],sense=tap)
            save(p,spec)
            timing,report=invoke(exe,here,mode,"--portfolio",p,"--refine")
            if not report or timing["exit"] or report["unresolved"]:
                raise ValueError("incomplete "+key+" "+mode)
            observed[mode]=report
            elapsed[mode]=timing
        current,prior=observed["taps"],observed["base"]
        elapsed["card"],card=invoke(exe,here,"card","--report",here/"taps.json","--next")
        if not card or elapsed["card"]["exit"] or card["recommended"]!=current["recommended"]:
            raise ValueError("missing card")
        metric="sense_V/"+rows[0]["label"]
        for which in ("primary","alternative"):
            if which not in card:
                continue
            option=card[which]
            value,=option["sense"]
            for n,k in (("input","before_uV"),(option["choice"],"after_uV")):
                if not math.isclose(value[k],current["records"][n]["signed"][metric][-1]*1e6,rel_tol=5.01e-6):
                    raise ValueError("incorrect signed offset on card")
        times.append(dict(key=key,elapsed=elapsed,choice=[prior["recommended"],current["recommended"]],
                          frontier=[prior["frontier"],current["frontier"]]))
        for row in rows:
            k=row["choice"]
            result.append(extract(row,current["records"][k],prior["records"][k]))
        print(key,times[-1]["choice"],times[-1]["frontier"],flush=True)
    save(out/"replay.json",dict(cases_sha256=sha(cases),records=result,groups=times))
    print("prior observations",sum(r["prior_samples"] for r in result),
          "median CPU", {k:median(x["elapsed"][k]["cpu_s"] for x in times) for k in ("base","taps","card")})


def check(out, cases, reference):
    runs=read(out/"replay.json")
    if runs["cases_sha256"]!=sha(cases):
        raise ValueError("changed case file")
    def index(rows):
        items={(r["key"],r["choice"]):r for r in rows}
        if len(items)!=len(rows) or not items:
            raise ValueError("duplicate or missing record")
        return items
    requests=index(read(cases))
    rows=index(runs["records"])
    refs=index(read(reference))
    if not requests.keys()==rows.keys()==refs.keys():
        raise ValueError("incomplete control")
    errors=[]
    count=Counter()
    for k,r in rows.items():
        ref=refs[k]
        if (r["board_sha256"]!=ref["board_sha256"] or
                any(ref[n]!=v for n,v in requests[k].items())):
            raise ValueError("different physical measurement")
        seq=ref["fem"]
        seen=set()
        for j,s in enumerate(seq):
            if s["pitch_mm"]!=.5/2**j:
                raise ValueError("different grid")
            if s["mesh_sha256"] in seen:
                count["repeated"]+=1
                continue
            err=abs(s["signed_V"]-r["signed_V"][len(seen)])
            errors.append(err)
            seen.add(s["mesh_sha256"])
            count["checked"]+=1
        if len(seen)!=len(r["signed_V"]):
            raise ValueError("incorrect mesh count")
    print(dict(count), "max error V",max(errors))
    if max(errors)>1e-14:
        raise ValueError("different signed observation from the same DC field")
    save(out/"checked.json",dict(count=count,maximum_V=max(errors),reference=sha(reference)))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("out",type=Path)
    p.add_argument("cases",type=Path)
    sub=p.add_subparsers(dest="command",required=True)
    a=sub.add_parser("run")
    a.add_argument("exe",type=Path)
    a.add_argument("host",type=Path)
    sub.add_parser("check").add_argument("reference",type=Path)
    opt=vars(p.parse_args())
    (run if opt.pop("command")=="run" else check)(**opt)
