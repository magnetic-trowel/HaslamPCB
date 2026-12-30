# SPDX-License-Identifier: GPL-3.0-or-later
"""Try one finer initial pair for each held offer, keeping the original hold visible."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import resource
import subprocess
import os
from time import perf_counter

from mix12 import save,sha,read


def check(exe,old,target,limit_mib):
    register=read(old/"plan.json")
    if (register["command"]!=sha(exe) or
            register["wheel"]!=sha(next(exe.resolve().parents[2].glob("*.whl")))):
        raise ValueError("different reviewer")
    entries=read(old/"results.json")
    plan=[]
    for group,item in zip(register["items"],entries,strict=True):
        if (group["board"],group["seed"])!=(item["board"],item["seed"]):
            raise ValueError("different order")
        if item["status"]!="held":
            continue
        case=item["board"]+"-"+str(item["seed"])
        f=old/case
        if sha(f/"screen.json")!=item["digest"] or read(f/"result.json")!=item:
            raise ValueError("changed observation")
        menu=read(f/"portfolio.json")
        original=read(f/"screen.json")
        sources=read(f/"sources.json")
        if sources!=register["sources"][item["board"]]:
            raise ValueError("new probes")
        body=json.dumps(dict(portfolio=menu,sources=sources),sort_keys=True,separators=(",",":"),allow_nan=False)
        if sha256(body.encode()).hexdigest()!=original["case_sha256"]:
            raise ValueError("different conditions")
        if {k:sha(Path(v)) for k,v in menu["boards"].items()}!=original["board_sha256"]:
            raise ValueError("new layouts")
        menu["pitch_mm"]/=2
        plan.append(dict(case=case,original=item,menu=menu,sources=sources))
    target.mkdir()
    save(target/"plan.json",dict(plan=plan,code=sha(Path(__file__)),limit_mib=limit_mib,
                                 parent=sha(old/"plan.json"),results=sha(old/"results.json")))
    print(sha(target/"plan.json"),flush=True)
    results=[]
    for entry in plan:
        folder=target/entry["case"]
        folder.mkdir()
        save(folder/"portfolio.json",entry["menu"])
        save(folder/"sources.json",entry["sources"])
        ceiling=limit_mib*1024**2
        cmd=["/usr/bin/time","-f","%M %U %S","-o","rss",str(exe),
             "--portfolio","portfolio.json","--tradeoffs","--charge","sources.json"]
        env=dict(os.environ,PATH="/no-programs")
        env.pop("PYTHONPATH",None)
        t=perf_counter()
        with (folder/"screen.json").open("xb") as out,(folder/"stderr").open("xb") as err:
            rc=subprocess.run(cmd,stdin=subprocess.DEVNULL,stdout=out,stderr=err,cwd=folder,env=env,
                              preexec_fn=lambda:resource.setrlimit(resource.RLIMIT_AS,(ceiling,ceiling))).returncode
        r,u,s=map(float,(folder/"rss").read_text().splitlines()[-1].split())
        stats=dict(case=entry["case"],exit=rc,seconds=perf_counter()-t,cpu_s=u+s,peak_MiB=r/1024,
                   digest=sha(folder/"screen.json"),status="failed")
        if rc in (0,1) and (folder/"screen.json").stat().st_size:
            report=read(folder/"screen.json")
            if report["schema"]!="haslam.review.alternatives/1" or report["recommended"] is not None:
                raise ValueError("different command")
            stats.update(status=report["status"],holds=list(report["holds"]),retained=report["retained"])
        save(folder/"result.json",stats)
        results.append(stats)
        print(stats["case"],rc,stats["status"],stats.get("holds"),round(stats["seconds"]),flush=True)
    save(target/"results.json",results)


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    for arg in ("exe","previous","out"):
        p.add_argument(arg,type=Path)
    p.add_argument("limit_mib",type=int)
    a=p.parse_args()
    check(a.exe.resolve(),a.previous.resolve(),a.out.resolve(),a.limit_mib)
