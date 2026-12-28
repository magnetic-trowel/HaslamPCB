# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare the completed initial-width trial to its exact fresh joint controls.

    cd WIDTH
    PYTHONPATH=BACKEND python placement8_width_pair.py MATCHED FRESH_JOINT

Run after placement8_width.py report, fresh_finish8.py and the independent
fresh host checks. This comparison never chooses a review trial by outcome.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

import placement8 as replay


def sample(folder):
    s = replay.read(folder/"stats.json")
    if (s.get("error") or s["status"]!=("done" if s["clean"] else "dc")
            or replay.sha(folder/"board.kicad_pcb")!=s["refilled_sha256"]
            or replay.sha(folder/"audit.json")!=s["audit_sha256"]
            or replay.sha(folder/"drc.json")!=s["drc_sha256"]):
        raise ValueError("incomplete or changed grade in "+folder.name)
    return s


def panel(matched,host):
    sys.path.insert(0,str(Path("checker").resolve()))
    from cold8 import _copper, pair
    from haslam.board.kicad_file import load

    checks = host/"independent"
    driver = host/"driver"
    grade,match = [replay.read(checks/name) for name in ("checks.json","matched.json")]
    selection = replay.read("selection.json")
    plans = replay.read(matched/"plan.json")
    summary = replay.read("summary.json")
    if (selection["source"]!=replay.sha(matched/"plan.json") or match["failures"]
            or match["audit"]!=replay.sha(checks/"checks.json")
            or grade["plan"]!=replay.sha(driver/"plan.json")
            or replay.read(driver/"plan.json")["starts_sha256"]!=replay.sha(host/"starts.json")):
        raise ValueError("different source or missing independent evidence")

    rows = {}
    for item in selection["items"]:
        job = item["job"]
        key = job.removesuffix("-ordinary")
        pool = item["key"]
        if summary[job]["key"]!=plans["rows"][job]["joint"] or summary[job]["key"]!=pool:
            raise ValueError("different placement key "+job)
        assigned = grade["records"][key]
        checked = match["records"][key]
        chosen = checked["selected"]
        original = matched/replay.checked(pool)
        before = sample(original)
        current = replay.checked(pool)
        width = sample(current)
        output = driver/key/"trials"
        if (not chosen or chosen!=assigned["selected"]
                or any(replay.sha(output/k)!=assigned["files"]["trials/"+k]
                       for k in ("result.json","comparison.json"))):
            raise ValueError("incomplete review "+key)
        decision = replay.read(output/"result.json")
        if decision["selected"]!=chosen or decision["parent_sha256"]!=before["refilled_sha256"]:
            raise ValueError("different parent or decision "+key)

        for trial in ("input",chosen):
            proof = checked["rows"][trial]
            used = proof["used"]
            folder = checks/key/trial
            result = sample(folder)
            if (not result["clean"] or result["sources"]!=before["sources"]
                    or used["source"]!="separate" or used["edges"] or used["solids"] or not used["same_rules"]
                    or replay.sha(output/trial/"board.kicad_pcb")!=proof["original_sha256"]
                    or result["input_sha256"]!=proof["original_sha256"]
                    or result["refilled_sha256"]!=used["checked_sha256"]
                    or replay.sha(folder/"stats.json")!=assigned["rows"][trial]["verification_sha256"]):
                raise ValueError("missing correspondence "+key+"/"+trial)
        start = sample(checks/key/"input")
        if (start["input_sha256"]!=before["refilled_sha256"] or start["input_files"]!=result["parent_files"]
                or width["sources"]!=before["sources"] or width["input_files"]!=replay.files(replay.board(pool))
                or not replay.trusted(item["name"],width)):
            raise ValueError("incompatible width and review controls "+key)

        record = dict(selected=chosen,choice_stats_sha256=replay.sha(folder/"stats.json"),
                      width_stats_sha256=replay.sha(current/"stats.json"),
                      width_vs_joint=pair(width,before),width_vs_choice=pair(width,result))
        if record["width_vs_joint"]!=summary[job]["comparison"]:
            raise ValueError("placement grade changed "+key)
        compact = set(replay.read(Path("data")/item["name"]/"roles.json")["compact"])
        if compact:
            def signature(d):
                geometry = _copper(load(d/"board.kicad_pcb"),compact)
                details = replay.read(d/"audit.json")["switch"]["compact"]
                return dict(copper_sha256=replay.digest(geometry),
                            area_mm2=sum(t["area_mm2"] for t in details.values()))
            record["compact"] = {tag:signature(d) for tag,d in
                                  (("joint",original),("width",current),("choice",folder))}
        rows[key]=record
    replay.save("paired.json",rows)
    for k,r in rows.items():
        print(k,r["selected"],r["width_vs_choice"].get("probe_W"),r["width_vs_choice"].get("drop_V"))


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("matched",type=Path)
    parser.add_argument("host",type=Path)
    args = parser.parse_args()
    panel(args.matched,args.host)
