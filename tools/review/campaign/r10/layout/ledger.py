# SPDX-License-Identifier: GPL-3.0-or-later
"""Publish a path-free, pre-referee ledger for the frozen blank-board trial.

A comparison is a replay of offered opportunities. A physical slot is executed
once and may appear in multiple comparisons. Second sketches share the first
literal trial's native feedback, including any failed placement attempt.
"""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
import math
from pathlib import Path
import random
import re
from statistics import median


SLOTS = ("raw", "fit", "aligned", "guided", "auto", "retry", "refit")
SECOND = {"retry": "raw", "refit": "fit"}
STAGES = {"place", "layout", "stage", "preflight", "route", "refill", "drc", "measure"}
PCB = ".kicad_pcb"
COUNTS = ("sessions", "input_tokens", "cached_input_tokens", "output_tokens",
          "reasoning_output_tokens", "cache_write_input_tokens", "seconds")


def check(ok, message):
    if not ok:
        raise ValueError(message)


def read(path):
    def unique(pairs):
        check(len(pairs)==len(dict(pairs)), "duplicate JSON key")
        return dict(pairs)
    return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def digest(value):
    check(isinstance(value,str) and re.fullmatch("[a-f0-9]{64}",value), "invalid digest")
    return value


def number(x, *, integer=False):
    check(type(x) in ((int,) if integer else (float,int)) and math.isfinite(x) and x>=0,
          "invalid timing or count")
    return x


def card(duration, usage):
    check(isinstance(usage,dict), "missing model token usage")
    row = dict(sessions=1, seconds=number(duration))
    for k in COUNTS[1:-1]:
        row[k] = number(usage[k] if k in ("input_tokens","cached_input_tokens","output_tokens")
                        else usage.get(k,0), integer=True)
    check(row["cached_input_tokens"]<=row["input_tokens"] and
          row["reasoning_output_tokens"]<=row["output_tokens"], "invalid token subsets")
    return row


def combine(cards):
    return {k:sum(row[k] for row in cards) for k in COUNTS}


def model_session(folder, meta):
    check(sha(folder/"problem.json")==meta["identity"], "changed schematic brief")
    data = read(folder/"session.json")
    pose = folder/"pose.json"
    check(sha(pose)==data["pose"] and "failed" not in data, "changed or missing model sketch")
    record = dict(**card(data["duration"],data["usage"]), pose_sha256=data["pose"],
                  session_sha256=sha(folder/"session.json"))
    return record, read(pose)["requested"]


def files(path):
    return {s:sha(path.with_suffix(s)) for s in (PCB,".kicad_pro",".kicad_dru")
            if path.with_suffix(s).is_file()}


def native(path):
    d = read(path)
    errors = Counter(r["type"] for r in d["violations"] if r["severity"]=="error")
    check(all(re.fullmatch("[a-zA-Z0-9_-]+",s) for s in errors), "unexpected DRC code")
    return dict(errors=dict(errors),opens=len(d["unconnected_items"]))


def timing(stages, *, allowed=STAGES):
    check(stages.keys()<=allowed, "unknown timing stage")
    clean = {}
    for name,row in stages.items():
        clean[name] = dict(wall_s=number(row["wall_s"]),
                           cpu_s=number(row["user_s"])+number(row["system_s"]),
                           peak_rss_KiB=number(row["peak_rss_KiB"],integer=True))
    return clean


def cost(rows, measured=()):
    """Combine distinct source slots. Count the meter only where the policy uses it."""
    trial = cpu = meter = 0.
    peak = 0
    for slot,row in rows.items():
        trial += row["trial_s"]
        for name,st in row["stages"].items():
            if name=="measure" and slot not in measured:
                meter += st["wall_s"]
                continue
            cpu += st["cpu_s"]
            peak = max(peak,st["peak_rss_KiB"])
    return dict(wall_s=trial-meter,cpu_s=cpu,peak_rss_KiB=peak,excluded_measure_s=meter)


