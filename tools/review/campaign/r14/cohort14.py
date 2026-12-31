# SPDX-License-Identifier: GPL-3.0-or-later
"""Start- and circuit-level comparisons, plus prespecified opportunity ties.

Read primary native gates and independent timed receipts. Don't infer
success from a tool exit code or silently credit the saved orphan.
"""
from argparse import ArgumentParser
from collections import Counter
import csv
import json
from pathlib import Path

from compare14 import PRIMARY, SMALL, LARGE, SEEDS
from edits14 import write


def bind(gates, trials):
    initial = {}
    expected = {(f"{b}-{s}", a) for b in SMALL|LARGE for s in SEEDS
                for pair in PRIMARY.values() for a in pair}
    for g in gates:
        key = f'{g["board"]}-{g["seed"]}', g["arm"]
        if key in initial or g["group"] != "primary" or key not in expected:
            raise ValueError("wrong slot")
        initial[key] = g
    result = {}
    for session in trials:
        key = session["case"],session["slot"]
        g = initial.pop(key)
        passed = g["strict"] == "True"
        filed = g["submission"] == "submitted"
        if (filed != bool(session["board_sha256"]) or
                (g["sha256"] or None) != (session["board_sha256"] or None)):
            raise ValueError("unmatched hashes")
        if filed:
            inputs = ["original_errors", "original_opens", "refill_errors", "refill_opens"]
            if int(g["original_opens"]) != session["opens"]:
                raise ValueError("different native findings")
            if passed and (any(int(g[k]) for k in inputs) or g["issues"]
                           or g["mechanical"] != "True" or g["changed_fill"] != "False"):
                raise ValueError("unqualified survivor")
            state = ("strict" if passed else "open" if int(g["original_opens"]) else
                     "native DRC" if int(g["original_errors"]) else "other gate")
        elif passed:
            raise ValueError("unsubmitted success")
        else:
            state = session["trial"]
        result[key] = dict(case=key[0], board=g["board"], seed=g["seed"], arm=key[1],
                           state=state, strict=passed, artifact=g["sha256"],
                           kind=session["kind"], timed=session["native_stop"]=="TIMED_OUT")
    if initial or set(result)!=expected:
        raise ValueError("missing timed evidence")
    return result


def contrast(x,y):
    return ("both" if y else "left only") if x else ("right only" if y else "neither")


def details(data):
    for method in ("R13","R14"):
        for board in sorted(SMALL|LARGE):
            for s in SEEDS:
                k = f"{board}-{s}"
                a, b = (data[k, PRIMARY[m][0]] for m in (method,"Astra"))
                yield dict(board=board, seed=s, method=method,
                           selection=a["kind"], from_state=b["state"], to_state=a["state"],
                           same_file=bool(a["artifact"]) and a["artifact"]==b["artifact"])


def contrast_rows(data):
    for left, right in [("R14","Astra"), ("R14","R13"), ("R13","Astra")]:
        for trial in ("first","revision","either","either_without_stop"):
            groups = []
            for b in sorted(SMALL|LARGE):
                results = []
                for s in SEEDS:
                    def valid(method):
                        seq = [data[f"{b}-{s}", a] for a in PRIMARY[method]]
                        if trial in ("first","revision"):
                            seq = [seq[int(trial=="revision")]]
                        return any(r["strict"] and (trial!="either_without_stop" or not r["timed"])
                                   for r in seq)
                    results.append(contrast(valid(left),valid(right)))
                c=Counter(results)
                groups.append((b,c,c["left only"]-c["right only"]))
            for label,subset in [("simple",SMALL), ("complex",LARGE), ("all",SMALL|LARGE)]:
                chosen = [(c,v) for b,c,v in groups if b in subset]
                counts = sum((c for c,v in chosen), Counter())
                diff = sum(v for c,v in chosen)
                if sum(counts.values())!=len(subset)*len(SEEDS):
                    raise ValueError("dropped paired trials")
                without = [(diff-v)/((len(subset)-1)*len(SEEDS)) for c,v in chosen]
                yield dict(scope=label, trial=trial, left=left, right=right, boards=len(subset),
                           both=counts["both"], neither=counts["neither"],
                           left_only=counts["left only"], right_only=counts["right only"],
                           circuit_wins=sum(v>0 for c,v in chosen),
                           circuit_ties=sum(v==0 for c,v in chosen),
                           circuit_losses=sum(v<0 for c,v in chosen),
                           difference_points=100*diff/sum(counts.values()),
                           leave_one_out_low_points=100*min(without),
                           leave_one_out_high_points=100*max(without))


def main(inputs, gates, out):
    with gates.open(newline="") as f:
        rows = bind(csv.DictReader(f),json.loads(inputs.read_text())["trials"])
    out.mkdir(exist_ok=False)
    write(out/"individual.csv", list(rows.values()))
    write(out/"first-choice.csv", list(details(rows)))
    write(out/"paired.csv", list(contrast_rows(rows)))


if __name__=="__main__":
    p=ArgumentParser()
    p.add_argument("inputs",type=Path)
    p.add_argument("gates",type=Path)
    p.add_argument("out",type=Path)
    main(**vars(p.parse_args()))
