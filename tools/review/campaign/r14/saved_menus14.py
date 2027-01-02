# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent saved-menu audit. Run releases as isolated processes without CAD on PATH."""
from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
import json
from math import isfinite
import os
from pathlib import Path
from subprocess import run

from compare14 import SMALL,LARGE,SEEDS,write
from context14 import review
from options14 import read,save,stamp,bundle
from blank_review14 import pin


def digest(obj):
    return sha256(json.dumps(obj,sort_keys=True,allow_nan=False,separators=(",",":")).encode()).hexdigest()


def encoded(d):
    return len(json.dumps(d,ensure_ascii=True,allow_nan=False,separators=(",",":")).encode())


def handoff(python,tool,path,folder,key=None):
    folder.mkdir(parents=True,exist_ok=True)
    name="handoff" if key is None else "choice-"+digest(key)
    result=folder/(name+".json")
    t=result.with_suffix(".time")
    ticket=result.with_suffix(".receipt")
    who=dict(program=stamp(tool),menu=stamp(path),label=key)
    if not ticket.exists():
        op=["--handoff"] if key is None else ["--variant",key]
        # Even the installed scientific packages are unavailable during replay.
        with result.open("xb") as f,result.with_suffix(".log").open("xb") as err:
            proc=run(["/usr/bin/time","-o",t,"-f","%e %U %S %M",python,"-I","-S",tool,
                      "--report",path,*op],cwd=folder,env={**os.environ,"PATH":"/nonexistent"},
                     stdout=f,stderr=err)
        if proc.returncode not in (0,1) or not result.stat().st_size:
            raise ValueError(f"no offline handoff for {folder.name} {name}")
        save(ticket,dict(who=who,code=proc.returncode,output=stamp(result),timing=stamp(t)))
    receipt=read(ticket)
    doc=read(result)
    if (receipt!=dict(who=who,code=int(doc["status"]=="held"),output=stamp(result),timing=stamp(t))
            or doc["status"] not in {"screen_only","held"} or stamp(path)!=who["menu"] or stamp(tool)!=who["program"]):
        raise ValueError("changed offline handoff")
    wall,user,kernel,peak=map(float,t.read_text().splitlines()[-1].split())
    return doc,dict(seconds=wall,cpu_s=user+kernel,rss_KiB=int(peak),size=encoded(doc))


def axes(d):
    for k,v in d["measurements"].items():
        yield None,k,dict(zip(d["order"],v,strict=True))
    for net,r in d["charge"]["sources"].items():
        for k,v in r["axes"].items():
            yield net,k,dict(zip(d["charge"]["order"],v,strict=True))


def lower(r,s):
    if r is None or s is None:
        return False
    a=max(r) if isinstance(r,list) else r
    b=min(s) if isinstance(s,list) else s
    if not isfinite(a) or not isfinite(b):
        raise ValueError("unmeasured")
    return a<b


def identity(full,short):
    if (short["recommended"] is not None or short["native"]!="unchecked" or
        short["report_digest"]!=digest(full) or any(short[k]!=full[k] for k in
        ("case_sha256","solver_version","baseline","status","not_shown"))):
        raise ValueError("different study")
    if full["holds"]:
        if (short["pending_review"]!=full["order"] or short["holds"]!=full["holds"]
                or any(k in short for k in ("measurements","charge","inspect","retained"))):
            raise ValueError("false credit on refusal")
        return False
    if (short["retained"]!=full["retained"] or short.get("build")!=full.get("build") or
            short.get("heat_coverage")!=full.get("heat_coverage")):
        raise ValueError("lost evidence")
    return True


def check_pair(doc,pair,key):
    if not identity(doc,pair):
        return
    order=list(dict.fromkeys((doc["baseline"],key)))
    if pair["order"]!=order or pair["board_sha256"]!={k:doc["board_sha256"][k] for k in order}:
        raise ValueError("unmatched choice")
    for net,axis,vals in axes(doc):
        data=pair["measurements"] if net is None else pair["charge"][net]
        if data[axis]!=[vals[x] for x in order]:
            raise ValueError("wrong column order")
    for k,r in doc["signed"].items():
        if pair["signed"].get(k,{})!={j:r[j] for j in order if j in r}:
            raise ValueError("lost polarity")


def lows(doc):
    rows={(None,axis):k for axis,k in doc["only_separated_minimum"].items()}
    for r in doc["charge"]["only_separated_minimum"]:
        rows[r["source"],r["axis"]]=r["id"]
    return rows


