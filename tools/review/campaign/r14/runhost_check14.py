# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent final-output pose audit using the Haslam reader, without KiCad."""
import argparse
from pathlib import Path
from runhost14 import bundle, inputs, pilot, read, save, sha


def check(runner,work):
    jobs = inputs(runner)
    originals,outputs,rows = {},{},[]
    for arm in ("host","pour"):
        batch=read(work/(arm+"-batch.json"))
        for trial in batch:
            case=trial["board"]+"-"+str(trial["seed"])
            d=Path(jobs[case]["data"])
            human=d/"human.kicad_pcb"
            path=Path(trial["file"])
            if (trial["arm"]!=arm or sha(human)!=read(d/"reset.json")["original"]
                    or bundle(path)!={**bundle(human),".kicad_pcb":trial["sha256"]}):
                raise ValueError("source or submitted material changed")
            if human not in originals:
                originals[human]=pilot.Snapshot(human)
            if path not in outputs:
                outputs[path]=pilot.Snapshot(path)
            reference=originals[human]
            final=outputs[path]
            pilot.verify(reference,final,{})
            if pilot.pose_hash(reference)!=pilot.pose_hash(final):
                raise ValueError("pose mismatch")
            rows.append(dict(case=case,arm=arm,reference_sha256=sha(human),
                             final_sha256=sha(path),pose_sha256=pilot.pose_hash(final),
                             footprints=len(final.board.footprints)))
    if len(rows)!=33 or len({(r["case"],r["arm"]) for r in rows})!=33:
        raise ValueError("unexpected schedule")
    save(work/"verified-poses.json",rows)
    print("verified",len(rows),"rows",len(outputs),"unique files",len(originals),"references")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runner",type=Path)
    parser.add_argument("work",type=Path)
    args=parser.parse_args()
    check(args.runner,args.work)