def slot(folder, name, meta, requested, parameters, *, allowed=STAGES, allow_shared=False):
    result = folder/"result.json"
    r = read(result)
    check((r["name"],r["seed"],r["arm"],r["start_sha256"]) ==
          (meta["board"],meta["seed"],SECOND.get(name,name),meta["pcb"]), "wrong slot identity")
    check((r["budget_s"],r["rounds"],r["pitch"]) ==
          (parameters["time_s"],parameters["rounds"],parameters["pitch_mm"])
          and "alias_of" not in r, "different routing allowance or slot replay")
    source = files(folder/("start"+PCB))
    check(r["source_intact"] and source==r["source_files"] and source[PCB]==meta["pcb"]
          and source==files(Path(meta["data"])/("start"+PCB)), "changed starting project")
    if name in ("raw","retry"):
        check(read(folder/"decision.json")["place"]==requested, "literal sketch mismatch")
    else:
        q = read(folder/"request.json")
        check(q["requested"]==requested and q["seed"]==meta["seed"], "wrong proposal input")
    check(type(r["attempted"]) is bool, "missing routing attempt marker")
    # A frozen bridge alias does not execute another route. It still
    # represents one logical offer and pays for every shared stage.
    # Only the public ledger permits aliases and validates the peer files.
    shared = "shared_trial_sha256" in r
    check(not shared or (allow_shared and not r["attempted"]), "unexpected shared route")
    attempted = r["attempted"] or (shared and "route" in r["shared_stages"])
    status = r["status"]
    ok = status in ("measured","unresolved")
    check(ok or status in ("DRC","placement DRC","no candidate","failed"), "unknown outcome")
    stages = timing(r["stages"],allowed=allowed)
    total = number(r["total_s"])
    check(total+1.e-6>=sum(s["wall_s"] for s in stages.values()), "stage duration exceeds trial")
    row = dict(status=status,attempted=attempted,eligible=ok,trial_s=total,stages=stages,
               result_sha256=sha(result),review_inputs_sha256=digest(r["review_inputs_sha256"]))
    if "pre_errors" in r:
        row["placement"] = native(folder/"preflight.json")
        check(row["placement"]==dict(errors=r["pre_errors"],opens=r["pre_opens"]),
              "placement check changed")
    if status=="placement DRC":
        check(row["placement"]["errors"] and not attempted, "placement rejection mismatch")
    if status=="no candidate":
        check(not attempted, "routed a missing placement")
    if status=="failed":
        phase = r.get("failed_stage","unclassified")
        row["failed_stage"] = phase if phase in allowed else "unclassified"
    if ok or status=="DRC":
        gate = row["native"] = native(folder/"drc.json")
        check(attempted and "route" in stages and not row["placement"]["errors"]
              and gate==dict(errors=r["errors"],opens=r["opens"])
              and ok==(not gate["errors"] and gate["opens"]==0), "native result mismatch")
        row["files"] = files(folder/("board"+PCB))
        check(row["files"]=={**source,PCB:r["sha256"]}, "saved board or project changed")
    if ok:
        check("measure" in stages and (status=="unresolved")==bool(r["issues"]),
              "missing or inconsistent measurement")
        row["has_probe"] = "probe_W" in r.get("samples",{})
        # Count affected boards, not occurrences of multiple checks on one board.
        row["incomplete"] = sorted({"magnetic_pair_budget" if "magnetic pair budget" in issue
                                    else "sense_or_polarity" if "unresolved sense measurement" in issue
                                    else "other" for issue in r["issues"]})
    return row


