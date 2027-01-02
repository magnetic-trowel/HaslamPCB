# SPDX-License-Identifier: GPL-3.0-or-later
"""Bind placement novelty to actual native submissions and report every refusal."""
import csv
from hashlib import sha256
import json
from pathlib import Path
import sys

SLOTS=["raw","fit","capacity","retry","hybrid","capacity2"]


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def pose(folder):
    f=folder/"decision.json"
    if f.is_file():
        return {k:[float(x),float(y),float(angle)%360] for k,(x,y,angle)
                in read(f)["place"].items()}


def evidence(root,clean):
    trials=read(root/"primary.json")["trials"]
    table={(r["case"],r["slot"]):r for r in trials}
    with (root/"usage.csv").open() as f:
        usage={(r["board"]+"-"+r["seed"],r["slot"]):r for r in csv.DictReader(f)}
    with (clean/"gates.csv").open() as f:
        gates={}
        for r in csv.DictReader(f):
            k=(r["board"]+"-"+r["seed"],r["arm"])
            if k in gates:
                raise ValueError("duplicate independent assessment")
            gates[k]=r
    repeats=read(root/"replay/replay.json")
    if len(table)!=60 or set(table)!=set(usage) or len(repeats)!=3:
        raise ValueError("unexpected denominator")
    rows=[]
    for case in sorted(set(k for k,s in table)):
        start=pose(root/"runs"/case/"fit")
        seen=set()
        for s in SLOTS+["replay"]:
            repeat=s=="replay"
            key=(case,"raw" if repeat else s)
            receipt=table[key]
            charges=usage[key]
            folder=root/"runs"/case/s
            saved=receipt.get("board_sha256")
            expected=receipt["result_sha256"]
            status=receipt["trial"]
            wall=charges["wall_s"]
            if repeat:
                matches=[x for x in repeats if x["case"]==case]
                if not matches:
                    continue
                item,=matches
                if expected!=item["original_sha256"] or receipt["failed_stage"]!="place":
                    raise ValueError("replay not from failed placement")
                saved=item["board_sha256"]
                expected=item["result_sha256"]
                status=item["status"]
                wall=item["charged_second_s"]
                folder=root/"replay/runs"/case/"raw"
            result=folder/"result.json"
            if digest(result if result.exists() else folder.with_suffix(".skip"))!=expected:
                raise ValueError("changed trial")
            info=read(result) if result.exists() else {}
            if saved and digest(folder/"board.kicad_pcb")!=saved:
                raise ValueError("changed submission")
            before=sum(info["pre_errors"].values()) if "pre_errors" in info else None
            after=sum(info["errors"].values()) if "errors" in info else None
            if repeat:
                item.update(pre_errors=before, errors=after)
            strict=None
            issues=""
            if saved and repeat:
                native=(clean/("independent-replay-"+case.split("-")[0])).glob("*/native.json")
                assessed=(read(src)["result"] for src in native)
                g,=(r for r in assessed if r["saved_sha256"]==saved)
                strict=g["strict"]
                issues="|".join(g["issues"])
            elif saved:
                g=gates[key]
                if g["sha256"]!=saved or g["strict"] not in ("True","False"):
                    raise ValueError("unbound gate")
                strict=g["strict"]=="True"
                issues=g["issues"]
            elif not repeat and key in gates:
                raise ValueError("unexpected independent submission")
            state=pose(folder)
            if saved and not state:
                raise ValueError("missing submission pose")
            changed=identity=None
            if state:
                if set(state)!=set(start):
                    raise ValueError("changed movable refs")
                changed=sum(v!=start[k] for k,v in state.items())
                identity=sha256(json.dumps(state,sort_keys=True,allow_nan=False).encode()).hexdigest()
            # Count revision novelty over a strict fit, then earlier strict revisions.
            # A new board hash alone does not establish new physical placement.
            extra=None
            if s in ("fit","retry","hybrid","capacity2") and strict:
                extra=identity not in seen
                seen.add(identity)
            rows.append(dict(case=case,slot=s,status=status,owner=charges["owner"] if not repeat else "replay",
                failed_stage=info.get("failed_stage"),pre_errors=before,opens=info.get("opens"),
                errors=after,strict=strict,issues=issues,changed_vs_fit=changed,
                new_strict_in_sequence=extra,pose_sha256=identity,board_sha256=saved,
                fit_sha256=table[case,"fit"].get("board_sha256"),result_sha256=expected,
                model_source=charges["model_source"],additional_input=int(charges["input_tokens"])
                    if s in ("raw","retry") else 0,additional_output=int(charges["output_tokens"])
                    if s in ("raw","retry") else 0,local_charged_s=wall))
    return rows,repeats


if __name__=="__main__":
    root=Path(sys.argv[1])
    rows,rep=evidence(root,Path(sys.argv[2]))
    with (root/"summary.csv").open("x",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    with (root/"replay-public.json").open("x") as f:
        json.dump(rep,f,allow_nan=False,indent=2,sort_keys=True)
    for slot in SLOTS+["replay"]:
        subset=[r for r in rows if r["slot"]==slot]
        print(slot,len(subset),sum(bool(r["board_sha256"]) for r in subset),
            sum(bool(r["strict"]) for r in subset),sum(bool(r["new_strict_in_sequence"]) for r in subset),
            sum(r["additional_input"] for r in subset),sum(r["additional_output"] for r in subset),
            round(sum(float(r["local_charged_s"]) for r in subset),1))
