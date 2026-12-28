# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Requalify a second frozen placer without modifying the reference campaign.

Stage and plan in a separate directory using placement8.py. In that directory:

  python placement8_refresh.py pair ../reference
  python placement8_refresh.py route ../reference --router-path ROUTER
  python placement8_refresh.py dc ../reference --verify-path BACKEND --follow
  python placement8_refresh.py sync ../reference
  python placement8.py full --verify-path BACKEND
  PYTHONPATH=BACKEND python placement8.py report --output ../analysis/candidate
  PYTHONPATH=BACKEND python placement8_refresh.py compare ../reference --reports ../analysis

The route and dc tasks cover changed inputs only. Run sync after the reference
finishes. An incomplete refresh cannot pass the ordinary report checks. Existing
DC evidence can be extended to the new field cohort using the same checker.
"""
import argparse
from collections import Counter
from pathlib import Path
import shutil
import sys

import placement8 as replay


def identity(root):
    return {str(p.relative_to(root)):replay.sha(p)
            for p in (root/"cad.py",root/"checker/cold8.py",root/"checker/verify.py",
                      *sorted((root/"data").glob("*/*")))
            if p.is_file() and p.suffix in (".py",".json",*replay.EXTENSIONS)}


def pair(ref,old,new):
    if replay.sha("staged.json")!=replay.sha(ref/"staged.json") or identity(ref)!=identity(Path(".")):
        raise ValueError("different archive, boards, probes, fixed roles, rules or independent checker")
    if set(old["rows"])!=set(new["rows"]):
        raise ValueError("different trial set")
    for job,row in old["rows"].items():
        if any(row[field]!=new["rows"][job][field] for field in ("request","local","raw","stock","split")):
            raise ValueError("changed controls in "+job)
    for group,source in new["inputs"].items():
        parent = ref/replay.inputs(group)
        if not (replay.files(replay.inputs(group))==source["files"]==replay.files(parent)):
            raise ValueError("unequal routing parents")
    same = []
    changed = []
    for key,row in new["pool"].items():
        original = old["pool"].get(key)
        # Compare the complete command as well as the routing key (which
        # also binds the source files, seed, routing budget and rounds).
        if (original and all(row.get(k)==original.get(k) for k in
                             ("origin","group","name","route_key","place","files"))):
            same.append(key)
        elif row["origin"]=="new":
            changed.append(key)
        else:
            raise ValueError("control mismatch "+key)
    manifest = dict(reference=replay.sha(ref/"plan.json"),candidate=replay.sha("plan.json"),
                    reused=same,changed=changed)
    path = Path("pairing.json")
    if path.is_file():
        if replay.read(path)!=manifest:
            raise ValueError("pairing changed after freeze")
    else:
        replay.save(path,manifest)
    return manifest


def sync(ref,new,same):
    counts = Counter()
    for key in same:
        status = replay.read(ref/replay.checked(key)/"stats.json")
        entry = new["pool"][key]
        if entry["origin"]=="new":
            src = ref/replay.board(key)
            dst = replay.board(key)
            previous = replay.read(src.with_name("complete.json"))
            if (previous["route_key"]!=entry["route_key"] or previous["place"]!=entry["place"]
                    or previous["files"]!=replay.files(src)):
                raise ValueError("reference candidate changed "+key)
            record = dict(entry,files=previous["files"],origin="reused",
                          route_seconds=previous["route_seconds"],route_status=previous["route_status"],
                          replay_seconds=0.)
            mark = dst.with_name("complete.json")
            if mark.is_file():
                if replay.read(mark)!=record or replay.files(dst)!=previous["files"]:
                    raise ValueError("reused route checkpoint changed "+key)
            else:
                replay.copy_files(src,dst)
                shutil.copyfile(src.with_name("route.json"),dst.with_name("route.json"))
                replay.save(mark,record)
            entry = record
        if (status.get("status") not in ("dc","done") or status.get("input_files")!=entry["files"]
                or status.get("parent_files") is not None or not replay.trusted(entry["name"],status)):
            raise ValueError("missing or mismatched evidence "+key)
        out = replay.checked(key)
        if not out.exists():
            out.parent.mkdir(exist_ok=True)
            tmp = out.with_name(key+".incoming")
            shutil.copytree(ref/out,tmp)
            if replay.read(tmp/"stats.json")!=status:
                raise ValueError("reference evidence changed while copying "+key)
            tmp.rename(out)
        local = replay.read(out/"stats.json")
        if any(local[k]!=status[k] for k in ("input_files","refilled_sha256","drc_sha256","sources",
                                            "contract_sha256","clean","dc")):
            raise ValueError("local evidence no longer matches "+key)
        counts[entry["origin"]]+=1
    print("identical checks",counts,flush=True)


def compare(ref,old,new,reports):
    sys.path.insert(0,str(Path("checker").resolve()))
    from cold8 import pair as evidence
    for root,folder in ((ref,"reference"),(Path("."),"candidate")):
        if replay.read(reports/folder/"summary.json")["plan_sha256"]!=replay.sha(root/"plan.json"):
            raise ValueError("run the full integrity report first")
    out = {}
    for name in ("auto","joint","refined"):
        samples = {}
        for job,row in new["rows"].items():
            if name=="auto" and row["arm"]!="ordinary":
                continue
            a,b = row[name],old["rows"][job][name]
            point = replay.read(replay.checked(a)/"stats.json")
            base = replay.read(ref/replay.checked(b)/"stats.json")
            result = evidence(point,base)
            native = {(True,True):"clean_pair",(True,False):"rescued",
                      (False,True):"regressed",(False,False):"both_flagged"}[point["clean"],base["clean"]]
            ratio = None
            if result.get("probe_W","unavailable")!="unavailable":
                x,y = [r["dc"]["0.25"]["sum_probe_loss_W"] for r in (point,base)]
                if y:
                    ratio = x/y
            samples[job] = dict(candidate=a,reference=b,native=native,comparison=result,
                                changed=point["input_files"]!=base["input_files"],fine_ratio=ratio)
        cohorts = {"all":list(samples),
                   "development":[j for j in samples if new["rows"][j]["split"]=="development"],
                   "holdout":[j for j in samples if new["rows"][j]["split"]!="development"]}
        out[name] = {k:replay.summarize([samples[j] for j in jobs]) for k,jobs in cohorts.items()}
        replay.save(reports/("refresh_"+name+".json"),samples)
    replay.save(reports/"refresh_summary.json",out)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("pair","route","dc","sync","compare"))
    parser.add_argument("reference",type=Path)
    parser.add_argument("--router-path")
    parser.add_argument("--verify-path")
    parser.add_argument("--reports",type=Path)
    parser.add_argument("--workers",type=int,default=2,choices=(1,2))
    parser.add_argument("--shard",default="0/1")
    parser.add_argument("--follow",action="store_true")
    args = parser.parse_args()
    ref = args.reference.resolve()
    if ref==Path.cwd():
        parser.error("use a separate directory for the new plan")
    old,new = replay.read(ref/"plan.json"),replay.read("plan.json")
    records = pair(ref,old,new)
    print(len(records["changed"]),"changed inputs,",len(records["reused"]),"reusable",flush=True)
    revised = dict(new,pool={k:new["pool"][k] for k in records["changed"]})
    if args.action=="route":
        if not args.router_path:
            parser.error("supply --router-path")
        replay.route(revised,args.router_path,None,args.workers)
    elif args.action=="dc":
        if not args.verify_path:
            parser.error("supply --verify-path")
        replay.check_all(revised,args.verify_path,follow=args.follow,shard=args.shard)
    elif args.action=="sync":
        sync(ref,new,records["reused"])
    elif args.action=="compare":
        if not args.reports:
            parser.error("supply the directory containing reference and candidate reports")
        compare(ref,old,new,args.reports)


if __name__=="__main__":
    main()
