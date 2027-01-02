# SPDX-License-Identifier: GPL-3.0-or-later
"""Grade first inspections and measured placement predictions on identical physical files."""
from argparse import ArgumentParser
from pathlib import Path
from collections import Counter

from select19 import stamp,read,check
from copper_results19 import (BOARDS,SEEDS,ledger,cohort,probes,HERE,verdict,eligible,
                              verify_plan,write)
from copper_results19 import pick as leader


def seal(path,records,prior):
    path=path/"control" if prior else path
    token=read(path/"seal.json")
    check(token["binding"]==stamp(path/"binding.json"))
    if prior:
        check(read(path/"binding.json")["source"]==stamp(path.parent/"binding.json"))
        for key in ("handoff","report"):
            if key in token:
                check(token[key]["sha256"]==stamp(path/(key+".json")))
    else:
        for key,val in token["evidence"].items():
            check(stamp(path/key)==val)
    first=token.get("first")
    if first:
        report=read(path/"report.json")
        for k,h in report["board_sha256"].items():
            check(eligible(records[k]) and records[k]["file_sha"]==h)
        check(first in report["order"])
    return token


def key_local(axis,source):
    main,_,sub=axis.partition("/")
    column={"dc_W":"dc_uW","max_drop_V":"drop_uV","concentration_A_mm2":"j_eff_A_mm2",
            "thermal_rise_K":"board_K","sense_V":"sense_uV","loop_H":"drive_copper_nH",
            "copper_mutual_H":"copper_partial_pH","shared_ohm":"shared_uohm"}.get(main)
    if column:
        return column+("/"+sub if sub else "")
    if main=="world_F":
        return repr((source,"world_pF"))
    if main=="victim_F":
        return repr((source,"victim_pF/"+sub[len(source)+1:]))


def collect(root,board):
    assignments,subs,slots=ledger(root,board)
    matches=cohort(root,board,assignments,subs,slots)
    source=read(HERE/"sources19.json")[board]["sources"][0]["net"]
    for seed in SEEDS:
        work=root/"copper/portfolios"/f"{board}-{seed}"
        records={label:x for (s,label),x in matches.items() if s==seed}
        info=seal(work,records,False)
        prior=seal(work,records,True)
        state=info["state"] if eligible(records.get("fit")) else "no shared draft"
        chosen=info.get("first") if state=="screen_only" else None
        old=prior.get("first") if prior["state"]=="screen_only" else None
        base=dict(board=board,seed=seed,state=state,prior=prior["state"],first=chosen,r18=old)
        data=read(work/"handoff.json")["routed_feedback"] if info.get("first") else {}
        active=[records[k] for k in info["hashes"]]
        short={chosen,*info.get("specialists",{})} if chosen else set()
        for section,key in probes(board,HERE,19):
            status,leaders=leader(active,section,key)
            labels={v["arm"] for v in leaders}
            for name,rival in [("R18",old),("Astra","retry"),("human","human"),("draft","fit"),
                               ("diagnostic-Astra","retry"),("diagnostic-human","human"),
                               ("diagnostic-draft","fit")]:
                inspection=info.get("first") if name.startswith("diagnostic-") else chosen
                x=records.get(inspection)
                y=records.get(rival)
                sign=verdict(y,x,section,key,same=bool(x and y and x["physical"]==y["physical"]))
                yield "choices",dict(**base,axis=key,against=name,inspection=inspection,decision=sign,leader=status,
                                    winners=" ".join(sorted(labels)),shortlisted=bool(labels&short),
                                    preserved=bool(labels&set(data.get("retain",[]))))
            k=key_local(key,source)
            if k and data.get("check_first"):
                for method in ("vs_draft","vs_parent"):
                    for name,d in data[method].items():
                        parent=data["draft"] if method=="vs_draft" else next(
                            p for p,l in data["parents"].items() if name in l)
                        predicted=next((v for v in ("lower","higher") if k in d[v]),"unresolved")
                        actual=verdict(records[parent],records[name],section,key)
                        yield "directions",dict(**base,source=parent,target=name,role=method,withheld=k in data.get("withheld",[]),
                                               axis=key,predicted=predicted,actual=actual)


if __name__=="__main__":
    p=ArgumentParser()
    p.add_argument("root",type=Path)
    p.add_argument("out",type=Path)
    a=p.parse_args()
    verify_plan(a.root)
    data={"choices":[],"directions":[]}
    for b in BOARDS:
        for label,row in collect(a.root,b):
            data[label].append(row)
    for k,rows in data.items():
        if rows:
            write(a.out/(k+".csv"),rows)
    for rival in ("R18","Astra","human","draft"):
        for key in ("dc_W","loop_H","victim_F","copper_mutual_H","thermal_rise_K"):
            print(rival,key,Counter(r["decision"] for r in data["choices"]
                   if r["against"]==rival and r["axis"].partition("/")[0]==key))
