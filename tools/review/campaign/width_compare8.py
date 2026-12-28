# SPDX-License-Identifier: GPL-3.0-or-later
"""Review after routing from the same poses, with and without load-aware initial widths.

Run from the width_finish8 staging directory. Use the two captured
acquisition choices, never the best outcome of a field comparison.
"""
import argparse
from pathlib import Path

from driver8 import BOARD
from fixtures8 import read, save, sha
from finish8 import check_stats
from finish_score8 import effects, summarize
from fresh_report8 import caption
from host_score8 import evidence
from outcomes8 import PHYSICAL, csv_file, load


def pair(root, host, cold, key):
    host, cold = root/host,root/cold
    match = read(cold/"matched.json")
    proof = read(cold/"checks.json")
    if (match["failures"] or match["audit"]!=sha(cold/"checks.json")
            or proof["plan"]!=sha(host/"plan.json")
            or read(host/"plan.json")["starts_sha256"]!=sha(root/"starts.json")):
        raise ValueError("incomplete or changed grades")
    case = match["records"][key]
    cert = proof["records"][key]
    chosen = case["selected"]
    if (not chosen or chosen!=cert["selected"] or
            sha(host/key/"trials/comparison.json")!=cert["files"]["trials/comparison.json"] or
            read(host/key/"trials/comparison.json")["recommended"]!=chosen):
        raise ValueError("changed selection")
    def one(trial):
        path = host/key/"trials"/trial/BOARD
        if sha(cold/key/trial/"stats.json")!=cert["rows"][trial]["verification_sha256"]:
            raise ValueError("changed stats")
        item = evidence(key,trial,case["rows"][trial],host,cold)
        check_stats(item["raw"],key,path,cold/key/trial,parent=root/"starts"/key/BOARD)
        return dict(**item,path=path,trial=trial)
    return one("input"),one(chosen)


def describe(data):
    # Cold pickup is volts. Report the range over the two grids.
    s = caption(data)
    vals=data["sample"].get("worst_pickup.peak")
    if vals:
        s+=f"   /   pickup {1e3*min(vals):.2f}–{1e3*max(vals):.2f} mV"
    return s


def run(joint,out,images):
    from render import render
    selection = read(Path("selection.json"))
    if selection["joint"]!=sha(joint/"starts.json") or selection["starts"]!=sha(Path("starts.json")):
        raise ValueError("width experiment changed")
    previous = read(joint/"starts.json")
    current = read(Path("starts.json"))
    if set(current)!={k for k,v in previous.items() if v["seed"]==347}:
        raise ValueError("incomplete paired assignment")
    out.mkdir()
    pairs=[]
    rows=[]
    for key,job in current.items():
        base = previous[key]
        for k in ("board","checks_sha256","seed"):
            if base[k]!=job[k]:
                raise ValueError("changed "+k)
        if (job["parent"]!=base["board_sha256"] or
                any(sha(p/"starts"/key/BOARD)!=h["board_sha256"] for p,h in
                    [(joint,base),(Path(),job)])):
            raise ValueError("different placed parent")
        data={}
        data["joint"],data["joint_review"] = pair(joint,"driver","independent",key)
        data["width"],data["width_review"] = pair(Path(),"sweep10","independent10",key)
        name = job["board"]
        human = load(name,"human")
        for label,row in data.items():
            if row["raw"]["sources"]!=human["raw"]["sources"]:
                raise ValueError("different probes, build or roles on "+key)
            s=row["sample"]
            rows.append(dict(key=key,arm=label,trial=row["trial"],sha256=sha(row["path"]),
                        **{axis:s.get(axis) for axis in PHYSICAL}))
        data["human"]=dict(**human,path=Path("checks")/name/"human"/BOARD)
        for a,b in (("width","joint"),("joint_review","joint"),("width_review","width"),
                    ("width_review","joint_review"),("width","joint_review"),("width_review","human")):
            pairs.append(effects(key,"joint",a+"-"+b,data[a],data[b]))
        if key in images:
            labels=dict(human="Human",joint="Default widths",width="Load-aware widths",
                        joint_review="Default + review",width_review="Load-aware + review")
            items=[dict(path=str(data[k]["path"]),label=title,caption=describe(data[k]))
                   for k,title in labels.items() if data[k]["sample"]]
            title=read(Path("data")/name/"brief.json")["title"]
            render(dict(board=key+"-width",title=title,items=items),out)
    summary={k:summarize([row for row in pairs if row["comparison"]==k])
             for k in sorted(set(row["comparison"] for row in pairs))}
    csv_file(out/"pairs.csv",pairs)
    csv_file(out/"measurements.csv",rows)
    save(out/"summary.json",summary)
    for name,s in summary.items():
        print(name,s["complete"],s["both"],round(s["mean_saved_pct"],2),
              s["directions"]["worst_pickup.peak"])


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("joint",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("--images",nargs="*",default=[])
    run(**vars(p.parse_args()))
