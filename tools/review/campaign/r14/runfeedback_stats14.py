# SPDX-License-Identifier: GPL-3.0-or-later
"""Summarize attempts and native gates using the frozen feedback design."""
import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path

ARMS = ("base1","base2","hint1","hint2")


def read(p):
    return json.loads(p.read_bytes())


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def observations(runner,work,gates):
    plan = read(work/"schedule.json")
    if sha(work/"schedule.json")!="a2f777df26cd5611327f5394f4b12cd6d6791ea4b97508002899e9a6590e2189":
        raise ValueError("schedule changed")
    sessions = {(s["case"],s["arm"]):s for s in read(work/"sessions.json")}
    out = []
    for case in sorted(plan["parity"]):
        prior = runner/"runs"/case/"capacity"
        first = read(prior/"result.json")
        if sha(prior/"board.kicad_pcb")!=plan["parity"][case]["board"]:
            raise ValueError("unbound control")
        for arm in ("capacity",*ARMS):
            p = prior if arm=="capacity" else work/"native"/arm/"runs"/case/"capacity2"
            if not (p/"result.json").exists():
                raise ValueError("incomplete opportunity")
            r = read(p/"result.json")
            if (not r["source_intact"] or any(first[k]!=r[k] for k in
                ("seed","name","source_files","start_sha256","native_policy_sha256",
                 "budget_s","rounds","pitch","review_inputs_sha256","planner_sha256"))):
                raise ValueError("changed trial policy or materials")
            submitted = r.get("sha256")
            if submitted and sha(p/"board.kicad_pcb")!=submitted:
                raise ValueError("changed native file")
            strict = None
            if gates is not None:
                strict = False
                if submitted:
                    g = gates[case,arm]
                    if g["sha256"]!=submitted or g["strict"] not in ("True","False"):
                        raise ValueError("different gate submission")
                    strict = g["strict"]=="True"
            decision = read(p/"decision.json") if (p/"decision.json").exists() else {}
            forecast = decision.get("routing",{}).get("route_trials",{})
            stages = r["stages"]
            author = None
            if arm!="capacity":
                session = sessions[case,arm]
                src = work/"jobs"/session["slot"]
                if not session["failed"]:
                    proposed = read(src/"pose.json")["requested"]
                    if proposed!=read(p.with_suffix(".json"))["requested"]:
                        raise ValueError("drawing mismatch")
                    author = hashlib.sha256(json.dumps(proposed,sort_keys=True).encode()).hexdigest()
            report = {}
            route_input = None
            if (p/"route.json").exists():
                route = read(p/"route.json")
                report = route.get("router",{}).get("report") or {}
                staged = p/("prewired.kicad_pcb" if "reservation" in r else "placed.kicad_pcb")
                route_input = sha(staged)
                if route_input!=sha(Path(route["input"])):
                    raise ValueError("changed route input")
            out.append(dict(case=case,arm=arm,strict=strict,submitted=submitted,status=r["status"],
                            opens=r.get("opens"),errors=sum(r["errors"].values()) if "errors" in r else None,
                            failure=r.get("failure"),failed_stage=r.get("failed_stage"),
                            timeout=any(v.get("timeout") for v in stages.values()),
                            placed=r.get("pose_sha256"),author=author,wall_s=r["total_s"],
                            shared_s=r.get("shared_s",0),shared=r.get("shared_trial_sha256"),
                            peak_KiB=r.get("peak_stage_rss_KiB"),planner_s=r.get("plan_s"),
                            reservation="reservation" in r,route_input=route_input,
                            cpu_s=sum(v.get("user_s",0)+v.get("system_s",0) for v in stages.values()),
                            stop=report.get("autorouter_stop"),wait=report.get("slot_wait_s"),
                            trial=sha(p/"result.json"),chosen=decision.get("id"),
                            joined=forecast.get("joined"),branches=forecast.get("branches")))
    return out


def contrast(a,b):
    if a is None or b is None:
        return "unknown"
    return "gain" if b>a else "tie" if a==b else "loss"


def summary(rows):
    d = {(x["case"],x["arm"]):x for x in rows}
    cases = sorted({k for k,v in d})
    if len(cases)!=16 or len(d)!=80:
        raise ValueError("missing matched result")
    graded = all(t["strict"] is not None for t in rows)
    report = {}
    for name in ("base","hint"):
        group = [r for r in rows if r["arm"].startswith(name)]
        info = dict(status=dict(Counter(t["status"] for t in group)),
                    shared=sum(bool(t["shared"]) for t in group),
                    opens=sum(t["opens"] or 0 for t in group),
                    opens_missing=sum(t["opens"] is None for t in group),
                    native_stops=dict(Counter(t["stop"] or "missing" for t in group)),
                    peak_KiB=max(t["peak_KiB"] or 0 for t in group))
        for field in ("wall_s","shared_s","cpu_s","planner_s"):
            info[field] = round(sum(t[field] or 0 for t in group),2)
        for key in ("author","placed","submitted","opens","strict"):
            if key=="strict" and not graded:
                continue
            info[key+"_repeated"] = sum(d[k,name+"1"][key] is not None and
                                        d[k,name+"1"][key]==d[k,name+"2"][key] for k in cases)
        if graded:
            info["strict"] = sum(t["strict"] for t in group)
            info["rescues"] = sum(t["strict"] and not d[t["case"],"capacity"]["strict"] for t in group)
            info["retained"] = sum(t["strict"] or d[t["case"],"capacity"]["strict"] for t in group)
        report[name] = info
    for field in ("opens","strict"):
        if field=="strict" and not graded:
            continue
        pair,starts = Counter(),Counter()
        for k in cases:
            basal = [d[k,a][field] for a in ARMS[:2]]
            hint = [d[k,a][field] for a in ARMS[2:]]
            def compare(a,b):
                return contrast(b,a) if field=="opens" else contrast(a,b)
            pair.update(compare(a,b) for a in basal for b in hint)
            starts["unknown" if None in basal+hint else compare(sum(basal),sum(hint))] += 1
        report[field+"_cross"] = dict(pair)
        report[field+"_starts"] = dict(starts)
    return report


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("runner",type=Path)
    p.add_argument("work",type=Path)
    p.add_argument("--gates",type=Path,nargs="+")
    p.add_argument("--out",type=Path)
    args = p.parse_args()
    gates = None
    if args.gates:
        gates = {}
        for f in args.gates:
            with f.open(newline="") as stream:
                for g in csv.DictReader(stream):
                    index = g["board"]+"-"+str(g["seed"]),g["arm"]
                    if index in gates and any(gates[index][k]!=g[k] for k in ("sha256","strict")):
                        raise ValueError("inconsistent gates")
                    gates[index] = g
    rows = observations(args.runner,args.work,gates)
    report = summary(rows)
    print(json.dumps(report,sort_keys=True))
    if args.out:
        with args.out.open("x",encoding="utf-8") as stream:
            json.dump(dict(summary=report,rows=rows),stream,indent=1,allow_nan=False)
            stream.write("\n")
