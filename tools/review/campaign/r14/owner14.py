# SPDX-License-Identifier: GPL-3.0-or-later
"""Re-evaluate only a given author's own passing options with the delivered tool."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path

from blank_review14 import PANEL,pin
from compare14 import PRIMARY,SEEDS,eligible,read,stamp,write
from context14 import review
from native_blank14 import bind
from options14 import bundle
from paired_screen14 import grade_case
from saved_menus14 import check_summary,digest,handoff
from saved_verdict14 import direct,quantities
from screen_audit14 import decisions


def member_map(board_menu, selected):
    index={v:k for k,v in board_menu.items()}
    if len(index)!=len(board_menu):
        raise ValueError("unqualified mixed-project alias")
    return {a:index[r["file_sha"]] for a,r in selected.items()}


def restrict(menu, refs):
    if "blank" not in menu or "baseline" in menu or "independent" in menu:
        raise ValueError("requires the original blank")
    subset=dict(menu)
    for k in ("boards","proposals","routes","refill_records"):
        if k in menu:
            subset[k]={name:menu[k][alias] for name,alias in refs.items() if alias in menu[k]}
            if not subset[k]:
                del subset[k]
    if set(subset["boards"])!=set(refs):
        raise ValueError("missing author layout")
    return subset


def outcome(chosen, revision, response):
    if response in {"missing","mixed","overlap"}:
        return "unconfirmed choice" if chosen else "unresolved"
    if response not in ("lower","higher"):
        raise ValueError("invalid comparison")
    if not chosen:
        return "missed change"
    return "confirmed" if ((chosen==revision)==(response=="lower")) else "opposite"


def owner_pair(proven, grade, menu, source, folder, python, tool, headers, labels):
    rows={r["arm"]:r for r in grade["records"] if eligible(r) and r["arm"] in labels}
    initial,revision=labels
    item=dict(headers,first=initial in rows,revision=revision in rows)
    if len(rows)<2:
        return dict(item,state="single" if rows else "no layout"),[]
    if rows[initial]["artifact_sha"]==rows[revision]["artifact_sha"]:
        return dict(item,state="same file"),[]
    mapping=member_map({k:v["board_sha256"] for k,v in proven.items()},rows)
    author=restrict(menu,mapping)
    requested={k:v["file_sha"] for k,v in rows.items()}
    if len(set(requested.values()))!=2:
        raise ValueError("identical copper with different projects")
    def unchanged():
        for arm,alias in mapping.items():
            if bundle(Path(author["boards"][arm]))!=proven[alias]["files"]:
                raise ValueError("changed PCB inputs")
    unchanged()
    folder.mkdir(exist_ok=True)
    spec=folder/"own.json"
    charge=folder/"charge.json"
    pin(spec,author)
    pin(charge,source)
    token=dict(charge=str(charge),case=digest(dict(portfolio=author,sources=source)),
               menu=stamp(spec),sources=stamp(charge))
    def verify(doc):
        if (doc["case_sha256"]!=token["case"] or doc["board_sha256"]!=requested or
                doc["native"]!="unchecked" or doc["solver_version"]!="0.12.7"):
            raise ValueError("different inputs or client")
    result,t=review(python,tool,spec,folder/"preflight","identity",token)
    verify(result)
    item.update(preflight_s=t["elapsed_s"],preflight_KiB=t["rss_KiB"],preflight_cpu=t["cpu_s"])
    if result["holds"]:
        unchanged()
        return dict(item,state="context hold"),[]
    report,tm=review(python,tool,spec,folder/"run","field",token)
    verify(report)
    unchanged()
    item.update(state=report["status"],solve_s=tm["elapsed_s"],solve_KiB=tm["rss_KiB"],solve_cpu=tm["cpu_s"])
    brief,rt=handoff(python,tool,folder/"run/screen.json",folder)
    leads=check_summary(report,brief)
    summary=decisions(grade,report)
    if not report["holds"] and set(brief["also_retained"])!=set(brief["retained"])-set(brief["inspect"]):
        raise ValueError("incomplete display")
    item.update(handoff_s=rt["seconds"],handoff_KiB=rt["rss_KiB"],handoff_bytes=rt["size"],
                **summary)
    sign={ax for axes in brief.get("polarity_changed",{}).values() for ax in axes}
    table=dict(quantities(source,report))
    table[None,"board_K"]=("axes","thermal_rise_K")
    shown=[]
    for key,(section,axis) in table.items():
        net,display=key
        leader=leads.get(key,("",))[0]
        direction=direct(rows[revision],rows[initial],section,axis)
        if leader and net is None and display in sign:
            raise ValueError("polarity reversal ranked")
        result="held" if report["holds"] else outcome(leader,revision,direction)
        if result=="confirmed":
            picked="revision" if leader==revision else "first"
        else:
            picked=""
        shown.append(dict(headers,subject=net,display=display,axis=axis,polarity=net is None and display in sign,
                          local=leader,reference=direction,verdict=result,confirmed_choice=picked))
    return item,shown


def process(grade,work,out,python,tool,tag,partial,boards):
    out.mkdir(exist_ok=True)
    pin(out/"build.json",dict(program=stamp(tool),protocol=stamp(Path(__file__)),author={k:list(v) for k,v in PRIMARY.items()}))
    trials=[]
    signals=[]
    for b in boards:
        path=grade/("both-"+b)
        for seed in SEEDS:
            name=f"{b}-{seed}"
            place=work/"blank-check124"/name
            one=(place/"solo.json").is_file()
            if partial and not (one or (place/"result.json").is_file()):
                continue
            verdict=grade_case(path,seed)
            wanted={r["file_sha"] for r in verdict["records"] if eligible(r)}
            if one:
                if len(wanted)!=1:
                    raise ValueError("unopposed case with other owners")
                original,proof,source={},{},{}
            else:
                original,migrations=bind(place)
                if original!=read(place/"bound.json") or migrations!=read(place/"migration.json"):
                    raise ValueError("invalid original drawing binding")
                proof=read(place/"proof.json")
                source=read(place/"charge.json")
                if {v["board_sha256"] for v in proof.values()}!=wanted:
                    raise ValueError("different physical panel")
            for method in ("R14","R13","Astra"):
                key=dict(board=b,seed=seed,method=method)
                item,s=owner_pair(proof,verdict,original,source,out/(name+"-"+method),python,tool,key,PRIMARY[method])
                trials.append(item)
                signals.extend(s)
                print(b,seed,method,item["state"],round(item.get("solve_s",0),1),flush=True)
    if not partial and len(trials)!=72:
        raise ValueError("incomplete enrollment")
    folder=out/tag
    folder.mkdir()
    write(folder/"starts.csv",trials)
    if signals:
        write(folder/"directions.csv",signals)
    for method in PRIMARY:
        print(method,dict(Counter(r["state"] for r in trials if r["method"]==method)),
              dict(Counter(r["verdict"] for r in signals if r["method"]==method)))


if __name__=="__main__":
    parser=ArgumentParser(description=__doc__)
    for k in ("grade","work","out","python","tool"):
        parser.add_argument(k,type=Path)
    parser.add_argument("tag")
    parser.add_argument("--partial",action="store_true")
    parser.add_argument("--boards",nargs="+",default=PANEL,choices=PANEL)
    process(**vars(parser.parse_args()))
