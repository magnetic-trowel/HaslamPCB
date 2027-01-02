# SPDX-License-Identifier: GPL-3.0-or-later
"""Seal saved-board inspection choices before reading field outcomes.

Use the literal parent as the pooled comparison anchor when available.
The runner's common fit remains the provenance root, outside this menu.
The R20 arm uses three existing control roles and explicitly refuses
credit if their actual staged routes differ between versions.
"""
import argparse
import os
from pathlib import Path
import subprocess
import sys

from copper21 import ARMS, CONTROL, PARENTS, ROLES, TREATMENT

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"r19"))
from select19 import read, stamp, check, save

STUDIES = ("joint", *PARENTS, "prior")


def subset(aliases, study):
    """Physical IDs vote once, including when two branches converge."""
    check(study in STUDIES and set(aliases)<=set(ARMS))
    check(all(aliases.get(n)==n for n in aliases.values()))
    families = PARENTS if study=="joint" else (("hybrid",) if study=="prior" else (study,))
    operations = ROLES[:-1] if study=="prior" else ROLES
    groups = {aliases[k]:[] for k in families if k in aliases}
    assigned = set(groups)
    roles = {}
    for key in families:
        if key not in aliases:
            continue
        parent = aliases[key]
        for op in operations:
            name = aliases.get(key+op)
            if name is None or name in assigned:
                continue
            check(all(roles[t]!=op for t in groups[parent]))
            groups[parent].append(name)
            roles[name]=op
            assigned.add(name)
    if not assigned:
        return None
    return dict(draft=next(iter(groups)),groups=groups,roles=roles)


def run(src,work,wheel,study):
    work.mkdir(exist_ok=True,parents=True)
    b=read(src/"binding.json")
    check(b["wheel"]==TREATMENT and stamp(wheel)==(CONTROL if study=="prior" else TREATMENT))
    for name in ("portfolio","proof","aliases","charge"):
        check(b[name+"_sha256"]==stamp(src/(name+".json")))
    doc=read(src/"portfolio.json")
    groups=subset(read(src/"aliases.json"),study)
    info=dict(binding=stamp(src/"binding.json"),wheel=stamp(wheel),study=study,
              status="insufficient distinct candidates",steps={})
    if study=="prior":
        path=src.parents[1]/"control"/src.name/"hybrid/parity.json"
        legacy=read(path)
        check([r["role"] for r in legacy]==list(ROLES[:-1]) and
              all((r["board"],r["seed"],r["family"])==(b["board"],b["seed"],"hybrid") for r in legacy))
        info["parity"]=stamp(path)
        if any(r["status"] not in {"same","both absent","no parent"} for r in legacy):
            save(work/"seal.json",dict(info,status="held unmatched legacy routes"))
            return
    if not groups:
        save(work/"seal.json",info)
        return
    info["anchor"]=groups["draft"]
    selected=set(groups["groups"])|set(groups["roles"])
    check(selected<=set(doc["boards"]))
    if study=="joint":
        check(selected==set(doc["boards"]))
    for k in ("boards","routes","refill_records","proposals"):
        if k in doc:
            doc[k]={n:v for n,v in doc[k].items() if n in selected}
            if not doc[k]:
                del doc[k]
    hashes={n:stamp(Path(v)) for n,v in doc["boards"].items()}
    info["boards"]=hashes
    for k,v in (("portfolio",doc),("groups",groups),("charge",read(src/"charge.json"))):
        f=work/(k+".json")
        if not f.is_file():
            save(f,v)
        check(read(f)==v)
    def call(name,flags):
        output=work/(name+".json")
        ticket=work/(name+".ticket")
        args=["/usr/bin/time","-o",name+".time","-f","%e %U %S %M",sys.executable,
              "-B","-m","haslam_review.review",*flags]
        if not ticket.exists():
            with output.open("xb") as out,(work/(name+".err")).open("xb") as err:
                code=subprocess.call(args,cwd=work,env=dict(os.environ,PATH="/nonexistent",
                                 PYTHONPATH=str(wheel),PYTHONHASHSEED="7"),stdout=out,stderr=err)
            wall,u,s,rss=(work/(name+".time")).read_text().splitlines()[-1].split()
            save(ticket,dict(code=code,wall=float(wall),cpu=float(u)+float(s),kib=int(rss),
                 sha256=stamp(output),wheel=stamp(wheel),binding=info["binding"],flags=flags))
        t=info["steps"][name]=read(ticket)
        check(t["sha256"]==stamp(output) and t["wheel"]==stamp(wheel)
              and t["binding"]==info["binding"] and t["flags"]==flags)
        if t["code"] in (0,1) and output.stat().st_size:
            return read(output)
    if len(hashes)>1:
        paths=["--portfolio","portfolio.json","--families","groups.json"]
        info["status"]="failed"
        preview=call("preview",paths+["--copper-preview"])
        if preview:
            check(preview["board_sha256"]==hashes)
            info["preview"]=preview.get("compare_next",[])
        report=call("report",paths+["--tradeoffs","--charge","charge.json","--refine"])
        if report and report.get("board_sha256")==hashes:
            hand=call("handoff",["--report","report.json","--handoff","--families","groups.json"])
            if hand:
                check(hand["case_sha256"]==report["case_sha256"])
                main=hand["routed_feedback"]
                check(set(main["retain"])==set(hashes))
                info.update(status=hand["status"],check_first=main.get("check_first"),
                            choices=main.get("choices"),dc=hand.get("dc_recheck",{}).get("dc_choices"),
                            holds=sorted(report["holds"]))
    check(hashes=={n:stamp(Path(v)) for n,v in doc["boards"].items()})
    save(work/"seal.json",info)
    print(work,info["status"],info.get("check_first"),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path,help="copper workspace")
    p.add_argument("instance",help="board-seed")
    p.add_argument("study",choices=STUDIES)
    args=p.parse_args()
    root=args.root.resolve()
    version="0.18.5" if args.study=="prior" else "0.19.0"
    run(root/"portfolios"/args.instance,root/"menu"/args.instance/args.study,
        root/"wheels"/f"haslam_review-{version}-py3-none-any.whl",args.study)