def measured(view):
    seen={}
    for k,r in view["inspect"].items():
        for s,m in [(None,r.get("low",{})),*r.get("low_charge",{}).items()]:
            for ax,value in m.items():
                if (s,ax) in seen:
                    raise ValueError("tied minimum")
                seen[s,ax]=(k,value)
    return seen


def check_summary(doc,short):
    if not identity(doc,short):
        return {}
    low=lows(doc)
    actual=measured(short)
    base=doc["baseline"]
    for s,ax,v in axes(doc):
        if s is not None and not (ax in ("source_pF","world_pF") or ax.startswith("victim_pF/")):
            continue
        label=low.get((s,ax))
        if label and all(k==label or lower(v[label],val) for k,val in v.items()):
            if actual.pop((s,ax),None)!=(label,v[label]):
                raise ValueError("unfaithful minimum")
        elif ax not in (short["unresolved"] if s is None else short["unresolved_charge"][s]):
            raise ValueError("false separation on display")
        extra=short.get("also_retained",{})
        if "also_retained" in short:
            if set(extra) != set(doc["retained"])-set(short["inspect"]):
                raise ValueError("lost non-leading option")
            for key,r in extra.items():
                better=r.get("lower",[]) if s is None else r.get("lower_charge",{}).get(s,[])
                if (ax in better)!=lower(v[key],v[base]):
                    raise ValueError("lost or spurious improvement")
        for key,r in {**short["inspect"],**extra}.items():
            higher=r.get("higher",[]) if s is None else r.get("higher_charge",{}).get(s,[])
            if (ax in higher)!=lower(v[base],v[key]):
                raise ValueError("hidden cost or false penalty")
    if actual:
        raise ValueError("extra minimum")
    return measured(short)


def remeasure(python,tool,p,out,old):
    """No score, human answer or prior measurement reaches the executable."""
    menu=p/"bound.json"
    charge=p/"charge.json"
    inputs=dict(charge=str(charge),case=old["case_sha256"],menu=stamp(menu),sources=stamp(charge))
    data=read(menu)
    if digest(dict(portfolio=data,sources=read(charge)))!=old["case_sha256"]:
        raise ValueError("changed sidecars")
    proof=read(p/"proof.json")
    files={k:v["files"] for k,v in proof.items()}
    def verify():
        if ({k:bundle(Path(f)) for k,f in data["boards"].items()}!=files or
                stamp(menu)!=inputs["menu"] or stamp(charge)!=inputs["sources"]):
            raise ValueError("input changed")
    verify()
    if "blank" in data:
        from native_blank14 import bind
        if bind(p)!=(data,read(p/"migration.json")):
            raise ValueError("unmatched blank context")
    new,timing=review(python,tool,menu,out,"field",inputs)
    verify()
    if new["solver_version"] not in {"0.12.6","0.12.7"} or old["solver_version"]!="0.12.4":
        raise ValueError("unexpected client version")
    for k in ("case_sha256","board_sha256","order","baseline","retained","pending_review",
              "holds","status","native","missing","signed","charge","conditional_nets"):
        if new[k]!=old[k]:
            raise ValueError(f"changed decision or identity on {p.name} {k}")
    if new["flags"]!=old["flags"]:
        # Client 0.12.5 names the changed locks on previously held drawings.
        # Validate against a separate file-only preflight on the same menu.
        geometry,_=review(python,tool,menu,out/"identity","identity",inputs)
        if not old["holds"] or any(geometry[k]!=old[k] for k in ("board_sha256","case_sha256")):
            raise ValueError("unmatched lock context")
        locks={k:v["locks"] for k,v in geometry["holds"].items() if v.get("locks")}
        expected={k:dict(v) for k,v in old["flags"].items()}
        for label,moves in locks.items():
            if not expected[label].get("withheld"):
                raise ValueError("added lock without a prior hold")
            expected[label]["placement_locks"]=moves
        if new["flags"]!=expected:
            raise ValueError("changed diagnostic beyond confirmed placement lock")
    for k in ("measurements","only_separated_minimum","vs_input"):
        if any(new[k].get(axis)!=v for axis,v in old[k].items()):
            raise ValueError("changes on a prior measurement")
    added=new["measurements"].keys()-old["measurements"].keys()
    if any(not name.startswith(("net_loss_uW/","net_drop_uV/","net_rise_K/")) for name in added):
        raise ValueError("unexpected new measurement")
    return new,timing