def load_cases(origin, retry, first, second):
    lock = read(origin/"frozen.json")
    trials = lock["trials"]
    params = lock["parameters"]
    check(params["finish"] is False and params["reuse"] is False and
          all(number(params[n])>0 for n in ("time_s","rounds","pitch_mm")), "unexpected trial policy")
    check(set(trials)=={"native","judge","fitted","aligned","guided","auto"} and
          set().union(*(set(v[1]) for v in trials.values()))==set(SLOTS) and
          all(type(a) is bool and len(s)==len(set(s)) for a,s in trials.values()),
          "incomplete frozen trial definition")
    inputs,again = read(origin/"inputs.json"),read(retry/"inputs.json")
    expected = [(b,seed) for b,c in lock["cases"].items() for seed in c["seeds"]]
    check(expected and len(set(expected))==len(expected)==len(inputs) and
          inputs.keys()==again.keys(), "missing or duplicate starts")
    cases = {}
    paths = {}
    for board,seed in sorted(expected):
        check(re.fullmatch("[a-z0-9]+",board) and type(seed) is int and seed>=0,
              "invalid public board label or seed")
        key = f"{board}-{seed}"
        check(key in inputs, "unexpected trial label")
        meta = inputs[key]
        check((meta["board"],meta["seed"])==(board,seed) and
              meta["pcb"]==lock["cases"][board]["files"]["start"+PCB] and
              all(again[key].get(k)==v for k,v in meta.items()), "mismatched retry identity")
        start,pose = model_session(origin/"jobs"/key,meta)
        retry_dir = retry/"jobs"/key
        repeat,second_pose = model_session(retry_dir,again[key])
        previous = retry_dir/"previous.json"
        check(sha(previous)==again[key]["previous"] and read(previous)["requested"]==pose,
              "different raw feedback parent")
        rows = {}
        for name in SLOTS:
            folder = (second if name in SECOND else first)/key/SECOND.get(name,name)
            paths[key,name] = (folder/("board"+PCB)).resolve()
            given = {} if name=="auto" else second_pose if name in SECOND else pose
            rows[name] = slot(folder,name,meta,given,params)
        check(len({r["review_inputs_sha256"] for r in rows.values()})==1,
              "different electrical contracts within a start")
        raw = rows["raw"]
        info = read(previous)["native"]
        gate = raw["native"] if "native" in raw else raw["placement"]
        check(info["after_routing"]==("native" in raw) and
              info["opens"]==(gate["opens"] if "native" in raw else None) and
              info["errors"]==sum(gate["errors"].values())+int(info["opens"] or 0),
              "retry diagnostics do not match first literal trial")
        cases[key] = dict(board=board,seed=seed,pcb_sha256=meta["pcb"],sketch=start,
                          retry_sketch=repeat,slots=rows,arms={})
    return cases,paths,inputs,lock


def policy(case, assisted, offered, choice, ballot):
    """Charge a literal trial as a prerequisite even when its board is not offered."""
    needs_retry = bool(SECOND.keys() & set(offered))
    prerequisites = ["raw"] if needs_retry and "raw" not in offered else []
    slots = {n:case["slots"][n] for n in [*offered,*prerequisites]}
    seeds = [] if offered==["auto"] else [case["sketch"]]
    if needs_retry:
        seeds.append(case["retry_sketch"])
    model = combine([*seeds,ballot])
    workflow = cost(slots,offered if assisted else ())
    laboratory = cost(slots,slots)
    overhead = cost({n:slots[n] for n in prerequisites})
    feedback = cost({"raw":slots["raw"]}) if needs_retry else cost({})
    return dict(offered=offered,estimated_menu=assisted,choice=choice,
                eligible=sum(slots[n]["eligible"] for n in offered),
                sketch_cost=combine(seeds),selector_cost=ballot,model=model,
                retry_feedback=feedback,additional_slots=prerequisites,additional_cost=overhead,
                workflow=workflow,instrumented=laboratory,
                total_s=model["seconds"]+workflow["wall_s"],
                instrumented_total_s=model["seconds"]+laboratory["wall_s"])


def ballot_cost(folder,job,row,note):
    options=row["options"]
    if len(options)<2:
        expected = next((v["strategy"] for v in options.values()),None)
        check(note["choice"]==expected and not {"usage","seconds","answer"}.intersection(note)
              and "prompt" not in row, "unexpected selector on a singleton or empty menu")
        return combine([])
    digest(note["answer"])
    digest(row["prompt"])
    check((note.get("invalid_response") is True and note["choice"] is None) or
          (not note.get("invalid_response") and note["choice"] in {v["strategy"] for v in options.values()}),
          "unavailable or unaccounted selection")
    # The public ballot seal can outlive the private queue.
    q = folder/"queue"
    if q.is_dir():
        ans = q/(job+".1.json")
        check(sha(ans)==note["answer"] and sha(q/(job+".1.in"))==row["prompt"],
              "changed ballot prompt or answer")
        data = read(ans)
        check(data.get("duration")==note["seconds"] and data.get("usage")==note["usage"],
              "different ballot accounting")
    return card(note["seconds"],note["usage"])


