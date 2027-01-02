# SPDX-License-Identifier: GPL-3.0-or-later
"""Explicitly separate host recovery studies, bound to exact manifests."""
from pathlib import Path
import subprocess
import sys

import grade21
import gates12 as g
import lock10 as l
import grade_publish
import grade_anchors
import csv

def assess(work,case,manifest,seal,out):
    board,hdr,plan,ledger={
        "mount-camera":("camera","b6b445a3f1ed2e37d8a3c564aa84ff03f6215c3d4f0818d379b6e1a61435a6d5",
                        "a12dbb0231d64c2bdb2ba14927784003896d4f3fcd730ae2deae3576b301d298",False),
        "socket":("socket",grade21.HEADER,grade21.PLAN,True),
        "host-video":("video",grade21.HEADER,grade21.PLAN,True)
    }["mount-camera" if case in ("first-camera","matched-camera") else
      "socket" if case in ("group1-socket","group2-socket") else case]
    if l.sha(manifest)!=seal or l.sha(work/"plan/fieldplan.json")!=plan or l.digest(g.pin(work/"plan"))!=hdr:
        raise ValueError("changed supplemental inputs")
    registered=set()
    for row in l.read(manifest):
        pair=row["seed"],row["arm"]
        if (row["board"]!=board or row["seed"] not in grade21.SEEDS or pair in registered
                or row["arm"] not in {"raw","retry","fit","hybrid","capacity","capacity2"}
                or l.sha(Path(row["file"]))!=row["sha256"]):
            raise ValueError("unbound supplemental submission")
        registered.add(pair)
    name="independent-"+case
    root=work/name
    folder=grade21.campaign/"r14"
    def call(script,*args):
        subprocess.run([sys.executable,str(folder/script),*map(str,args)],check=True)
    controls=["--reuse",work/("both-"+board)] if ledger else []
    if case=="matched-camera":
        controls.extend(["--reuse",work/"independent-mount-camera"])
    donor=work/("independent-first-"+board)
    if donor!=root and (donor/"history/fv/0000.json").exists():
        controls.extend(["--reuse",donor])
    if not (root/"complete").exists():
        call("grade_queue.py",work,name,"--automatic",manifest,"--include-human",board,
             "--workers",2,"--secondary",*controls)
    if not (root/"heat.csv").exists():
        hot=[item for path in controls[1::2] if (path/"heat.csv").exists() for item in ("--reuse",path)]
        call("grade_heat.py",work,name,*hot,"--reuse",work/"human","--workers",1)
    call("grade_evidence.py",root/"intervals.csv",root)
    if l.sha(manifest)!=seal:raise ValueError("manifest changed")
    output=out/name
    (root/"plates").mkdir(exist_ok=True)
    grade_publish.copy(root,output)
    with (output/"anchors.csv").open("w",newline="") as f:
        for i,row in enumerate(grade_anchors.read(root)):
            if not row["anchor_pass"]:
                raise ValueError("fixed anchor moved")
            if not i:
                w=csv.DictWriter(f,fieldnames=list(row))
                w.writeheader()
            w.writerow(row)
    (root/"exported").touch()

if __name__=="__main__":
    case,path,digest,out=sys.argv[1:]
    assess(Path.cwd(),case,Path(path).resolve(),digest,Path(out))

