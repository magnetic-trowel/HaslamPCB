# SPDX-License-Identifier: GPL-3.0-or-later
"""Register all auxiliary R14 placements on each complete, matched circuit.

Regenerate selection from the saved native files. A skip consumes a slot but
never creates a nomination. Fail before publishing on stale files or rules.
"""
from argparse import ArgumentParser
import csv
from pathlib import Path

from registered14 import submitted
from options14 import SEEDS, bundle, read, save, stamp

BASE = ("raw","fit","capacity","capacity2")
NEW = ("instruct","both","autonomous","alternate")


def registration(runner, work, primary=False):
    jobs=read(runner/"common/inputs.json")
    boards=sorted({j["board"] for j in jobs.values()})
    if not boards or set(jobs)!={f"{b}-{s}" for b in boards for s in SEEDS}:
        raise ValueError("incomplete first-author ledger")
    rows={b:[] for b in boards}
    evidence=[]
    for key,job in sorted(jobs.items()):
        b,s=job["board"],job["seed"]
        if key!=f"{b}-{s}":
            raise ValueError("different enrollment")
        data=Path(job["data"])
        human=bundle(data/"human.kicad_pcb")
        if ".kicad_pcb" not in human or stamp(data/"start.kicad_pcb")!=job["pcb"]:
            raise ValueError("changed input")
        for arm in BASE+(NEW if not primary else ()):
            folder=(runner if arm in BASE else work/"supp")/"runs"/key/arm
            pcb=folder/"board.kicad_pcb"
            skip=folder.with_suffix(".skip")
            receipt=folder/"result.json"
            if skip.exists()==receipt.exists() or skip.exists() and pcb.exists():
                raise ValueError(f"incomplete or conflicting attempt {key}/{arm}")
            r=read(receipt) if receipt.exists() else {}
            if receipt.exists() and (not r.get("source_intact") or r.get("start_sha256")!=job["pcb"]
                                      or r.get("name")!=b or int(r.get("seed"))!=s):
                raise ValueError("unbound trial")
            sha=None
            if submitted(folder):
                sha=stamp(pcb)
                if bundle(pcb)!=dict(human,**{".kicad_pcb":sha}):
                    raise ValueError(f"rule sidecars {key}/{arm}")
                rows[b].append(dict(board=b,seed=s,arm=arm,file=str(pcb.resolve()),sha256=sha))
            stages=r.get("stages",{})
            evidence.append(dict(board=b,seed=s,arm=arm,status=r.get("status","skip"),sha256=sha,
                    attempted=r.get("attempted",False),shared=bool(r.get("shared_stages")),
                    wall_s=r.get("total_s"),planning_s=r.get("plan_s"),peak_KiB=r.get("peak_stage_rss_KiB"),
                    cpu_s=sum(a.get("user_s",0)+a.get("system_s",0) for a in stages.values()) if stages else None))
    return rows,evidence


def publish(runner, work, primary=False):
    rows,evidence=registration(runner,work,primary)
    if not primary:
        dest=work/"ablation"
        dest.mkdir(exist_ok=True)
        for board,items in rows.items():
            target=dest/(board+".json")
            if target.is_file():
                if read(target)!=items:
                    raise ValueError("different prior registration")
                continue
            tmp=target.with_suffix(".new")
            save(tmp,items)
            tmp.rename(target)
        with (work/"ablation-cost.csv").open("w",newline="") as f:
            table=csv.DictWriter(f,fieldnames=evidence[0])
            table.writeheader()
            table.writerows(evidence)
    print(len(evidence),"slots",sum(map(len,rows.values())),"boards",
          len({x["sha256"] for v in rows.values() for x in v}),"unique PCB hashes")


if __name__=="__main__":
    p=ArgumentParser()
    p.add_argument("runner",type=Path)
    p.add_argument("work",type=Path)
    p.add_argument("--primary",action="store_true")
    publish(**vars(p.parse_args()))
