# SPDX-License-Identifier: GPL-3.0-or-later
"""Audit paired native outcomes. No routing, external queries or physical scores."""
import argparse
from collections import Counter
from fractions import Fraction
from itertools import combinations
from pathlib import Path
import csv

from runstats14 import read, digest


def directional(pairs):
    records = Counter()
    for first,second in pairs:
        delta = second["opens"]-first["opens"]
        if not delta:
            records["equal_opens"] += 1
            continue
        records["different_opens"] += 1
        for measure in ("conflicts","unescaped","residual"):
            def value(row):
                trial = row["forecasts"]["route_trials"]
                if measure=="residual":
                    return Fraction(trial["branches"]-trial["joined"],trial["branches"])
                if measure=="unescaped":
                    return Fraction(trial["unescaped"],trial["pads"])
                return row["forecasts"]["exit_capacity"]["conflicts"]
            product = delta*(value(second)-value(first))
            records[measure+("_right" if product>0 else "_wrong" if product<0 else "_tied")] += 1
    return dict(records)


def main(work,grade):
    entries = read(work/"matched.json")["trials"]
    data = {(t["case"],t["slot"]):t for t in entries}
    cases = sorted({t["case"] for t in entries})
    with (grade/"gates.csv").open(newline="") as f:
        gates = {(r["board"]+"-"+r["seed"],r["arm"]):r for r in csv.DictReader(f)}
    for (case,arm),r in data.items():
        folder = work/"runs"/case/arm
        r["strict"] = False
        if r.get("board_sha256"):
            gate = gates[case,arm]
            if r["board_sha256"]!=gate["sha256"] or digest(folder/"board.kicad_pcb")!=gate["sha256"]:
                raise ValueError("wrong native file")
            r["strict"] = gate["strict"]=="True"
        if digest(folder/"result.json")!=r["result_sha256"]:
            raise ValueError("changed result")
        r["author"] = read(folder.with_suffix(".json"))["requested"]
        r["chosen"] = read(folder/"decision.json")["place"]
    for pair in (("raw","retry"),("fit","hybrid"),("capacity","capacity2")):
        for n in (1,2):
            rows = [t for t in entries if t["slot"] in pair[:n]]
            good = {t["case"] for t in rows if t["strict"]}
            good_no_timeout = {t["case"] for t in rows if t["strict"] and t["native_stop"]!="TIMED_OUT"}
            holds = [t for t in rows if t["case"] not in good]
            print(pair[n-1],len(good),len(good_no_timeout),dict(Counter(
                "opens" if t.get("opens") else t["trial"] for t in holds)))
    for a,b in (("fit","capacity"),("hybrid","capacity2")):
        stats = Counter()
        for case in cases:
            left,right = data[case,a],data[case,b]
            delta = right["opens"]-left["opens"]
            stats["less_opens" if delta<0 else "more_opens" if delta>0 else "same_opens"] += 1
            stats["same_author"] += left["author"]==right["author"]
            stats["same_pose"] += left["chosen"]==right["chosen"]
            stats["same_input"] += left["route_input_sha256"]==right["route_input_sha256"]
            stats["both_strict"] += left["strict"] and right["strict"]
            stats["left_only"] += left["strict"] and not right["strict"]
            stats["right_only"] += right["strict"] and not left["strict"]
            plan = read(work/"runs"/case/b/"plan.json")["exit_plan"]
            stats["chosen_control"] += right["id"]==plan["control"]
            stats["chosen_trial_choice"] += right["id"]==plan["trial_choice"]
            stats["ordered_first"] += right["id"]==plan["route_order"][0]
            if b=="capacity2":
                advice = read(work/"runs"/case/"capacity"/"plan.json")["exit_plan"]["advice"]
                examples = advice.get("example_poses",{})
                stats["example_poses"] += len(examples)
                stats["exact_adoptions"] += sum(right["author"].get(k)==v for k,v in examples.items())
                stats["full_alternative"] += right["id"]==advice["alternative"]
                stats["same_first_pose"] += data[case,"fit"]["chosen"]==data[case,"capacity"]["chosen"]
        print(a,b,dict(stats))
    revised = [(data[k,"capacity"],data[k,"capacity2"]) for k in cases]
    print("revision",directional(revised))
    print("within-board seeds",directional(
        (data[c,s],data[d,s]) for c,d in combinations(cases,2)
        if c.rsplit("-",1)[0]==d.rsplit("-",1)[0] for s in ("capacity","capacity2")))
    witness = Counter()
    for slot in ("capacity","capacity2"):
        for c in cases:
            t = data[c,slot]
            if t.get("reservation_nets"):
                continue
            ranks = t["order"]
            peers = {}
            for r in entries:
                if r["case"]==c and not r.get("reservation_nets") and r["id"] in ranks and r["id"]!=t["id"]:
                    peers[r["id"]] = r
            for i,p in peers.items():
                delta = (t["opens"]-p["opens"])*(ranks.index(t["id"])-ranks.index(i))
                witness["right" if delta>0 else "wrong" if delta<0 else "tie"] += 1
    print("alternative rank contrasts",dict(witness))


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work",type=Path)
    parser.add_argument("grade",type=Path)
    args = parser.parse_args()
    main(args.work,args.grade)
