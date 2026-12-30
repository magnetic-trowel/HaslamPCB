# SPDX-License-Identifier: GPL-3.0-or-later
"""Counterfactual pre-route fallback. Never inspect physical outcomes to choose.

If the first exit plan lacks a suggestion, spend the slot on the untouched
drawing. An attempted route with opens or other failures stays an attempt.
A reference to the literal receipt charges the entire raw opportunity.
"""
from pathlib import Path
import argparse
import json
from hashlib import sha256


def read(p):
    return json.loads(p.read_bytes())


def sha(p):
    return sha256(p.read_bytes()).hexdigest()


def control(root, key, j):
    common = root/"common"/"jobs"/key
    case = root/"runs"/key
    draft = read(common/"session.json")
    if "failed" in draft:
        return dict(choice=None,reason="missing drawing")
    if (sha(common/"pose.json")!=draft["pose"] or sha(common/"problem.json")!=j["identity"]
            or sha(Path(j["data"])/"start.kicad_pcb")!=j["pcb"]):
        raise ValueError("changed trial")
    poses = read(common/"pose.json")["requested"]
    request = read(case/"capacity/request.json")
    plan = read(case/"capacity/plan.json")
    if (not request.get("exit_capacity") or request["requested"]!=poses
            or request["seed"]!=j["seed"] or plan["board_sha256"]!=j["pcb"]):
        raise ValueError("mismatched capacity input")
    held = not plan["alternatives"]
    arm = "raw" if held else "capacity"
    selected = case/arm
    decision = read(selected/"decision.json")
    if held and (decision["place"]!=poses or (case/"capacity/decision.json").exists()):
        raise ValueError("literal fallback did not retain the exact draft")
    if not held and decision["id"]!=plan["exit_plan"]["suggested"]:
        raise ValueError("different capacity decision")
    receipt = selected/"result.json"
    r = read(receipt)
    if (not r["source_intact"] or r["seed"]!=j["seed"] or r["start_sha256"]!=j["pcb"]
            or r["budget_s"]!=210 or r["rounds"]!=2):
        raise ValueError("changed route")
    extra = 0
    if held:
        h = read(case/"capacity/result.json")
        if h["attempted"] or h["status"]!="no candidate":
            raise ValueError("cannot replace an attempted route")
        extra = h["total_s"]
    return dict(choice=arm,reason=plan.get("reason") if held else "exit plan",
                receipt_sha256=sha(receipt),plan_sha256=sha(case/"capacity/plan.json"),
                decision_sha256=sha(selected/"decision.json"),
                charged_s=extra+r["total_s"],placement_sha256=r.get("pose_sha256"),
                board_sha256=r.get("sha256"))


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("out",type=Path)
    a = p.parse_args()
    jobs = read(a.root/"common/inputs.json")
    result = {k:control(a.root,k,j) for k,j in jobs.items()}
    with a.out.open("x",encoding="utf-8") as stream:
        json.dump(result,stream,indent=1,sort_keys=True)
        stream.write("\n")
