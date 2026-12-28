# SPDX-License-Identifier: GPL-3.0-or-later
"""Join the frozen placement and editing decisions to cold field checks.

From the finish_fields8 directory, with the frozen reference, editor and
campaign scripts on PYTHONPATH, run

    python finish_score8.py FINISH_DIR PLACEMENT_DIR ORDINARY21 OUTPUT

Input, first branch and second branch are *siblings*. Neither solver
results nor contact changes may be used to retune a saved decision.
"""
import argparse
from collections import Counter,defaultdict
from pathlib import Path
from statistics import mean

from fixtures8 import read,save,sha
from finish8 import check_stats,policies
from finish_fields8 import ARMS,BOARD,jobs,same_checkpoint
from outcomes8 import PHYSICAL,csv_file,gain,observed,score
from selection_audit8 import scopes,frontier


def verified(folder,key,path,original,*,parent=None,plan=None):
    r=read(folder/"stats.json")
    same_checkpoint(original,r)
    check_stats(r,key,path,folder,parent=parent,planned=plan)
    if (r.get("error") or (r["clean"] and r["status"]!="done")
            or r["audit_sha256"]!=sha(folder/"audit.json")):
        raise ValueError(f"incomplete evidence for {key} in {folder}")
    if r["clean"] and (r["errors"] or r["opens"] or r["contract_issues"]):
        raise ValueError("inconsistent native eligibility")
    return dict(raw=r,sample=observed(r,read(folder/"audit.json")))


def trial(base,key,arm,cohort,index,parent):
    label=key+"/"+arm
    checked=index["rows"][label]
    source=base/cohort/key/arm
    outcome=read(source/"result.json")
    if not outcome.get("native_clean"):
        if checked!={"unavailable":outcome["status"]}:
            raise ValueError("changed native gating")
        return None
    dst=Path(cohort)/key/arm
    dc=source/"verified"/"stats.json"
    if (checked["dc"]!=sha(dc) or checked["sha256"]!=sha(dst/"stats.json")
            or checked["selection"]!=sha(source/"result.json")):
        raise ValueError("changed cold trial or public selection")
    return verified(dst,key,source/"trial"/BOARD,read(dc),parent=parent)


def effects(key,arm,name,a,b):
    out=dict(case=key,placement=arm,comparison=name)
    d=score(a,b)
    if not d:
        return dict(out,unavailable="ineligible or incomplete DC")
    return dict(out,unavailable="",**{axis:d.get(axis,"unavailable") for axis in PHYSICAL},
                saved_pct=gain(a,b),worse_rails=[n for n,r in d["per_net"].items() if "higher" in r.values()],
                board_sha256=a["raw"]["refilled_sha256"],reference_sha256=b["raw"]["refilled_sha256"])


def coverage(candidates,visible,unresolved):
    """Count each independent front, never assuming absent axes are zero."""
    eligible={k:v for k,v in candidates.items() if v and v["sample"]}
    if len(eligible)<2 or "input" not in eligible:
        return {"unavailable":"no independent parent and edit pair"}
    axes,missing=scopes(eligible)
    values={k:v["sample"] for k,v in eligible.items()}
    def tally(names):
        return dict(members=names,hidden=sorted(set(names)-set(visible)),
                    outside_archive=sorted(set(names)-set(visible)-{"input"}-set(unresolved)))
    return dict(eligible=sorted(eligible),missing=missing,axes=axes,
                fronts={label:{level:tally(frontier(values,group,point))
                        for level,point in (("fine",True),("sampled",False))}
                        for label,group in axes.items()})


def summarize(pairs):
    ok=[row for row in pairs if not row["unavailable"]]
    result=dict(total=len(pairs),complete=len(ok),
                both=sum(row["probe_W"]==row["drop_V"]=="lower" for row in ok),
                worse_rails=sum(bool(row["worse_rails"]) for row in ok))
    if ok:
        result.update(mean_saved_pct=mean(r["saved_pct"] for r in ok),
                      directions={m:dict(Counter(x[m] for x in ok)) for m in PHYSICAL})
    return result


