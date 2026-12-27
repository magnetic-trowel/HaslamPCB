# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Isolate the host time split using the same cold offer pool and route budget."""
from pathlib import Path
import json
import sys
import shutil
from campaign19n20 import cpu
from haslam.stage import population,shared,dispatch
from audit19n20 import audit


def trial(work,name,seed,plane,seconds,place_share,route_share):
    key=f"split-{name}-{seed}"
    root=work/key
    tag=f"p{int(plane)}"
    root.mkdir(exist_ok=True)
    src=work/"sources"/name
    for filename in ("in.kicad_pcb","plane.kicad_pcb","dispatch.json","switching.sqlite"):
        if (src/filename).exists() and not (root/filename).exists():
            shutil.copyfile(src/filename,root/filename)
    start=cpu()
    menu=shared.cold(root,tag,12) if not plane else None
    member=population.route(root,tag,plane=plane,seed=seed+1,seconds=seconds,menu_report=menu,
                            shares=(place_share,route_share))
    candidate=population.evaluate_member(root,tag)
    cost=cpu()-start
    entry=dict(tag=tag,shares=member["shares"],cpu=cost,seconds=seconds,
               retained=candidate["retained"],errors=candidate["errors"],opens=candidate["opens"],
               source=member["input"],output=member.get("output"),
               offers=sorted(dispatch.digest(p) for p in (root/tag/"offers").glob("*.json")))
    path=root/"slots.json"
    slots=json.loads(path.read_text()) if path.exists() else []
    population.save(path,slots+[entry])
    audit(work,key)


if __name__=="__main__":
    work,name,seed,plane,seconds,place,route=sys.argv[1:]
    trial(Path(work).resolve(),name,int(seed),bool(int(plane)),int(seconds),float(place),float(route))
