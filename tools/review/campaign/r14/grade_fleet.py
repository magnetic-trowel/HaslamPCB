# SPDX-License-Identifier: GPL-3.0-or-later
"""Linux secondary field queue. Primary jobs and the native lane remain separate."""
import argparse
import fcntl
import json
from pathlib import Path
import subprocess
import sys
import time


def load():
    free=int(Path("/proc/meminfo").read_text().split("MemAvailable:")[1].split()[0])//1024
    occupied={}
    for proc in Path("/proc").glob("[0-9]*"):
        try:
            args=(proc/"cmdline").read_bytes().decode().split("\0")
            i=next(i for i,v in enumerate(args) if v.endswith("/grade_queue.py"))
            if "--until" in args and args[args.index("--until")+1]=="native":
                continue
            slots=int(args[args.index("--workers")+1]) if "--workers" in args else 3
            occupied[args[i+2]]=slots
        except (OSError,StopIteration,IndexError,UnicodeError):
            continue
    return free,occupied


def launches(work):
    lead=work.parent/"lead"
    initial={"edit-"+r["study"] for r in json.loads((lead/"controls.json").read_text()) if r["editor"]}
    pending=[]
    for directory,prefix in (("queued","edit-"),("ablation","independent-")):
        for source in sorted((lead/directory).glob("*.json")):
            name=prefix+source.stem
            root=work/name
            if ((root/"complete").exists() or (work/(name+".failed")).exists()
                    or not (root/"history/native/0000.json").exists()):
                continue
            priority=(0 if name in initial else 3 if source.stem.startswith("feedback-")
                      else 1 if prefix=="independent-" else 2)
            board=source.stem.removeprefix("feedback-").split("-")[0]
            pending.append((priority,source.stat().st_mtime,name,source,board))
    return sorted(pending)


def run(work,slots):
    (work/"fleet").touch()
    managed=work/"fleet-manager"
    with managed.open("a") as marker:
        fcntl.flock(marker,fcntl.LOCK_EX|fcntl.LOCK_NB)
        active={}
        while True:
            for name,job in list(active.items()):
                status=job.poll()
                if status is not None:
                    print(time.strftime("%T"),name,"done",status,flush=True)
                    if status:
                        (work/(name+".failed")).touch()
                    del active[name]
            free,occupied=load()
            pending=launches(work)
            limit=work/"fleet-slots"
            cap=min(slots,int(limit.read_text())) if limit.is_file() else slots
            spare=cap-sum(occupied.values())
            if (not pending and not active and (work/"no-more-edits").exists()):
                return
            for priority,_,name,source,board in pending:
                if name in occupied or name in active:
                    continue
                big=board in ("chime","rails","register")
                if spare<1 or free<6100 or (work/"hold-secondary").exists():
                    break
                if big and (free<8500 or sum(any(b in n for b in ("chime","rails","register"))
                                             for n in occupied if n.startswith(("edit-", "independent-")))>=3):
                    continue
                count=min(spare,1 if board=="chime" and free<10000 else 2)
                args=[sys.executable,"-u",str(Path(__file__).with_name("grade_queue.py")),str(work),name,
                      "--secondary","--workers",str(count),"--memory","7168",
                      "--intervention" if name.startswith("edit-") else "--automatic",str(source)]
                for pattern in ("pre-*/packet-done","first-*/complete","second-*/complete",
                                "both-*/complete","edit-*/complete","independent-*/complete"):
                    for p in sorted(work.glob(pattern)):
                        args+=["--reuse",str(p.parent)]
                print(time.strftime("%T"),name,"running",count,"free",free,"other",occupied,flush=True)
                with (work/(name+".log")).open("a") as out:
                    active[name]=subprocess.Popen(args,stdout=out,stderr=subprocess.STDOUT)
                break
            time.sleep(25)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("work",type=Path)
    p.add_argument("--slots",type=int,default=11)
    a=p.parse_args()
    run(a.work.resolve(),a.slots)
