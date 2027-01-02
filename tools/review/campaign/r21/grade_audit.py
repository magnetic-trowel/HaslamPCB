# SPDX-License-Identifier: GPL-3.0-or-later
"""Separate, path-free finite-volume sensitivity evidence from sealed R21 packets."""
from collections import defaultdict
import csv
from pathlib import Path
from statistics import median
import sys

import grade21
import grade_contacts as contacts
import gates12 as g
import lock10 as lock
import score10


def methods(d):
    # The two contacts share land samples wherever there is no distinct barrel.
    # The overlay is a repeat on unmodified copper when no overlay exists.
    complete=d["complete"]
    axes=score10.finite_volume(d) if complete else {}
    for overlay in (False,True):
        changed=d.get("overlay_rails",{}) if overlay else {}
        rails={**d["rails"],**changed}
        for mode in ("land","wall"):
            tag=("overlay_" if overlay else "")+mode
            raw=[]
            explicit=errors=0
            totals=defaultdict(float)
            for i,(_,r) in enumerate(sorted(rails.items())):
                variants={s["contact"] for s in r["samples"]}
                explicit+=mode in variants
                for s in r["samples"]:
                    if s["contact"]!=(mode if mode in variants else "land"):
                        continue
                    pitch=s["pitch_mm"]
                    phase=tuple(s["phase"])
                    fail="error" in s
                    errors+=fail
                    raw.append([i,pitch,phase,s.get("loss_W"),s.get("drop_V"),fail])
                    if not fail:
                        totals[pitch,phase]+=s["loss_W"]
            p,q=d["pitches_mm"]
            stats=dict(loss_W=None,low_W=None,high_W=None,drop_V=None,
                       coarse_W=None,fine_W=None,delta_W=None,relative_change=None)
            if complete:
                x=axes["dc_W"][tag]
                by_pitch={v:[w for (u,_),w in totals.items() if v==u] for v in (p,q)}
                if len(totals)!=4 or any(len(w)!=2 for w in by_pitch.values()):
                    raise ValueError("missing FV phases")
                a,b=(median(by_pitch[v]) for v in (p,q))
                stats.update(loss_W=x["median"],low_W=x["low"],high_W=x["high"],
                             drop_V=axes["max_drop_V"][tag]["median"],coarse_W=a,fine_W=b,
                             delta_W=b-a,relative_change=(b-a)/a if a else None)
            yield dict(method=tag,changed_rails=len(changed),rail_count=len(rails),
                       explicit_contacts=explicit,coarse_mm=p,fine_mm=q,failed_samples=errors,
                       sample_digest=lock.digest(sorted(raw)),**stats,
                       max_kcl=axes.get("max_kcl"),max_energy=axes.get("max_energy"))


def extract(work,root):
    pin=g.pin(work/"plan")
    plan=lock.sha(work/"plan/fieldplan.json")
    if work.parent.name=="mount":
        expected="a12dbb0231d64c2bdb2ba14927784003896d4f3fcd730ae2deae3576b301d298"
        header="b6b445a3f1ed2e37d8a3c564aa84ff03f6215c3d4f0818d379b6e1a61435a6d5"
    else:
        expected,header=grade21.PLAN,grade21.HEADER
    if (plan,lock.digest(pin))!=(expected,header):
        raise ValueError("unbound assessment")
    tested=set()
    for row,rec in g.frozen(root,root/"audit.json"):
        job=rec["job"]
        folder=root/job
        human=row["arm"]=="human"
        native=g.readpacket(folder/"native.json")
        if native["job"]!=job or not native["result"]["submitted_clean" if human else "strict"]:
            continue
        info=contacts.identity(row,rec,root,work/"plan")
        if not info:raise ValueError("missing signed reference FV study "+job)
        binding,original=info
        path=work/"contacts"/(lock.digest(binding)+".json")
        packet=g.readpacket(path)
        if packet["binding"]!=binding:
            raise ValueError("source binding changed")
        for assay,d in (("registered",original),("contact",packet.get("dc"))):
            axes=score10.finite_volume(d) if d and d["complete"] else {}
            if assay=="contact" and packet["axes"]!=axes:
                raise ValueError("changed reply")
            if not d:
                raise ValueError("missing contact sensitivity "+job)
            for v in methods(d):
                for name in ("median","low","high"):
                    v["reference_"+name+"_V"]=axes.get("sense_V",{}).get("reference",{}).get(v["method"],{}).get(name)
                key=row["board"],row["seed"],row["arm"],assay,v["method"]
                if key in tested:
                    raise ValueError("duplicate label")
                tested.add(key)
                yield dict(study=root.name,board=row["board"],seed=row["seed"],arm=row["arm"],
                           source="submitted" if human else "refilled",job=job,
                           pcb_sha256=row["files"][lock.PCB],fieldplan_sha256=plan,
                           assay=assay,complete=d["complete"],packet_sha256=lock.sha(path) if assay=="contact" else binding["primary"],
                           contact_limit_mm=packet["limit_mm"],
                           packet_seconds=d.get("seconds"),**v)


def export(work,dest,names):
    records=[r for name in names for r in extract(work,work/name)]
    if any("/" in str(value) or chr(92) in str(value) for r in records for value in r.values()):
        raise ValueError("unexpected path in report")
    with dest.open("w",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)
    print(len(records),lock.sha(dest))


if __name__=="__main__":
    export(Path(sys.argv[1]).resolve(),Path(sys.argv[2]),sys.argv[3:])

