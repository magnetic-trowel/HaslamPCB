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


def models(root):
    out = []
    for directory in ("common","retry","coach","revise","roles"):
        if directory=="roles":
            p = root/directory/"roles.json"
            events = read(p) if p.exists() else {}
        else:
            events = {p.parent.name:read(p) for p in (root/directory).glob("jobs/*/session.json")}
        for key,r in sorted(events.items()):
            usage = r.get("usage") or {}
            out.append(dict(key=key,kind=directory,summed_s=r.get("duration"),
                            input_tokens=usage.get("input_tokens"),
                            cached=usage.get("cached_input_tokens"),
                            output_tokens=usage.get("output_tokens"),
                            failed=bool("failed" in r or "failure" in r),
                            request_sha256=r.get("question",r.get("prompt")),response_sha256=r["response"]))
    return out


def trials(root):
    jobs = read(root/"common/inputs.json")
    out = []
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
        if plan and arm in ("capacity","independent","capacity2"):
            requested = read(folder/"request.json")
            if not requested.get("exit_capacity") or requested["requested"]!=read(folder.with_suffix(".json"))["requested"]:
                raise ValueError("missing exit-pressure request or changed poses")
            if decision.get("id")!=exits.get("independent" if arm=="independent" else "suggested"):
                raise ValueError("wrong exit option")
        model = read(root/"common/jobs"/case/"session.json")
        original = None
        if model.get("pose"):
            drawing = root/"common/jobs"/case/"pose.json"
            if digest(drawing)!=model["pose"]:
                raise ValueError("changed author response")
            original = read(drawing)["requested"]
        unchanged = decision["place"]==original if decision and original else None
        if arm=="raw" and unchanged is not True:
            raise ValueError("literal control changed the drawing")
        native = None
        if route:
            artwork = folder/("prewired.kicad_pcb" if "reservation" in r else "placed.kicad_pcb")
            if digest(artwork)!=digest(Path(route["input"])):
                raise ValueError("different native router input")
            native = digest(artwork)
        out.append(dict(case=case,slot=arm,route_input_sha256=native,unchanged=unchanged,trial=r["status"],attempted=r["attempted"],
                        charged_route="route" in r["stages"],shared_trial_sha256=r.get("shared_trial_sha256"),
                        shared_cpu_s=sum(r["stages"][k].get("user_s",0)+r["stages"][k].get("system_s",0)
                                         for k in r.get("shared_stages",[])),
                        pre_errors=sum(r.get("pre_errors",{}).values()) if "pre_errors" in r else None,
                        opens=r.get("opens"),errors=sum(r["errors"].values()) if "errors" in r else None,
                        **(dict(reservation_nets=r["reservation"]["nets"]) if "reservation" in r else {}),
                        **(dict(declined_reservation=True) if r.get("reservation_declined") else {}),
                        id=decision.get("id"),control=exits.get("control"),kind=decision.get("kind"),
                        alternatives=len(plan["alternatives"]) if plan else None,
                        hold=plan.get("reason") if not decision else None,
                        setup_s=r.get("plan_s"),total_s=r["total_s"],shared_s=r.get("shared_s",0.),
                        peak_KiB=r["peak_stage_rss_KiB"],
                        cpu_s=sum(s.get("user_s",0)+s.get("system_s",0) for s in r["stages"].values()),
                        cpu_incomplete=any("user_s" not in s or "system_s" not in s for s in r["stages"].values()),
                        timeouts=[k for k,s in r["stages"].items() if s.get("timeout")],
                        native_stop=report.get("autorouter_stop"),slot_gave_up=report.get("slot_gave_up"),
                        slot_wait_s=report.get("slot_wait_s"),
                        job_timeout_s=report.get("job_timeout_s"),router_s=route.get("router",{}).get("seconds"),
                        board_sha256=r.get("sha256"),pose_sha256=r.get("pose_sha256"),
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
    order = ("raw","fit","capacity","independent","retry","hybrid","capacity2")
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
