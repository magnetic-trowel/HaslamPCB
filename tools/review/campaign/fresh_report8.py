# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare newly routed poses with their post-review descendants. Run in the
fresh_finish8 staging directory, after the independent regrade and match.
"""
import argparse
from pathlib import Path

from driver8 import BOARD, plans
from fixtures8 import read, save, sha
from finish8 import check_stats
from finish_score8 import effects, summarize
from fresh_finish8 import receipt
from host_score8 import evidence
from outcomes8 import csv_file, load, observed


def control(root, key, arm, plan, human):
    row=plan["rows"][key+"-ordinary"]
    pool=row[arm]
    path,stats,route=receipt(root,pool,key.split("-")[0],plan)
    cold=root/"checks"/pool
    if stats.get("error") or stats["sources"]!=human["raw"]["sources"]:
        raise ValueError("incompatible routing reference")
    if stats["clean"] and stats["status"]!="done":
        raise ValueError("pending full verification for "+pool)
    sample=observed(stats,read(cold/"audit.json"))
    data=dict(raw=stats,sample=sample)
    return data,cold/BOARD,route


def caption(data, info=None):
    s=data["sample"]
    loss=s["probe_W"][-1]
    drop=s["drop_V"][-1]
    energy=f"{loss*1e3:.3f} mW" if loss>=1e-3 else f"{loss*1e6:.3f} µW"
    voltage=f"{drop*1e3:.3f} mV" if drop>=1e-3 else f"{drop*1e6:.2f} µV"
    parts=[energy, voltage]
    if info:
        if info["change"] is not None:
            parts.append(f'{info["change"]:+.2f} mm² SW')
        if info["new"] is not None:
            n=len(info["new"])
            parts.append(f"{n} new land flag"+("s" if n!=1 else ""))
    return "   /   ".join(parts)


def marks(choice,base,raw):
    old=raw["records"]["input"]
    new=raw["records"][choice["trial"]]
    warnings=None
    if old["lands_checked"] and new["lands_checked"]:
        warnings=sorted(set(new["land_warnings"])-set(old["land_warnings"]))
    delta=None
    if "area_mm2" in choice["sample"] and "area_mm2" in base["sample"]:
        delta=choice["sample"]["area_mm2"][-1]-base["sample"]["area_mm2"][-1]
    return dict(new=warnings,change=delta)


def compare(source,host,ind,output,images,show_raw=False):
    from render import render
    selection=read(Path("selection.json"))
    plan=read(source/"plan.json")
    if (selection["source"]!=sha(source/"plan.json") or selection["arm"]!="joint" or
            selection["starts"]!=sha(Path("starts.json"))):
        raise ValueError("mismatched routing population")
    match=read(ind/"matched.json")
    grade=read(ind/"checks.json")
    if (match["failures"] or match["audit"]!=sha(ind/"checks.json") or
            grade["plan"]!=sha(host/"plan.json") or match["records"].keys()!=plans().keys()):
        raise ValueError("incomplete verification")
    pairs=[]
    rows=[]
    output.mkdir(parents=True,exist_ok=True)
    labels={"human":"Human","stock":"Seed placement","joint":"Joint placement",
            "choice":"Joint + review","other":"Measured alternative"}
    if show_raw:
        labels={"human":"Human","raw":"Model placement","joint":"Joint placement",
                "choice":"Joint + review","other":"Measured alternative"}
    for key,job in read(Path("starts.json")).items():
        human=load(job["board"],"human")
        pool={"human":(human,Path("checks")/job["board"]/"human"/BOARD,None)}
        for arm in ("raw","stock","joint"):
            pool[arm]=control(source,key,arm,plan,human)
        if job["route"]!=pool["joint"][2]:
            raise ValueError("route changed for "+key)
        record=match["records"].get(key)
        meta={}
        if record and record["selected"]:
            raw=read(host/key/"trials/comparison.json")
            if sha(host/key/"trials/comparison.json")!=grade["records"][key]["files"]["trials/comparison.json"]:
                raise ValueError("changed comparison")
            for label,trial in (("base","input"),("choice",record["selected"]),("other",record["alternative"])):
                if not trial:
                    continue
                folder=ind/key/trial
                if grade["records"][key]["rows"][trial]["verification_sha256"]!=sha(folder/"stats.json"):
                    raise ValueError("changed verification")
                item=evidence(key,trial,record["rows"][trial],host,ind)
                path=host/key/"trials"/trial/BOARD
                check_stats(item["raw"],key,path,folder,parent=Path("starts")/key/BOARD)
                pool[label]=(dict(item,trial=trial),path,None)
                if label!="base":
                    meta[label]=marks(pool[label][0],pool["base"][0],raw)
        for label,(data,path,route) in pool.items():
            r=data["raw"]
            sample=data["sample"]
            row=dict(key=key,label=label,trial=data.get("trial"),status=r["status"],clean=r["clean"],
                     opens=r["opens"],errors=sum(r["errors"].values()),contract=len(r["contract_issues"]),
                     sha256=sha(path),refilled_sha256=r["refilled_sha256"],
                     probe_W=sample.get("probe_W",[None])[-1],drop_V=sample.get("drop_V",[None])[-1],
                     **meta.get(label,{}))
            rows.append(row)
            for ref in ("human","raw","stock","joint","base","choice"):
                if label in ("base","human") or label==ref or ref not in pool:
                    continue
                if ref in ("base","choice") and label not in ("choice","other"):
                    continue
                pairs.append(effects(key,label,label+"-"+ref,data,pool[ref][0]))
        if key in images:
            items=[]
            for label,title in labels.items():
                if label not in pool:
                    continue
                sample,path,_=pool[label]
                if not sample["sample"] or not sample["raw"]["clean"]:
                    raise ValueError("choose a measured example")
                items.append(dict(path=str(path),label=title,caption=caption(sample,meta.get(label))))
            title=read(Path("data")/job["board"]/"brief.json")["title"]
            render(dict(board=key+"-fresh",title=title,items=items),output)
    names=sorted(set(r["comparison"] for r in pairs))
    scores={name:summarize([r for r in pairs if r["comparison"]==name]) for name in names}
    for name,stats in scores.items():
        print(name,stats["complete"],stats["total"],stats["both"])
    csv_file(output/"pairs.csv",pairs)
    csv_file(output/"boards.csv",rows)
    save(output/"summary.json",scores)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("source","host","ind","output"):
        parser.add_argument(name,type=Path)
    parser.add_argument("--images",nargs="*",default=[])
    parser.add_argument("--show-raw",action="store_true",
                        help="show the original model placement in place of the seed placement")
    compare(**vars(parser.parse_args()))
