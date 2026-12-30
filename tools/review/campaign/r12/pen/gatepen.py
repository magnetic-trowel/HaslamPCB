# SPDX-License-Identifier: GPL-3.0-or-later
"""Join controlled direct-drawing attempts to blinded selection after the vote."""
from pathlib import Path
import json
from panel12 import W, checked, read, digest, files, branches, jobs, PCB, save

def seal():
    checked()
    votes=W/"votes"
    for name,h in read(votes/"seal.json").items():
        if digest(votes/name)!=h:
            raise ValueError("lost nominee seal")
    chosen = read(votes/"audit.json")
    attempts = []
    labels = {(e["board"],e["seed"],e["arm"],e["id"]):e for e in chosen}
    if len(labels)!=len(chosen):
        raise ValueError("duplicate ballots")
    allrows = list(chosen)
    for t in range(1,5):
        controls=read(W/("turn%d.json"%t))["trials"]
        for stem,mode in branches(t):
            treatment=mode=="assisted"
            arm="hybrid" if treatment else "native"
            for key,item in jobs(stem).items():
                folder=W/(stem+mode)/key
                h=controls[stem+mode+"/"+key]
                if any(digest(folder/name)!=f for name,f in h.items()):
                    raise ValueError("trial digest changed")
                r=read(folder/"result.json")
                label=(item["board"],item["seed"],arm,"turn%d"%t)
                event=labels.get(label)
                if bool(event)!=(r["status"]=="native"):
                    raise ValueError("eligibility mismatch")
                entry=dict(board=item["board"],seed=item["seed"],arm=arm,id=label[3],
                           compiled=r["status"] in ("native","DRC"),attempted=r.get("attempted"),
                           chosen=bool(event and event["chosen"]),errors=r.get("errors"),opens=r.get("opens"),
                           state=r["status"],basis=r.get("option"),receipt=digest(folder/"result.json"))
                if entry["compiled"]:
                    pcb=folder/PCB
                    if r["sha256"]!=digest(pcb):
                        raise ValueError("saved copper changed")
                    entry["pcb_sha256"]=r["sha256"]
                    if not event:
                        allrows.append(dict(board=label[0],seed=label[1],arm=label[2],id=label[3],
                                            chosen=False,file=str(pcb),data=item["data"],stage="layout",
                                            assisted=treatment,pcb_sha256=r["sha256"],files=files(pcb)))
                attempts.append(entry)
    if len(attempts)!=112:
        raise ValueError("incomplete denominator")
    for item in jobs("first").values():
        pcb=Path(item["data"])/"human.kicad_pcb"
        allrows.append(dict(board=item["board"],seed=item["seed"],arm="human",id="published",
                            chosen=True,file=str(pcb),data=item["data"],stage="layout",
                            assisted=False,pcb_sha256=digest(pcb),files=files(pcb)))
    for path,obj in [(W/"audit_all.json",allrows),(W/"attempts.json",attempts)]:
        if path.exists():
            if read(path)!=obj:
                raise ValueError("gate record changed")
        else:
            save(path,obj)
        print(path.name,len(obj),digest(path))

if __name__=="__main__":
    seal()
