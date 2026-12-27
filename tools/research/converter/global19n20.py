# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Give both cold placers the same global router reservation in the host CLI."""
from pathlib import Path
import json
import shutil
import subprocess
import sys
from unittest.mock import patch
from audit19n20 import audit
from campaign19n20 import cpu
from haslam.stage import population,shared,dispatch


def trial(work,arm,name,seed,seconds):
    src=work/"sources"/name
    key=f"{arm}-{name}-{seed}"
    root=work/key
    root.mkdir()
    for f in ("in.kicad_pcb","plane.kicad_pcb","dispatch.json","switching.sqlite"):
        if (src/f).is_file():
            shutil.copyfile(src/f,root/f)
    call=subprocess.run
    calls=[]
    def reserve(args,*a,**kw):
        if isinstance(args,list) and args[1:4]==["-m","haslam.joint.cli","run"]:
            args=args+["--set",f"loop.place_share={20/seconds}","--set","loop.route_share=0.9"]
            calls.append(True)
        return call(args,*a,**kw)
    t=cpu()
    menu=shared.cold(root,"p0",12) if arm=="m20" else None
    with patch.object(subprocess,"run",reserve):
        pop=population.route(root,"p0",plane=False,seed=seed+1,seconds=seconds,menu_report=menu)
    fitness=population.evaluate_member(root,"p0")
    used=cpu()-t
    if len(calls)!=1:
        raise ValueError("missing joint reservation")
    report=json.loads((root/"p0/report.json").read_text())
    row=(report.get("iterations") or [{}])[0]
    route=row.get("stages",{}).get("route",{})
    receipt=dict(arm=arm,board=name,seed=seed,tag="p0",cpu=used,seconds=seconds,input=pop["input"],
        dispatch=dispatch.digest(src/"dispatch.json"),output=pop.get("output"),
        errors=fitness["errors"],opens=fitness["opens"],retained=fitness["retained"],
        place_s=row.get("place_s"),router_s=route.get("router_s"),status=route.get("status"),
        shares={k:report["opts"][k] for k in ("place_share","route_share")})
    population.save(root/"slots.json",[receipt])
    population.save(work/"receipts"/(key+".json"),receipt)
    audit(work,key)


if __name__=="__main__":
    work,arm,name,seed,seconds=sys.argv[1:]
    trial(Path(work).resolve(),arm,name,int(seed),int(seconds))
