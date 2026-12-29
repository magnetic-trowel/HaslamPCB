# SPDX-License-Identifier: GPL-3.0-or-later
"""Audit direct CAD attempts, end-to-end costs and pre-referee pass rates."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean, median
import math

from cost10 import cost, stages
from drawvote10 import make
from experiment9 import files, read, save, sha, PCB


def check(d, **expected):
    if any(d.get(k) != v for k,v in expected.items()):
        raise ValueError("drawing lineage, option set, or measurement changed")


def one(root, source, key, item):
    directory = Path(str(source).format(key=key))
    trial = read(directory/"result.json")
    check(trial, start_sha256=item["pcb"], source_intact=True, seed=item["seed"], name=item["board"])
    branch = directory.parent.name
    origin = branch.removesuffix("assisted").removesuffix("literal")
    job = root/origin/"jobs"/key
    prev = read(root/origin/"inputs.json")[key]
    check(prev, identity=item["identity"], pcb=item["pcb"], data=item["data"], seed=item["seed"])
    session = read(job/"session.json")
    if (sha(job/"problem.json") != item["identity"] or
            ("drawing" in session and sha(job/"drawing.json") != session["drawing"]) or
            (prev.get("previous") and sha(job/"previous.json") != prev["previous"])):
        raise ValueError("input or drawing changed")
    good = trial["status"] == "native"
    compiled = trial["status"] in ("native","DRC")
    if compiled:
        check(trial, sha256=sha(directory/PCB), compiled=sha(directory/"geometry.json"))
        if good != (trial["errors"] == {} and trial["opens"] == 0):
            raise ValueError("qualification mismatch")
    times = stages(directory)
    if compiled and not {"refill","drc"} <= set(times):
        raise ValueError("incomplete native timings")
    local = []
    for name, row in trial.get("stages",{}).items():
        local.append(dict(task=name,wall_s=row["wall_s"],cpu_s=row["user_s"]+row["system_s"],
                          max_rss_KiB=row["peak_rss_KiB"]))
    times = [*times.values(),*local]
    if not (trial["total_s"] >= 0 and math.isfinite(trial["total_s"])):
        raise ValueError("invalid trial duration")
    return session, times, dict(status=trial["status"], opens=trial.get("opens"),
        errors=trial.get("errors"), option=trial.get("option"), pass_native=good,
        total_s=trial["total_s"], review_s=sum(x["wall_s"] for x in local),
        file=str(directory/PCB), answer=session["answer"])


def ledger(root, spool):
    for f,d in read(spool/"seal.json").items():
        if sha(spool/f) != d:
            raise ValueError("decision changed")
    inputs = read(root/"first"/"inputs.json")
    picks = read(spool/"picks.json")
    receipts = {(f'{e["board"]}-{e["seed"]}-{e["arm"]}',e["id"]):e for e in read(spool/"audit.json")}
    entries, rows, summary = defaultdict(dict),defaultdict(list),{}
    for group in make(root):
        name = group["arm"]
        for key,item in inputs.items():
            label = key+"-"+name
            sessions, timing, attempts = [],[],[]
            pick = picks.pop(label)
            choice = pick["choice"]
            options = set()
            for n,source in group["alternatives"].items():
                session, times, result = one(root,source,key,item)
                if result["pass_native"]:
                    event = receipts.pop((label,n))
                    check(event, file=result["file"], files=files(Path(result["file"])),
                          chosen=choice==n, pcb_sha256=sha(Path(result["file"])))
                    options.add(n)
                else:
                    check(pick["failures"], **{n:result["status"]})
                del result["file"]
                attempts.append(result)
                timing.extend(times)
                sessions.append(session)
            if (pick["eligible"]!=len(options) or (choice is not None and choice not in options)
                    or (len(options)>1)!=("answer" in pick)):
                raise ValueError("inconsistent decision cost")
            if "answer" in pick:
                sessions.append(pick)
            row = cost(sessions,timing)
            row.update(local_s=sum(r["total_s"] for r in attempts),
                       review_s=sum(r["review_s"] for r in attempts))
            # Measured trial wall time includes parsing, file work and subprocesses.
            row["serial_s"] = row["model_s"] + row["local_s"]
            entries[key][name] = dict(cost=row, choice=choice, attempts=attempts)
            rows[name].append(row)
        a = [v[name] for v in entries.values()]
        summary[name] = dict(n=len(a), selected=sum(r["choice"] is not None for r in a),
            prefix_clean=[sum(any(t["pass_native"] for t in r["attempts"][:i]) for r in a)
                          for i in range(1,len(group["alternatives"])+1)],
            attempts=dict(Counter(t["status"] for r in a for t in r["attempts"])),
            cost={k:dict(mean=mean(v), median=median(v), max=max(v), sum=sum(v))
                  for k in rows[name][0] for v in [[r[k] for r in rows[name]]]})
    if receipts or picks:
        raise ValueError("unaccounted decision or offered board")
    return dict(cases=entries, summary=summary, audit_sha256=sha(spool/"audit.json"),
        coverage="Native only before independent assembly and physics gates. Serial wall includes model, "
                 "measured drawing trials and chooser. First session charged to both. Excludes queueing, "
                 "prompt construction, referee and offline setup. CPU and largest RSS from timed child "
                 "processes only. Cached tokens included in input. Reasoning included in output.")


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    for name in ("root","spool","out"):
        p.add_argument(name,type=Path)
    a = p.parse_args()
    result = ledger(a.root,a.spool)
    save(a.out,result)
    for name,v in result["summary"].items():
        c = v["cost"]
        print(name, v["prefix_clean"], v["selected"], v["attempts"],
              round(c["serial_s"]["mean"],1), round(c["total_tokens"]["mean"]),
              round(c["peak_stage_MiB"]["max"]))
