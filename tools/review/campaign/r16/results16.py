# SPDX-License-Identifier: GPL-3.0-or-later
"""Use the same native gates and interval rules in both generations."""
from argparse import ArgumentParser
from pathlib import Path
from collections import Counter
# Report geometry limits separately for each protocol.

from assess15 import collect,probes,submissions,eligible,reference,direct,validated,write,read
from ablate15 import heat,thermal
from proof15 import inspect
from views15 import render
from index15 import page

HERE=Path(__file__).resolve().parent
BOARDS=("mixer","tone","bipolar","sampler")
SEEDS=(23017,58757)
SETTINGS=dict(boards=BOARDS,seeds=SEEDS,folder=HERE,edition=16)


def forecast(before,after):
    if len(before)!=2 or len(after)!=2:
        return "missing"
    if any(min(x)<=0<=max(x) for x in (before,after)):
        return "unstable"
    left,right=[sorted(map(abs,x)) for x in (after,before)]
    return "lower" if left[-1]<right[0] else "higher" if right[-1]<left[0] else "overlap"


def predictions(first,second):
    def port(r):
        preview=r["routing"].get("preview",{})
        vals=preview.get("ports",{}).get("transient",[])
        heat=preview.get("rise_K",[])
        return [x["nH"] for x in vals],heat
    (m,h),(n,t)=map(port,(first,second))
    return dict(copper_mutual_H=forecast(m,n),heat_sensitivity=forecast(h,t),
                thermal_rise_K=forecast(h,t))


def group(study,s):
    samples=submissions(study,SEEDS) if study.name.startswith("both-") else validated(study/"judgments.json")["records"]
    rows=[r for r in samples if r["seed"]==s]
    heat(study,rows)
    if len(rows)!=len({r["arm"] for r in rows}):
        raise ValueError("duplicate identity")
    return {r["arm"]:r for r in rows}


def contrasts(root,b,s,study="grade"):
    p=group(root/study/("both-"+b),s)
    q=group(root/study/("independent-"+b),s)
    path=root/"runner"/"runs"/f"{b}-{s}"
    first=read(path/"capacity"/"decision.json")
    plan=read(path/"capacity"/"plan.json")
    advice=plan["exit_plan"]["advice"]
    if first["id"]!=advice["relative_to"]:
        raise ValueError("wrong offer")
    auto,=[r for r in plan["alternatives"] if r["id"]==advice["alternative"]]
    revision=path/"capacity2"/"decision.json"
    revised=read(revision) if revision.exists() else {"routing":{}}
    if eligible(p["capacity"]) and (not eligible(q.get("capacity")) or any(
            q["capacity"][k]!=p["capacity"][k] for k in ("case","file_sha","artifact_sha"))):
        raise ValueError("mismatched parent")
    for name,new,old,x,y in (
            ("auto",q.get("alternate"),q.get("capacity"),first,auto),
            ("revision",p["capacity2"],p["capacity"],first,revised),
            ("revision_vs_auto",p["capacity2"],q.get("alternate"),auto,revised)):
        pred=predictions(x,y)
        ok=eligible(new) and eligible(old)
        if ok and new["case"]!=old["case"]:
            raise ValueError("mixed cases")
        for section,k in probes(b,HERE,16)+[("aux","heat_sensitivity")]:
            result=("no pair" if not ok else thermal([new],[old]) if section=="aux"
                    else direct(new,old,section,k))
            chords=[v["routing"].get("receiver_paths",{}).get("transient",{}).get("signed_nH",[]) for v in (x,y)]
            chord=forecast(*chords) if k=="copper_mutual_H/transient" else ""
            yield dict(board=b,seed=s,method=name,axis=k,decision=result,chord=chord,
                prediction=pred.get(k.split("/")[0],""))
    for method,arms in {"Astra":["raw","retry"],"R15":["fit","hybrid"],"as_saved":["human"]}.items():
        x=[p[a] for a in ("capacity","capacity2") if eligible(p[a])]
        y=[p[a] for a in arms if eligible(p[a]) or reference(p[a])]
        yield dict(board=b,seed=s,method="R16_vs_"+method,axis="heat_sensitivity",
                   decision=thermal(x,y),prediction="",chord="")


def main(root,out,mode,installed=False):
    study="installed" if installed else "grade"
    grade=root/study
    boards=tuple(b for b in BOARDS if (grade/("both-"+b)/"exported").exists()) if installed else BOARDS
    settings=dict(SETTINGS,boards=boards)
    if installed:
        out=out/"installed"
        if not boards:
            raise ValueError("incomplete installed-layer control")
    if mode=="primary":
        collect(grade,out/"analysis",False,**settings)
        inspect(grade,out/"analysis","R16","R15")
    elif mode=="gallery":
        render(grade,out/"boards",False,**settings)
        if installed:
            return
        (out.parent/"R16-winners.html").write_text(page(out,BOARDS,SEEDS,16),encoding="utf8")
    elif mode=="control":
        data=[r for b in boards for s in SEEDS for r in contrasts(root,b,s,study)]
        write(out/"control.csv",data)
        for method in sorted({r["method"] for r in data}):
            for key in ("dc_W","loop_H","copper_mutual_H","victim_F","heat_sensitivity"):
                selected=[r for r in data if r["axis"].partition("/")[0]==key and r["method"]==method]
                if selected:
                    print(method,key,dict(Counter(r["decision"] for r in selected)))


if __name__=="__main__":
    p=ArgumentParser()
    p.add_argument("root",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("mode",choices=["primary","gallery","control"])
    p.add_argument("--installed",action="store_true")
    main(**vars(p.parse_args()))
