# SPDX-License-Identifier: GPL-3.0-or-later
"""Summarize editor and router receipts independently of the field referee."""
import argparse
import json
from pathlib import Path
from collections import Counter
from hashlib import sha256


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


from runstats15 import models
import rundraft18


def trials(root):
    jobs = read(root/"common/inputs.json")
    out = []
    previous = dict(hybrid="fit",capacity2="fit",retry="fit")
    rundraft18.validate(root,jobs)
    for p in sorted((root/"runs").glob("*/*.skip")):
        row = read(p)
        if (p.stem,row["status"]) not in {("raw","missing drawing"),("retry","missing drawing"),
                                          ("hybrid","no measured fit loss"),("capacity2","no measured fit loss")}:
            raise ValueError("unknown absent trial")
        out.append(dict(case=p.parent.name,slot=p.stem,trial=row["status"],
                        total_s=0,route_input_sha256=None,peak_KiB=0,result_sha256=digest(p)))
    for p in sorted((root/"runs").glob("*/*/result.json")):
        case,arm = p.parts[-3:-1]
        folder = p.parent
        j = jobs[case]
        r = read(p)
        if (not r["source_intact"] or r["start_sha256"]!=j["pcb"] or r["seed"]!=j["seed"]
                or r["budget_s"]!=210 or r["rounds"]!=2 or r["pitch"]!=.5):
            raise ValueError("different start or policy")
        board = folder/"board.kicad_pcb"
        if r.get("sha256") and digest(board)!=r["sha256"]:
            raise ValueError("changed board")
        plan = read(folder/"plan.json") if (folder/"plan.json").exists() else {}
        route = read(folder/"route.json") if (folder/"route.json").exists() else {}
        report = route.get("router",{}).get("report") or {}
        decision = read(folder/"decision.json") if (folder/"decision.json").exists() else {}
        exits = plan.get("exit_plan",{})
        evolution = plan.get("evolution") or {}
        rounds = evolution.get("generations",[])
        revision = arm in previous
        source = root/(arm if revision else "common")/"jobs"/case
        pose = read(folder.with_suffix(".json"))["requested"]
        if arm not in ("raw","retry") and (folder/"request.json").is_file():
            requested = read(folder/"request.json")
            if (not requested.get("exit_capacity") or requested["requested"]!=pose
                    or not requested.get("route_trials") or requested["limit"]!=5):
                raise ValueError("incorrect planning request")
            old_id = None
            if revision:
                first = folder.parent/previous[arm]/"decision.json"
                if first.exists():
                    old_id = read(first).get("id")
            desired = next((k for k in exits.get("route_order",[]) if k!=old_id),None)
            if arm in ("fit","capacity") and requested.get("author_first") is not True:
                raise ValueError("first-author condition absent")
            if arm in ("hybrid","capacity2"):
                binding,loss=rundraft18.base(root,case,j)
                if (not loss or requested.get("evolve")!=rundraft18.evolve(root,case,j,arm) or r["draft_sha256"]!=binding["sha256"]):
                    raise ValueError("evolution input mismatch")
                desired=exits.get("evolved")
                if desired:
                    control,=[m for m in plan["alternatives"] if m["id"]==evolution["control"]]
                    if (evolution["parent_sha256"]!=binding["sha256"] or
                            control["place"]!=pose or desired==control["id"] or
                            not any(desired in t["offers"] for t in rounds)):
                        raise ValueError("unbound evolution")
            if plan and decision.get("id")!=desired:
                raise ValueError("wrong fresh route option")
        model = read(source/"session.json") if arm not in ("hybrid","capacity2") else {}
        original = read(folder.parent/"fit/decision.json")["place"] if arm in ("hybrid","capacity2") else None
        if model.get("pose"):
            drawing = source/"pose.json"
            if digest(drawing)!=model["pose"]:
                raise ValueError("changed author response")
            original = read(drawing)["requested"]
        if pose!=(original or {}):
            raise ValueError("model input changed")
        unchanged = decision["place"]==original if decision and original else None
        if (arm in ("raw","retry") or r.get("literal_fallback")) and decision and unchanged is not True:
            raise ValueError("literal control changed the drawing")
        native = None
        if route:
            artwork = folder/("prewired.kicad_pcb" if "reservation" in r else "placed.kicad_pcb")
            if digest(artwork)!=digest(Path(route["input"])):
                raise ValueError("different native router input")
            native = digest(artwork)
        projection = decision.get("routing",{})
        # Expose numerical forecasts only. No blocker labels, absolute paths
        # or source geometry leave the private trial tree.
        forecasts = {k:{key:n for key,n in projection[k].items() if type(n) in (int,float,bool)}
                     for k in ("exit_capacity","route_trials","receiver_paths") if isinstance(projection.get(k),dict)}
        previous_brief = read(source/"previous.json") if arm=="retry" else {}
        seen = {k:k in previous_brief for k in ("estimated_exit_capacity","estimated_route_trials","estimated_receiver_paths","alternate_placement")}
        out.append(dict(case=case,slot=arm,route_input_sha256=native,unchanged=unchanged,trial=r["status"],attempted=r["attempted"],
                        planner_sha256=r.get("planner_sha256"),planner_failure=r.get("planner_failure"),
                        fallback=r.get("literal_fallback",False),failed_stage=r.get("failed_stage"),
                        failure=r.get("failure"),exit_pressure="exit_capacity" in projection,
                        projected_trial="route_trials" in projection,advice=bool(exits.get("advice")),
                        order=exits.get("route_order",[]),placed_sha256=r.get("placed_sha256"),
                        charged_route="route" in r["stages"],shared_trial_sha256=r.get("shared_trial_sha256"),
                        shared_cpu_s=sum(r["stages"][k].get("user_s",0)+r["stages"][k].get("system_s",0)
                                         for k in r.get("shared_stages",[])),
                        pre_errors=sum(r.get("pre_errors",{}).values()) if "pre_errors" in r else None,
                        opens=r.get("opens"),errors=sum(r["errors"].values()) if "errors" in r else None,
                        **(dict(reservation_nets=r["reservation"]["nets"]) if "reservation" in r else {}),
                        **(dict(declined_reservation=True) if r.get("reservation_declined") else {}),
                        id=decision.get("id"),control=exits.get("control"),kind=decision.get("kind"),
                        alternatives=len(plan["alternatives"]) if plan else None,
                        hold=bool(plan.get("reason")) and not decision,
                        forecasts=forecasts,feedback_included=seen if arm=="retry" else None,
                        priced_j=len(requested.get("evolve",{}).get("j_eff_A_mm2",{})) if arm in ("hybrid","capacity2") and (folder/"request.json").is_file() else None,
                        evolved=exits.get("evolved"),draft_sha256=r.get("draft_sha256"),
                        evolution_offers=[len(x["offers"]) for x in rounds],
                        evolution_drivers=dict(Counter(driver for x in rounds for driver in x.get("drivers",{}).values())),
                        selected_drivers=[x["drivers"][exits["evolved"]] for x in rounds
                                          if exits.get("evolved") in x.get("drivers",{})],
                        selected_generations=[x["round"] for x in rounds if exits.get("evolved") in x["offers"]],
                        pressure_count=len(evolution.get("pressure_nets",[])),
                        owner_count=len(evolution.get("field_owners",[])),
                        blocker_count=len({b for x in rounds for b in x.get("blockers",[])}),
                        evolution_unpriced=len(evolution.get("unpriced",[])),
                        setup_s=r.get("plan_s",r["stages"].get("layout",{}).get("wall_s")),total_s=r["total_s"],shared_s=r.get("shared_s",0.),
                        peak_KiB=r["peak_stage_rss_KiB"],
                        cpu_s=sum(s.get("user_s",0)+s.get("system_s",0) for s in r["stages"].values()),
                        cpu_incomplete=any("user_s" not in s or "system_s" not in s for s in r["stages"].values()),
                        timeouts=[k for k,s in r["stages"].items() if s.get("timeout")],
                        native_cpu_s=report.get("cpu_s"),native_peak_mb=report.get("peak_mb"),
                        native_stop=report.get("autorouter_stop"),slot_gave_up=report.get("slot_gave_up"),
                        slot_wait_s=report.get("slot_wait_s"),
                        job_timeout_s=report.get("job_timeout_s"),router_s=route.get("router",{}).get("seconds"),
                        board_sha256=r.get("sha256"),orphan=board.is_file() and not bool(r.get("sha256")),
                        pose_sha256=r.get("pose_sha256"),
                        result_sha256=digest(p)))
    return out


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("--out",type=Path)
    a = p.parse_args()
    report = dict(sessions=models(a.root),trials=trials(a.root))
    groups = {}
    for t in report["trials"]:
        if t["route_input_sha256"] is not None:
            groups.setdefault((t["case"],t["route_input_sha256"]),[]).append(t)
    order = ("raw","fit","capacity","retry","hybrid","capacity2")
    receipts = {r["result_sha256"]:r for r in report["trials"]}
    for t in report["trials"]:
        if t.get("shared_trial_sha256"):
            peer = receipts[t["shared_trial_sha256"]]
            for k in ("case","placed_sha256","route_input_sha256","board_sha256","pose_sha256","opens","errors"):
                if t[k]!=peer[k]:
                    raise ValueError("shared route differs")
    if a.out:
        cases = read(a.root/"common/inputs.json")
        if set((t["case"],t["slot"]) for t in report["trials"])!={(k,s) for k in cases for s in order}:
            raise ValueError("missing opportunity")
        if len(report["sessions"])!=len(cases)*2:
            raise ValueError("missing author receipt")
    for events in groups.values():
        events.sort(key=lambda r:order.index(r["slot"]))
    report["identical_inputs"] = [
        dict(case=k,sha256=h,slots=[r["slot"] for r in events],
             canonical=events[0]["slot"],canonical_receipt_sha256=events[0]["result_sha256"],
             distinct_outputs=len({r["board_sha256"] for r in events if r["board_sha256"]}),
             distinct_executions=sum(not r["shared_trial_sha256"] for r in events),
             opens=[r["opens"] for r in events]) for (k,h),events in groups.items() if len(events)>1]
    for k in sorted(set(r["kind"] for r in report["sessions"])):
        items = [r for r in report["sessions"] if r["kind"]==k]
        print(k,len(items),*(round(sum(r[q] or 0 for r in items),2)
                          for q in ("summed_s","input_tokens","cached","output_tokens","failed")))
    for k in sorted(set(r["slot"] for r in report["trials"])):
        items = [r for r in report["trials"] if r["slot"]==k]
        print(k,len(items),dict(Counter(r["trial"] for r in items)),round(sum(r["total_s"] for r in items),1),
              max(r["peak_KiB"] for r in items),max(r.get("slot_wait_s") or 0 for r in items))
    if a.out:
        with a.out.open("x",encoding="utf-8") as stream:
            json.dump(report, stream, sort_keys=True, indent=1, allow_nan=False)
            stream.write("\n")