def roster(work):
    for b in sorted(SMALL|LARGE):
        for seed in SEEDS:
            yield "blank",work/"blank-check124"/f"{b}-{seed}"
    for r in read(work/"controls.json"):
        yield "edit",work/"paired-reviews-0.12.4"/r["study"]


def portfolio_set(work):
    """Use receipts from all enrolled slots, including unopposed ones."""
    state={}
    for kind,path in roster(work):
        key=kind,path.name
        if key in state:
            raise ValueError("duplicate comparison")
        files=[name for name in ("solo.json","no-pair.json","screen.json")
               if (path/name).is_file()]
        if len(files)!=1:
            raise ValueError("missing or contradictory comparison")
        name,=files
        doc=read(path/name)
        if name=="solo.json" and (kind!="blank" or len(doc["offers"])!=1):
            raise ValueError("invalid solo drawing")
        if name=="no-pair.json" and (kind!="edit" or doc["reason"]!="no routed alternatives"
                                      or doc["eligible"]!=[]):
            raise ValueError("invalid unmatched draft")
        if name=="screen.json" and len(doc["order"])<2:
            raise ValueError("no comparison in measured slot")
        state[key]=name=="screen.json"
    if Counter(k for k,n in state)!={"blank":24,"edit":27}:
        raise ValueError("incomplete registration")
    return state


def verify_roster(work,result):
    state=portfolio_set(work)
    reported={(r["kind"],r["case"]):r["status"]!="unopposed" for r in result}
    if state!=reported or len(reported)!=len(result):
        raise ValueError("unmatched result set")


def main(work,python,tool,out,summary,partial,refresh,one):
    out.mkdir(exist_ok=True)
    pin(out/"package.json",dict(artifact=stamp(tool),refresh=refresh))
    result=[]
    actions=[]
    live=0
    for kind,path in roster(work):
        name=path.name
        if one and name!=one:
            continue
        context=dict(kind=kind,case=name)
        folder=out/(kind+"-"+name)
        if (path/"solo.json").is_file() or (path/"no-pair.json").is_file():
            result.append(dict(context,status="unopposed"))
            continue
        if partial and not (path/("result.json" if kind=="blank" else "screen.json")).is_file():
            continue
        folder.mkdir(exist_ok=True)
        source=path/"screen.json"
        old=read(source)
        doc=old
        if old["solver_version"]!="0.12.4" or (old["status"]=="held")!=bool(old["holds"]):
            raise ValueError("unsupported original result")
        if refresh:
            doc,timing=remeasure(python,tool,path,folder/"replay",old)
            context.update(solve_cpu_s=timing["cpu_s"],solve_s=timing["elapsed_s"],
                           solve_KiB=timing["rss_KiB"],extra_axes=len(doc["measurements"])-len(old["measurements"]))
            source=folder/"replay/screen.json"
        z,tm=handoff(python,tool,source,folder)
        found=check_summary(doc,z)
        n=0
        for k in doc["order"]:
            details,t=handoff(python,tool,source,folder,k)
            check_pair(doc,details,k)
            actions.append(dict(kind=kind,case=name,choice=k,mode="pair",**t))
            n+=1
        actions.append(dict(kind=kind,case=name,choice="",mode="handoff",**tm))
        result.append(dict(context,status=doc["status"],version=doc["solver_version"],
                      layouts=n,shown_minima=len(found),original_bytes=encoded(old),report_bytes=encoded(doc),
                      without_minimum=len(z.get("also_retained",{})),
                      extra_costs=sum(bool(v.get("higher") or v.get("higher_charge"))
                                      for v in z.get("also_retained",{}).values()),
                      handoff_bytes=tm["size"],menu_sha256=stamp(source),brief_sha256=stamp(folder/"handoff.json")))
        live+=1
        print(kind,name,doc["status"],n,len(found),encoded(doc),tm["size"],flush=True)
    if not partial and one is None:
        verify_roster(work,result)
    if live!=sum(v["status"]!="unopposed" for v in result) or not result:
        raise ValueError("missing receipts")
    dest=out/summary
    dest.mkdir()
    write(dest/"menus.csv",result)
    if actions:
        write(dest/"reads.csv",actions)
    print(dict(Counter(x["status"] for x in result)),len(actions),"offline readbacks")


if __name__=="__main__":
    p=ArgumentParser()
    for a in ("work","python","tool","out"):
        p.add_argument(a,type=lambda v:Path(v).absolute())
    p.add_argument("summary")
    p.add_argument("--refresh",action="store_true")
    p.add_argument("--partial",action="store_true")
    p.add_argument("--one")
    main(**vars(p.parse_args()))
