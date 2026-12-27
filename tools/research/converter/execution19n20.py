# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Inventory routing execution separately from delivered board acceptance."""
from pathlib import Path
import csv
import re
import sys
from compare19n16 import read,AXES
from haslam.stage.population import routing_evidence


def record(group,work,run,tag,audit):
    directory=work/run/tag
    member=read(directory/"member.json")
    report=directory/"report.json"
    info=read(report) if report.exists() else {}
    route=routing_evidence(info)
    key=run+"-"+tag
    check=audit/(key+".check.json")
    verdict=read(check) if check.exists() else {}
    stage=info.get("stage") or {}
    first=(info.get("iterations") or [{}])[0]
    local=member.get("local") or {}
    proposal=local.get("proposal") or {}
    opts=info.get("opts") or {}
    row=dict(group=group,layout=key,request_s=member["seconds"],seed=member["seed"],
        plane=member["plane"],parent=member.get("parent"),
        operator=proposal.get("mode","legacy" if local else "global"),field=proposal.get("field",False),
        place_share=opts.get("place_share"),route_share=opts.get("route_share"),
        router=route["status"] if not local else "local",router_s=route["router_s"],
        default_flow=route["delivered"],place_s=route["place_s"],initial_opens=first.get("unconnected"),
        report_status=info.get("status"),report_write_failure=False,
        **{k:verdict.get(k) for k in ("mechanical","errors","opens","retained","eligible")})
    log=directory/"log"
    if log.exists():
        lines=log.read_text(errors="replace")
        row["report_write_failure"]="ndarray is not JSON serializable" in lines
        # Older reports replaced the original iterations if fallback won.
        evidence=re.search(r"bridge: freerouting: rc=(\S+) ([\d.]+)s .*?passes=(\d+)",lines)
        if evidence:
            row.update(first_rc=evidence[1],first_seconds=evidence[2],first_passes=evidence[3])
    if verdict.get("eligible"):
        probe=audit/(key+".probe.json")
        if probe.is_file():
            v=read(probe)["values"]
            row.update({k:v[k][-1] for k in AXES})
    return row


def inventory(root,out):
    rows=[]
    repeated=set(read(root/"study/checked/repeated.json"))
    for name in ("study","deep","long","restart","default","backport","global","split","capacity"):
        work=root/name
        if not work.is_dir():
            continue
        if name=="study":
            for p in sorted((work/"receipts").glob("*.run.json")):
                k=p.name.removesuffix(".run.json")
                for slot in read(p)["slots"]:
                    r=record(name,root/"guarded" if k in repeated else root,k,slot["tag"],work/"checked")
                    r["scored_cpu"]=slot["cpu"]
                    rows.append(r)
            continue
        for p in sorted(work.glob("*/slots.json")):
            k=p.parent.name
            slots=read(p)
            if len(slots)<dict(deep=3,restart=4,default=4,backport=4).get(name,1):
                continue
            if name in ("deep","restart","default","backport"):
                slots=slots[-1:]
            for s in slots:
                r=record(name,work,k,s["tag"],work/"checked")
                r["scored_cpu"]=s["cpu"]
                rows.append(r)
    with out.open("w",newline="",encoding="utf8") as f:
        w=csv.DictWriter(f,fieldnames=list(dict.fromkeys(k for r in rows for k in r)))
        w.writeheader()
        w.writerows(rows)


if __name__=="__main__":
    inventory(*map(Path,sys.argv[1:]))