def apply_ballots(folders, cases, paths, inputs, trials, combined=None, *, account=policy):
    seals = []
    submitted = []
    seen = set()
    for folder in folders:
        hashes = read(folder/"seal.json")
        seals.append(sha(folder/"seal.json"))
        for f in ("private.json","picks.json","audit.json","digests.json"):
            digest(hashes[f])
            if f!="digests.json" or (folder/f).exists():
                check(sha(folder/f)==hashes[f], "changed ballot file")
        jobs,picks,audit = (read(folder/f) for f in ("private.json","picks.json","audit.json"))
        submitted.extend(audit)
        labels,expected = set(),{}
        for job,row in jobs.items():
            board,seed,arm = row["board"],row["seed"],row["arm"]
            key=f"{board}-{seed}"
            label=f"{key}-{arm}"
            check(job=="rank-"+sha256((key+arm).encode()).hexdigest()[:16] and
                  key in cases and arm in trials and label in picks, "unknown or swapped ballot")
            check(label not in seen, "ballot label collision")
            seen.add(label)
            labels.add(label)
            assisted,offered=trials[arm]
            case=cases[key]
            check((board,seed)==(case["board"],case["seed"]) and row["stage"]=="layout"
                  and row["assisted"] is assisted and row["data"]==inputs[key]["data"],
                  "different ballot conditions")
            note=picks[label]
            eligible=sorted(n for n in offered if case["slots"][n]["eligible"])
            failures={n:case["slots"][n]["status"] for n in offered if n not in eligible}
            check(note["eligible"]==len(eligible) and row["failures"]==note["failures"]==failures,
                  "omitted or misreported opportunity")
            random.Random("blind10/"+key).shuffle(eligible)
            tiles={chr(65+i):n for i,n in enumerate(eligible)}
            check({k:d["strategy"] for k,d in row["options"].items()}==tiles,
                  "wrong randomized ballot labels")
            for tile,n in tiles.items():
                option=row["options"][tile]
                s=case["slots"][n]
                check(Path(option["file"]).resolve()==paths[key,n] and option["files"]==s["files"]
                      and option["measured"]==s["result_sha256"], "offer does not match trial")
                event={k:row[k] for k in ("board","seed","arm","stage","data","assisted")}
                expected[label,n]=dict(event,id=n,chosen=n==note["choice"],file=option["file"],
                                       pcb_sha256=s["files"][PCB],files=s["files"])
            ballot=ballot_cost(folder,job,row,note)
            case["arms"][arm]=account(case,assisted,offered,note["choice"],ballot)
        check(set(picks)==labels and len(audit)==len(expected), "incomplete ballot bundle")
        for event in audit:
            label=f'{event["board"]}-{event["seed"]}-{event["arm"]}'
            check(expected.pop((label,event["id"]),None)==event, "changed or duplicate audit selection")
    check(all(c["arms"].keys()==trials.keys() for c in cases.values()), "missing comparison arm")
    def canonical(rows):
        return sorted(json.dumps(r,sort_keys=True,allow_nan=False) for r in rows)
    if combined is not None:
        check(canonical(read(combined))==canonical(submitted), "different combined audit manifest")
    return sorted(seals)


def totals(rows):
    """Sum wall and CPU effort. Concurrent processes' peak allocations are not additive."""
    return dict(wall_s=math.fsum(r["wall_s"] for r in rows),
                cpu_s=math.fsum(r["cpu_s"] for r in rows),
                peak_rss_KiB=max((r["peak_rss_KiB"] for r in rows),default=0))


def yields(rows):
    gates = [r["native"] for r in rows if "native" in r]
    stages = sorted(set().union(*(r["stages"] for r in rows)))
    return dict(slots=len(rows),eligible=sum(r["eligible"] for r in rows),
                statuses=dict(Counter(r["status"] for r in rows)),
                with_dc_probe=sum(r.get("has_probe",False) for r in rows),
                incomplete_checks=dict(Counter(reason for r in rows for reason in r.get("incomplete",()))),
                placement_clear=sum("placement" in r and not r["placement"]["errors"] for r in rows),
                placement_errors=dict(sum((Counter(r["placement"]["errors"]) for r in rows
                                           if "placement" in r),Counter())),
                route_attempts=sum(r["attempted"] for r in rows),post_route_checks=len(gates),
                boards_with_opens=sum(g["opens"]>0 for g in gates),
                open_items=sum(g["opens"] for g in gates),
                boards_with_errors=sum(bool(g["errors"]) for g in gates),
                native_errors=dict(sum((Counter(g["errors"]) for g in gates),Counter())),
                failed_stages=dict(Counter(r["failed_stage"] for r in rows if "failed_stage" in r)),
                instrumented=totals([cost({"x":r},["x"]) for r in rows]),
                stages={k:totals([r["stages"][k] for r in rows if k in r["stages"]]) for k in stages})


