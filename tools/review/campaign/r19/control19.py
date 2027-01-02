# SPDX-License-Identifier: GPL-3.0-or-later
"""Replay R18's original joint queue, excluding the additional R19 families."""
from pathlib import Path
import sys

from select19 import stamp, save, check, read


def control(src,wheel):
    from subprocess import run as call
    work=src/"control"
    work.mkdir(exist_ok=True)
    aliases=read(src/"aliases.json")
    doc=read(src/"portfolio.json")
    active={aliases[p+role] for p in ("hybrid","capacity2") for role in ("","balanced","combined")
            if p+role in aliases}
    if "fit" in aliases:
        active.add(aliases["fit"])
    for k in ("boards","refill_records"):
        if k in doc:
            doc[k]={n:v for n,v in doc[k].items() if n in active}
            if not doc[k]:
                del doc[k]
    save(work/"portfolio.json",doc)
    save(work/"charge.json",read(src/"charge.json"))
    save(work/"binding.json",dict(source=stamp(src/"binding.json"),wheel=stamp(wheel),
                                  portfolio=stamp(work/"portfolio.json"),charge=stamp(work/"charge.json")))
    result=dict(binding=stamp(work/"binding.json"),state="insufficient distinct eligible layouts")
    if len(active)>1:
        def launch(name,args):
            import os
            path=work/(name+".json")
            with path.open("xb") as out,(work/(name+".err")).open("xb") as err:
                status=call(["/usr/bin/time","-o",name+".time","-f","%e %U %S %M",
                             sys.executable,"-B","-m","haslam_review.review",*args],cwd=work,
                            env=dict(os.environ,PATH="/nonexistent",PYTHONPATH=str(wheel),
                                     PYTHONHASHSEED="7"),stdout=out,stderr=err).returncode
            result[name]=dict(status=status,sha256=stamp(path),time=(work/(name+".time")).read_text().splitlines()[-1])
            if status in (0,1) and path.stat().st_size:
                return read(path)
        result["state"]="screen failed"
        data=launch("report",["--portfolio","portfolio.json","--tradeoffs","--refine","--charge","charge.json"])
        if data and "board_sha256" in data:
            check(data["board_sha256"]=={k:stamp(Path(v)) for k,v in doc["boards"].items()})
            result["state"]="handoff failed"
            view=launch("handoff",["--report","report.json","--handoff"])
            if view and "status" in view:
                check(view["case_sha256"]==data["case_sha256"])
                result.update(state=view["status"],first=view.get("inspection_queue",{}).get("first"))
    save(work/"seal.json",result)
    print(src.name,result["state"],result.get("first"),flush=True)


if __name__=="__main__":
    control(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve())
