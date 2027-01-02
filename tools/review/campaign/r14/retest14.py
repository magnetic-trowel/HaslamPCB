# SPDX-License-Identifier: GPL-3.0-or-later
"""Interleave isolated R13 and R14 clients on identical saved menu inputs.

Every design and data file predates this timing check. Keep one job active
at a time and cache only a complete, verified output from the same run.
"""
import argparse
from hashlib import sha256
import os
from pathlib import Path
from shutil import copyfile
import subprocess

from options14 import read,save,stamp
from edits14 import write

TOOLS={"0.11.0":"f4b3b0fd4085a6507a05994d198b96881c285c5daf9ec44e202721066f7fd44d",
       "0.12.4":"cf52965e39ee59bfb6709ba8a8813bca0cb2a42b101322fd36d7327f05b277f0"}


def verify(files):
    if any(stamp(p)!=checksum for p,checksum in files.items()):
        raise ValueError("sealed benchmark material changed")


def packet(folder):
    if (folder/"no-pair.json").is_file():
        if (folder/"bound.json").exists():
            raise ValueError("conflicting abstention record")
        return {"no-pair.json":stamp(folder/"no-pair.json")},{}
    previous=read(folder/"screen.json")
    proposal=read(folder/"bound.json")
    proof=read(folder/"proof.json")
    src={name:stamp(folder/name) for name in ("bound.json","proof.json","manifest.json","charge.json")}
    originals={}
    for name,f in proposal["boards"].items():
        pcb=Path(f)
        if not pcb.is_absolute() or stamp(pcb)!=previous["board_sha256"][name]:
            raise ValueError("different design on input")
        for ext,h in proof[name]["files"].items():
            originals[pcb.with_suffix(ext)]=h
    verify(originals)
    originals[folder/"screen.json"]=stamp(folder/"screen.json")
    return src,originals


def one(case,source,folder,python,tool,version,ordinal):
    folder.mkdir(parents=True,exist_ok=True)
    info,originals=packet(source)
    for name,h in info.items():
        f=folder/name
        if not f.exists():
            copyfile(source/name,f)
        if stamp(f)!=h:
            raise ValueError("altered client manifest")
    files={**originals,**{folder/n:h for n,h in info.items()},tool:TOOLS[version]}
    verify(files)
    receipt=folder/"interleaved.json"
    context=dict(case=case,version=version,order=ordinal,archive=TOOLS[version],inputs=info)
    if not originals:
        return dict(case=case,version=version,order=ordinal,status="unopposed")
    if receipt.exists():
        row=read(receipt)
        if context!=row["context"] or stamp(folder/"timing")!=row["elapsed"]:
            raise ValueError("no matching time receipt")
        if row["summary"]["status"]!="failed" and stamp(folder/"screen.json")!=row["summary"]["measurement"]:
            raise ValueError("stale isolated result")
        return row["summary"]
    tmp=folder/"pending.json"
    with tmp.open("xb") as out,(folder/"screen.log").open("xb") as err:
        cmd=["/usr/bin/time","-o","timing","-f","%e %U %S %M",python,"-I",tool,
             "--portfolio","bound.json","--tradeoffs","--charge","charge.json","--refine"]
        proc=subprocess.run(cmd,cwd=folder,env={**os.environ,"PATH":"/nonexistent"},stdout=out,stderr=err)
    verify(files)
    elapsed,user,kernel,rss=map(float,(folder/"timing").read_text().splitlines()[-1].split())
    summary=dict(case=case,version=version,order=ordinal,status="failed",code=proc.returncode,
                 wall_s=elapsed,cpu_s=user+kernel,rss_KiB=int(rss))
    if proc.returncode in (0,1) and tmp.stat().st_size:
        result=read(tmp)
        old=read(source/"screen.json")
        if (result["solver_version"]!=version or result["case_sha256"]!=old["case_sha256"]
                or result["board_sha256"]!=old["board_sha256"]
                or (proc.returncode,result["status"]) not in ((0,"screen_only"),(1,"held"))):
            raise ValueError("different matched inputs or output")
        tmp.rename(folder/"screen.json")
        summary.update(status=result["status"],holds=" ".join(sorted(result["holds"])),
                       measurement=stamp(folder/"screen.json"),size=len(result["order"]),
                       retained=len(result["retained"]))
    save(receipt,dict(context=context,elapsed=stamp(folder/"timing"),summary=summary))
    return summary


def main(work,inputs,python,before,after,label):
    tools=dict(zip(TOOLS,[before,after],strict=True))
    folders={v:work/(label+"-"+v) for v in tools}
    cases=[r["study"] for r in read(work/"controls.json")]
    if len(cases)!=len(set(cases)):
        raise ValueError("duplicate roster")
    cases.sort(key=lambda key:sha256(("portable."+key).encode()).digest())
    results=[]
    index=0
    for case in cases:
        order=list(tools)
        if index%2:
            order.reverse()
        for position,v in enumerate(order,1):
            result=one(case,inputs/case,folders[v]/case,python,tools[v],v,position)
            results.append(result)
            print(case,v,result["status"],result.get("cpu_s"),flush=True)
        if results[-1]["status"]!="unopposed":
            index+=1
    write(work/(label+".csv"),results)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    for name in ("work","inputs","python","before","after"):
        parser.add_argument(name,type=lambda p:Path(p).absolute())
    parser.add_argument("label")
    main(**vars(parser.parse_args()))
