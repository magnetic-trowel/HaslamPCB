# SPDX-License-Identifier: GPL-3.0-or-later
"""Re-use the original sealed native choice when testing a new editing menu."""
import argparse
from hashlib import sha256
from pathlib import Path

from experiment9 import read, save, sha
from select10 import lockcase, proposal


def verify(spool):
    seal = read(spool/"seal.json")
    for key in ("picks.json","private.json","audit.json","digests.json"):
        if sha(spool/key)!=seal[key]:
            raise ValueError("changed sealed choices")
    return seal["audit.json"]


def control(work,old,expected):
    """Rebuild the blinded prompt, eligibility, requests and exact saved copies."""
    if verify(old)!=expected:
        raise ValueError("changed control")
    jobs = read(work/"inputs.json")
    rows = [r for r in read(old/"private.json").values() if r["arm"]=="native"]
    events = [r for r in read(old/"audit.json") if r["arm"]=="native"]
    picks = read(old/"picks.json")
    if len(rows)!=len(jobs) or {r["key"] for r in rows}!=set(jobs):
        raise ValueError("control coverage mismatch")
    fields = ("slot","files","request")
    def view(job):
        return {k:tuple(v[f] for f in fields) for k,v in job["proposals"].items()}
    result = []
    for row in rows:
        key = row["key"]
        prompt,current = proposal(work,key,lockcase(work,key),"native")
        if "prompt" in row and sha256(prompt.encode()).hexdigest()!=row["prompt"]:
            raise ValueError("changed control message "+key)
        if (any(row[k]!=current[k] for k in ("arm","board","seed","data")) or view(current)!=view(row)):
            raise ValueError("changed control copies "+key)
        options = {r["slot"]:r for r in current["proposals"].values()}
        group = [r for r in events if r["board"]==row["board"] and r["seed"]==row["seed"]]
        if len(group)!=len(options) or {r["id"] for r in group}!=options.keys():
            raise ValueError("missing control event "+key)
        pick = picks[key+"-native"]["choice"]
        for r in group:
            slot = r["id"]
            record = options[slot]
            if (r["files"]!=record["files"] or r["pcb_sha256"]!=record["files"][".kicad_pcb"]
                    or r["chosen"]!=(slot==pick)):
                raise ValueError("changed selection "+key)
            result.append(dict(r,file=record["file"],edit=record["edit"],before=current["input"]))
    return result


def merge(work,old,fingerprint,new,out):
    original = control(work,old,fingerprint)
    fresh = verify(new)
    jobs = read(work/"inputs.json")
    decisions = read(new/"picks.json")
    events = read(new/"audit.json")
    for arm in {r["arm"] for r in events}:
        if (arm=="native" or {f'{r["board"]}-{r["seed"]}' for r in events if r["arm"]==arm}!=set(jobs)
                or any(key+"-"+arm not in decisions for key in jobs)):
            raise ValueError("invalid assisted coverage")
    out.mkdir(parents=True)
    save(out/"audit.json",original+events)
    save(out/"source.json",dict(native=fingerprint,experiment=fresh,inputs=sha(work/"inputs.json"),
                                 audit=sha(out/"audit.json")))
    print(len(original),"verified controls",len(events),"new copies",sha(out/"audit.json"))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("work",type=Path)
    p.add_argument("old",type=Path)
    p.add_argument("fingerprint")
    p.add_argument("--new",type=Path)
    p.add_argument("--out",type=Path)
    a=p.parse_args()
    if a.new and a.out:
        merge(a.work.resolve(),a.old,a.fingerprint,a.new,a.out)
    else:
        print(len(control(a.work.resolve(),a.old,a.fingerprint)),"verified controls")
