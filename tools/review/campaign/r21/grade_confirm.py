# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify only the predeclared combined edits on parent-compatible meshes."""
from pathlib import Path
import subprocess
import sys
import time

import grade21
import dispatch12 as d
from dispatch12 import g,l,p
import grade_publish

SEAL="7213653d1038b140505f84ffbbbb0e9eb154423c7897fe9be48193f2d3924084"


def command(script,*args):
    subprocess.run([sys.executable,str(grade21.campaign/"r14"/script),*map(str,args)],check=True)


def run(work,group,out,phase):
    src=grade21.copper.register(work,"socket",SEAL)
    key="group"+group+"-socket"
    donor=work/("independent-"+key)
    root=work/("independent-combined"+group+"-socket")
    roster={"1":(79357,("retry",)),"2":(41843,("capacity2","hybrid"))}
    seed,arms=roster[group]
    roles={arm+tail for arm in arms for tail in ("","combined")}
    selected=[r for r in l.read(src) if r["seed"]==seed and r["arm"] in roles]
    if {r["arm"] for r in selected}!=roles:raise ValueError("missing offer")
    manifest=work/("combined"+group+".json")
    if manifest.exists() and l.read(manifest)!=selected:raise ValueError("changed selection")
    if not manifest.exists():l.write(manifest,selected)
    options=[work,root.name,"--automatic",manifest,"--secondary","--workers",1,
             "--reuse",work/"edit-socket","--reuse",work/"both-socket","--reuse",donor]
    expected=g.readpacket(donor/"support/socket.json")["selected"]["paired"]
    if not (root/"history/support/0000.json").exists():
        command("grade_queue.py",*options,"--until","support")
    actual=g.readpacket(root/"support/socket.json")["selected"]["paired"]
    if len(expected)!=2 or actual!=expected:raise ValueError("changed support")
    print(root.name,"matched",actual,flush=True)
    if phase=="warm":
        # Compute only child probes missing in the parent study. The frozen
        # dispatcher later checks each derivative receipt and replays controls.
        receipt=root/"control-exclusive.json"
        if receipt.exists():raise ValueError("already started")
        parents={rec["job"] for _,rec in g.frozen(donor,donor/"audit.json")}
        bound=g.frozen(root,root/"audit.json")
        if any((rec["job"] in parents)==rec["arm"].endswith("combined") for _,rec in bound):
            raise ValueError("not shared parent")
        cached,tasks=d.tasks(root,work/"plan",())
        if cached:raise ValueError("prior solve")
        jobs={}
        start=time.monotonic()
        stamp=dict(program=l.sha(__file__),dispatcher=l.sha(d.__file__),probe=l.sha(p.__file__),
                    manifest=l.sha(root/"manifest.json"),donor=l.sha(donor/"audit.json"),fieldplan=grade21.HEADER)
        for tier,neg,label,job in tasks:
            if job[-2]["job"] in parents:continue
            if -neg>7168:raise MemoryError("unsupported pitch")
            while d.free()<-neg+2200:time.sleep(15)
            jobs[label]=dict(predicted_MiB=-neg,**d.physical(job))
            g.save(receipt,dict(code=stamp,jobs=jobs,elapsed_s=time.monotonic()-start))
            print(label[:10],jobs[label]["result"],flush=True)
        return
    if phase!="finish" or not (donor/"exported").exists():raise ValueError("parent not final")
    if not (root/"complete").exists():command("grade_queue.py",*options)
    if not (root/"heat.csv").exists():
        command("grade_heat.py",work,root.name,"--workers",1,"--reuse",donor,"--reuse",work/"human")
    command("grade_evidence.py",root/"intervals.csv",root)
    for _,rec in g.frozen(root,root/"audit.json"):
        if rec["arm"].endswith("combined"):continue
        for pitch in expected:
            name=rec["job"]+"/probe-"+str(pitch)+".json"
            if l.sha(root/name)!=l.sha(donor/name):raise ValueError("parent evidence changed")
    (root/"plates").mkdir(exist_ok=True)
    grade_publish.copy(root,out/root.name)
    (root/"exported").touch()


if __name__=="__main__":
    run(Path.cwd(),sys.argv[1],Path(sys.argv[2]),sys.argv[3])
