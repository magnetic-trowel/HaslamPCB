# SPDX-License-Identifier: GPL-3.0-or-later
"""Use preexisting edit measurements. Preserve the human gate and timing of the choice."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path

from compare14 import eligible, planned, paired, reference, support, validated, write
from options14 import read, stamp
from pick14 import PROGRAM
from saved_menus14 import check_summary, portfolio_set
from saved_verdict14 import direct, fields


def classify(before,after):
    """Only a matched, strictly higher-to-lower change closes a measured deficit."""
    if after in ("no edit","abstained","no pair"):
        return after
    if before=="missing" or after=="missing":
        return "missing"
    if before=="higher" and after=="lower":
        return "recovered"
    if before=="lower" and after=="higher":
        return "lost"
    if before=="lower" and after=="lower":
        return "already lower"
    if before=="higher" and after=="higher":
        return "still higher"
    return "unresolved"


def choice(path):
    # Complete the blind selection before opening any field measurements.
    doc=path/"replay/screen.json"
    receipt=read(path/"handoff.receipt")
    brief=path/"handoff.json"
    if (receipt["who"]!=dict(program=PROGRAM,menu=stamp(doc),label=None) or
            receipt["output"]!=stamp(brief)):
        raise ValueError("different author reply")
    menu=read(doc)
    if (menu["solver_version"]!="0.12.7" or menu["baseline"]!="parent" or
            menu["status"]!=("held" if menu["holds"] else "screen_only")):
        raise ValueError("unexpected placement review")
    picked=check_summary(menu,read(brief)).get((None,"dc_uW"),("",))[0]
    if picked and (menu["holds"] or picked not in menu["order"]):
        raise ValueError("unsupported recommendation")
    return picked,menu["board_sha256"],stamp(brief)


def bind(case,base,proposals,files):
    b,n=case["board"],case["seed"]
    current=[r for r in base if r["seed"]==n]
    parent,=[r for r in current if r["arm"]==case["arm"]]
    human,=[r for r in current if r["arm"]=="human"]
    if (parent["file_sha"]!=case["sha256"] or not eligible(parent) or
            any(r["board"]!=b or r["case"]!=parent["case"] for r in current)):
        raise ValueError("unexpected parent")
    edited={q["arm"]:q for q in proposals}
    if (len(edited)!=len(proposals) or
            any(v["seed"]!=n or v["case"]!=parent["case"] or v["board"]!=b for v in proposals) or
            edited["parent"]["file_sha"]!=parent["file_sha"] or not eligible(edited["parent"]) or
            edited["human"]["file_sha"]!=human["file_sha"] or
            reference(edited["human"])!=reference(human) or
            eligible(edited["human"])!=eligible(human)):
        raise ValueError("mismatched edit cohort")
    if files.get("parent")!=parent["file_sha"] or any(
            name not in edited or not eligible(edited[name]) or edited[name]["file_sha"]!=sha
            for name,sha in files.items()):
        raise ValueError("different copper supplied to local client")
    return edited


def value(r,group,axis):
    if not r or not support(paired(r)):
        return {}
    wanted="panel" if group=="electric" else "steady" if axis=="thermal_rise_K" else "peec"
    interval=fields(r,group,axis).get(wanted)
    if not interval:
        return {}
    return dict(low=interval[0],mid=interval[1],high=interval[2])


def contrast(pre,now,human,group,axis):
    if not eligible(pre) or (now and not eligible(now)):
        raise ValueError("ineligible edit")
    ref=reference(human)
    before=direct(pre,human,group,axis) if ref else "no pair"
    after=("abstained" if not now else direct(now,human,group,axis) if ref else "no pair")
    moved=("abstained" if not now else direct(now,pre,group,axis))
    change=classify(before,after)
    if change in ("recovered","lost") and moved!=after:
        raise ValueError("inconsistent strict separation across the same cohort")
    return dict(before=before,after=after,vs_parent=moved,outcome=change)


def analyze(grade,work):
    roster=read(work/"controls.json")
    slots=portfolio_set(work)
    menu={c["study"]:choice(work/"release127-fresh"/("edit-"+c["study"]))
          for c in roster if slots["edit",c["study"]]}
    combined={}
    starts,axes=[],[]
    for c in roster:
        case=c["study"]
        key=dict(case=case,board=c["board"],seed=c["seed"],source=c["arm"],
                 parent_sha=c["sha256"])
        study=grade/("edit-"+case)/"judgments.json"
        if case not in menu:
            if study.exists():
                raise ValueError("unexpected scored edit")
            for policy in ("default","readback"):
                starts.append(dict(key,policy=policy,selected="",outcome="no edit"))
            continue
        selected,files,reply=menu[case]
        b=c["board"]
        if b not in combined:
            combined[b]=validated(grade/("both-"+b)/"judgments.json")["records"]
        group=validated(study)["records"]
        rows=bind(c,combined[b],group,files)
        pre,h=rows["parent"],rows["human"]
        scope="strict" if eligible(h) else "as saved only" if reference(h) else "no pair"
        for policy,arm in (("default","r14-first"),("readback",selected)):
            now=rows[arm] if arm else None
            hdr=dict(key,policy=policy,selected=arm,reply=reply if policy=="readback" else "",
                     selected_sha=now["file_sha"] if now else "",original_sha=h["file_sha"],
                     original=scope,field_mm=" ".join(map(str,support(paired(pre)) or ())))
            measures=[]
            for section,axis in sorted(planned(b)):
                # Do not count a lone receiver twice.
                if axis.startswith("victims_F/"):
                    continue
                v=contrast(pre,now,h,section,axis)
                item=dict(hdr,group=section,axis=axis,**v)
                for title,r in (("parent",pre),("choice",now),("reference",h if reference(h) else None)):
                    for name,num in value(r,section,axis).items():
                        item[title+"_"+name]=num
                measures.append(item)
            dc,=[x for x in measures if x["axis"]=="dc_W"]
            increases=[x["axis"] for x in measures if x["vs_parent"]=="higher"]
            missing=[x["axis"] for x in measures if x["vs_parent"]=="missing"]
            starts.append(dict(dc,higher_than_parent=" ".join(increases),no_support=" ".join(missing)))
            axes.extend(measures)
    if len(starts)!=54 or len({(r["case"],r["policy"]) for r in starts})!=54:
        raise ValueError("incomplete enrollment")
    return starts,axes


def main(grade,work,out):
    starts,axes=analyze(grade,work)
    out.mkdir()
    write(out/"cases.csv",starts)
    write(out/"axes.csv",axes)
    for policy in ("default","readback"):
        group=[r for r in starts if r["policy"]==policy]
        print(policy,dict(Counter(x["outcome"] for x in group)))
        print("relative to parent",dict(Counter(x.get("vs_parent","no edit") for x in group)))
        print("strict",dict(Counter(x["outcome"] for x in group if x.get("original")=="strict")))
        for x in group:
            if x["outcome"]=="recovered":
                print(x["case"],x["selected"],*[round(x[k+"_mid"]*1.e6,3)
                    for k in ("parent","reference","choice")],x["higher_than_parent"])


if __name__=="__main__":
    parser=ArgumentParser(description=__doc__)
    for k in ("grade","work","out"):
        parser.add_argument(k,type=Path)
    main(**vars(parser.parse_args()))