def summary(cases, arm):
    rows = [c["arms"][arm] for c in cases]
    slots = [c["slots"][n] for c,r in zip(cases,rows) for n in r["offered"]]
    return dict(starts=len(rows),opportunities=yields(slots),eligible_starts=sum(bool(r["eligible"]) for r in rows),
                selected=sum(r["choice"] is not None for r in rows),
                invalid_votes=sum(r["choice"] is None and r["eligible"]>0 for r in rows),
                choices=dict(Counter(r["choice"] for r in rows if r["choice"] is not None)),
                sketch_cost=combine([r["sketch_cost"] for r in rows]),
                selector_cost=combine([r["selector_cost"] for r in rows]),
                model=combine([r["model"] for r in rows]),
                additional_slots=sum(len(r["additional_slots"]) for r in rows),
                additional_cost=totals([r["additional_cost"] for r in rows]),
                retry_feedback=totals([r["retry_feedback"] for r in rows]),
                workflow=totals([r["workflow"] for r in rows]),
                instrumented=totals([r["instrumented"] for r in rows]),
                excluded_measure_s=math.fsum(r["workflow"]["excluded_measure_s"] for r in rows),
                total_s=math.fsum(r["total_s"] for r in rows),
                median_s=median(r["total_s"] for r in rows),
                instrumented_total_s=math.fsum(r["instrumented_total_s"] for r in rows))


def build(origin,retry,first,second,ballots,*,audit=None):
    cases,paths,inputs,lock=load_cases(origin,retry,first,second)
    seals=apply_ballots(ballots,cases,paths,inputs,lock["trials"],audit)
    rows=list(cases.values())
    physical=[s for r in rows for s in r["slots"].values()]
    model=combine([s for r in rows for s in (r["sketch"],r["retry_sketch"])]
                  +[a["selector_cost"] for r in rows for a in r["arms"].values()])
    return dict(schema="haslam.layout.ledger/1",frozen_sha256=sha(origin/"frozen.json"),
                ballot_sha256=seals,audit_sha256=sha(audit) if audit is not None else None,
                parameters={k:lock["parameters"][k] for k in ("time_s","rounds","pitch_mm","finish","reuse")},
                wheel_sha256=digest(lock["wheel"]),
                basis=[
                    "Native pre-referee results. Eligibility requires zero post-route errors and opens.",
                    "Offer slots include failed placements and unresolved physics. Populated groups share trials.",
                    "Serial time sums logged sessions and local trial durations. Queue delays and external checks are excluded.",
                    "Workflow includes a separate literal first trial for retry diagnostics when not already offered.",
                    "The native and judge menus omit the offline meter. The meter on a feedback-only slot is always excluded.",
                    "Instrumented totals include all offline measurements. The same solver budgets allow unequal elapsed times.",
                    "CPU and largest-process resident high-water marks cover timed subprocess stages only.",
                    "Cached input and reasoning output counts are subsets of input and output tokens.",
                    "Unique costs count each physical slot and session once. Arm summaries must not be added together."],
                unique=dict(physical=yields(physical),model=model,
                            instrumented_total_s=math.fsum(r["trial_s"] for r in physical)+model["seconds"]),
                slots={k:yields([r["slots"][k] for r in rows]) for k in SLOTS},
                arms={k:summary(rows,k) for k in lock["trials"]},cases=rows)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("origin","retry","first","second","out"):
        p.add_argument(name,type=Path)
    p.add_argument("ballot_dir",nargs="+",type=Path)
    p.add_argument("--audit",type=Path, help="match every offer and selection to the referee list")
    a=p.parse_args()
    data=build(a.origin,a.retry,a.first,a.second,a.ballot_dir,audit=a.audit)
    text=json.dumps(data,sort_keys=True,allow_nan=False,indent=2)
    with a.out.open("x",encoding="utf-8") as f:
        f.write(text+"\n")
    print(len(data["cases"]),data["unique"]["physical"]["slots"],sha(a.out))


if __name__=="__main__":
    main()