def compare(base,placement,index,out):
    original=read(base/"comparison.json")
    controls=read(base/"frozen.json")
    policy=read(base/"contrast.json")
    source=sha(base/"comparison.json")
    if not (source==policy["first"] and sha(index)==controls["index"]==original["index"]):
        raise ValueError("different cohorts")
    logs={k:read(Path(k+".json")) for k in ("runs","posthoc")}
    cohort=read(index)
    expected={key+"/"+arm for key in cohort for arm in ARMS}
    if set(cohort)!=set(policy["rows"]) or any(
            source!=v["primary"] or set(v["rows"])!=expected for v in logs.values()):
        raise ValueError("incomplete field or placement verification")
    measurements=[]
    fronts={}
    pairs=defaultdict(list)
    for key,arm,parent,control in jobs(base):
        plan=cohort[key]
        board=plan["board"]
        human_path=placement/"checks"/("human_"+board)
        src=base/"control"/key/"human"/"stats.json"
        if sha(src)!=controls["jobs"][key]["controls"]["human"]["sha256"]:
            raise ValueError("changed human reference")
        human=verified(human_path,key,placement/plan["human"],read(src))
        start=verified((placement/plan[arm]["stats"]).parent,key,placement/plan[arm]["source"],
                       control,plan=plan[arm])
        first=trial(base,key,arm,"runs",logs["runs"],parent)
        second=trial(base,key,arm,"posthoc",logs["posthoc"],parent)
        initial=original["rows"][key][arm]
        after=policy["rows"][key][arm]
        if (initial["accepted"]!=policies(read(base/"runs"/key/arm/"result.json")) or
                initial.get("native_clean",False)!=bool(first) or after.get("native_clean",False)!=bool(second)):
            raise ValueError("changed eligibility")
        siblings={"input":start,"trial-01":first,"trial-02":second}
        for label,rec in {**siblings,"human":human}.items():
            if not rec:
                continue
            sample=rec["sample"]
            measurements.append(dict(case=key,placement=arm,layout=label,clean=rec["raw"]["clean"],
                                board_sha256=rec["raw"]["refilled_sha256"],
                                **{m:sample[m][-1] for m in PHYSICAL if m in sample},
                                **{m+"_coarse":sample[m][0] for m in PHYSICAL if m in sample and len(sample[m])>1}))
        public=first if initial["accepted"]["public"] else start
        def note(name,x,y):
            pairs[arm+"-"+name].append(effects(key,arm,name,x,y))
        note("before-human",start,human)
        note("public-human",public,human)
        note("public-input",public,start)
        if after["status"]!="checked":
            fronts[key+"/"+arm]={"unavailable":after["status"]}
            continue
        report=read(base/"posthoc"/key/arm/"decision.json")
        if (report["recommended"]!=after["choice"] or report["frontier"]!=after["frontier"]
                or report["unresolved"]!=after["unresolved"]):
            raise ValueError("changed post-hoc decision")
        for name,r in report["records"].items():
            expected_key="input_sha256" if name=="input" else "refilled_sha256"
            if r["board_sha256"]!=siblings[name]["raw"][expected_key]:
                raise ValueError("mismatched editor layout")
        fronts[key+"/"+arm]=coverage(siblings,report["frontier"],report["unresolved"])
        chosen=siblings.get(after["choice"])
        alternative=siblings.get((after.get("alternative") or {}).get("choice"))
        note("chosen-human",chosen,human)
        note("chosen-input",chosen,start)
        if alternative:
            note("alternate-human",alternative,human)
            note("alternate-input",alternative,start)
            note("alternate-chosen",alternative,chosen)
    if len(fronts)!=len(expected):
        raise ValueError("missing placement groups")
    summary={k:summarize(v) for k,v in pairs.items()}
    out.mkdir(parents=True)
    csv_file(out/"effects.csv",[r for rows in pairs.values() for r in rows])
    csv_file(out/"samples.csv",measurements)
    save(out/"coverage.json",fronts)
    save(out/"summary.json",summary)
    for k,v in sorted(summary.items()):
        print(k,v["complete"],"of",v["total"],"both",v["both"],v.get("directions",{}).get("worst_pickup.peak"))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for key in ("base","placement","index","out"):
        p.add_argument(key,type=Path)
    compare(**vars(p.parse_args()))
