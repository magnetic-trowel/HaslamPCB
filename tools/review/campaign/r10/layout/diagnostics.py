# SPDX-License-Identifier: GPL-3.0-or-later
"""Pre-route diagnostics and a separate, post-lock independent-solver audit.

The first operation sees the blank input, model pose, constraints and proposal
only. Never pass routed geometry or reference layouts as placement inputs.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from copy import deepcopy
from hashlib import sha256
import itertools
import json
import math
from pathlib import Path
import re
from time import perf_counter


def read(p):
    return json.loads(p.read_bytes())


def digest(p):
    return sha256(p.read_bytes()).hexdigest()


def direction(a,b):
    if a is None or b is None or math.isclose(a,b,rel_tol=1.e-12,abs_tol=1.e-12):
        return 0
    return 1 if a>b else -1


def signals(plan):
    options = plan["alternatives"]
    values = {}
    for arm in ("fit","aligned","guided"):
        row = next((r for r in options if arm=="fit" or arm==r["kind"] or arm in r.get("also",())),None)
        if row is not None:
            e = row["estimates"]
            values[arm] = dict(id=row["id"],direct=e["weighted_feed_mm"],tree=e.get("trace_tree_A2_squares"))
    pairs = {}
    for a,b in itertools.combinations(values,2):
        d,t = (direction(values[a][m],values[b][m]) for m in ("direct","tree"))
        pairs[a+"|"+b] = dict(direct=d,tree=t,both=d if d==t else 0)
    return dict(values=values,paired=pairs)


def stress(snapshot, spec, plan, settings):
    """Apply the same synthetic perturbations everywhere. These are not known user needs."""
    from haslam.review.intent import inspect, placement_checker, screen_placement
    from haslam.review.layout_search import propose
    from haslam.review.settle import _shape

    if settings.get("intent"):
        raise ValueError("synthetic mechanical controls need trials without prior role constraints")
    moving = [f for f in snapshot.board.footprints if f.ref in spec["requested"]]
    held = [f for f in snapshot.board.footprints if f.ref in spec["fixed"]]
    if not moving or not held or not plan["alternatives"]:
        return {}
    primary = max(moving,key=lambda f:(len(f.pads),f.ref))
    other = min(moving,key=lambda f:(len(f.pads),f.ref))
    target = spec["requested"][primary.ref]
    evidence = dict(source="synthetic mechanical perturbation", confidence="declared")
    orientation = {primary.ref:dict(side=primary.side,angle_deg=(target[2]+90)%360,**evidence)}
    x,y,a = plan["alternatives"][0]["place"].get(other.ref,(other.x,other.y,other.rot))
    u,v,r,b = _shape(other,a,snapshot.board)[1]
    ring = [[x+p,y+q] for p,q in ((u,v),(r,v),(r,b),(u,b))]
    access = [dict(ref=min(f.ref for f in held),kind="antenna",side=other.side,ring=ring,**evidence)]
    tests = dict(angle=dict(orientation=orientation),area=dict(access=access),
                 both=dict(orientation=orientation,access=access))
    rows = {}
    for mode,controls in tests.items():
        inspect(snapshot,controls)
        prior = deepcopy(plan)
        screen_placement(snapshot,controls,prior)
        start = perf_counter()
        new = propose(snapshot,spec,**dict(settings,intent=controls))
        elapsed = perf_counter()-start
        checker = placement_checker(snapshot,controls)
        for row in new["alternatives"]:
            for f in snapshot.board.footprints:
                pose = row["place"].get(f.ref,(f.x,f.y,f.rot))
                if checker(f.ref,tuple(pose)):
                    raise ValueError("returned pose failed the declared region check")
        rows[mode] = dict(postfilter=len(prior["alternatives"]),integrated=len(new["alternatives"]),
                          solver_s=elapsed)
    return rows


def predict(inputs, panel, *, mechanical=False):
    from haslam.review.dc import Snapshot
    from haslam.review.layout_search import propose

    cases = {}
    for key,meta in sorted(read(inputs).items()):
        if not re.fullmatch("[A-Za-z0-9_-]+",key):
            raise ValueError("invalid case key")
        folder = panel/key/"guided"
        original = read(folder/"layout.json")
        s = Snapshot(folder/"start.kicad_pcb")
        if not (original["board_sha256"]==s.saved.board_sha256==meta["pcb"]):
            raise ValueError("blank board changed")
        setup = dict(original["inputs"])
        spec = setup.pop("spec")
        if spec["seed"]!=meta["seed"]:
            raise ValueError("different starting seed")
        start = perf_counter()
        plan = propose(s,spec,**setup)
        elapsed = perf_counter()-start
        if ([r["id"] for r in plan["alternatives"]]!=
                [r["id"] for r in original["placement"]["alternatives"]]):
            raise ValueError("generation changed, do not attribute outcomes to different poses")
        evidence = stress(s,spec,plan,setup) if mechanical else {}
        cases[key] = dict(board=meta["board"],seed=meta["seed"],proposal=digest(folder/"layout.json"),
                          solver_s=elapsed,mechanical=evidence,**signals(plan))
    return dict(schema="haslam.layout.predict/1",inputs_sha256=digest(inputs),predictions=cases)


def compare(x,y):
    """Require separated intervals in every matched contact/grid variant."""
    if not x or x.keys()!=y.keys():
        return "unavailable"
    if all(x[k]["high"]<y[k]["low"] for k in x):
        return "lower"
    if all(x[k]["low"]>y[k]["high"] for k in x):
        return "higher"
    return "overlap"


def audit(predictions, scores):
    """Direction and post-lock counterfactuals, not an alternative official vote."""
    panel = read(predictions)["predictions"]
    by_key = {(p["board"],p["seed"]):k for k,p in panel.items()}
    if len(by_key)!=len(panel):
        raise ValueError("duplicate fixture and seed")
    records,picks = {},{}
    for r in read(scores)["candidates"]:
        if r["arm"] not in ("aligned","guided"):
            continue
        case = by_key[r["board"],r["seed"]]
        if not r["strict"]:
            continue
        key = case,r["id"]
        if r["id"] not in panel[case]["values"]:
            raise ValueError("scored a missing proposal")
        record = r["submitted_sha256"],r["axes"]
        if records.setdefault(key,record)!=record:
            raise ValueError("shared proposal has inconsistent evidence")
        if r["chosen"]:
            if (case,r["arm"]) in picks:
                raise ValueError("duplicate selected proposal")
            picks[case,r["arm"]] = r["id"]

    def vote(case,a,b,axis):
        if (case,a) not in records or (case,b) not in records:
            return "not_qualified"
        if a==b:
            return "retained"
        return compare(*(records[case,n][1].get(axis,{}) for n in (a,b)))

    direction_counts = defaultdict(lambda:defaultdict(Counter))
    changes = defaultdict(lambda:defaultdict(Counter))
    trials = []
    for case,p in panel.items():
        for pair,methods in p["paired"].items():
            a,b = pair.split("|")
            for axis in ("dc_W","max_drop_V"):
                actual = vote(case,a,b,axis)
                observed = {"lower":-1,"higher":1}.get(actual)
                for method,v in methods.items():
                    label = (actual if observed is None else "abstain" if v==0 else
                             "agree" if v==observed else "disagree")
                    direction_counts[axis][method][label] += 1
        for arm in ("aligned","guided"):
            available = [n for n in ("fit",arm) if n in p["values"]]
            chosen = picks.get((case,arm))
            if len(available)!=2 or not chosen or not all(p["values"][k]["tree"] is not None for k in available):
                trials.append(dict(case=case,arm=arm,status="incomplete"))
                continue
            forecast = min(available,key=lambda n:p["values"][n]["tree"])
            eligible = [n for n in available if (case,n) in records]
            if chosen not in eligible:
                raise ValueError("selected proposal does not match this menu")
            proposed = min(eligible,key=lambda n:p["values"][n]["tree"])
            axes = records[case,chosen][1].keys() | records[case,proposed][1].keys()
            results = {k:vote(case,proposed,chosen,k) for k in sorted(axes)}
            for axis,outcome in results.items():
                changes[arm][axis.split("/")[0]][outcome] += 1
            trials.append(dict(case=case,arm=arm,status="compared",actual=chosen,
                               before_routing=forecast,qualified=forecast in eligible,
                               after_gates=proposed,comparisons=results))
    return dict(schema="haslam.layout.diagnostic/1",predictions_sha256=digest(predictions),
                scores_sha256=digest(scores),directions=direction_counts,
                alternative_minus_ballot=changes,trials=trials,
                scope="Diagnostic replay only. Lower means numerically lower on a measured axis. "
                      "Some axes may be signed and one board can supply multiple loops or observations. "
                      "Shared placements and pairwise comparisons are not independent samples.")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("mode",choices=("predict","audit"))
    ap.add_argument("first",type=Path,help="input manifest for predict, frozen predictions for audit")
    ap.add_argument("second",type=Path,help="panel directory for predict, referee scores.json for audit")
    ap.add_argument("output",type=Path)
    ap.add_argument("--mechanical",action="store_true",help="also exercise synthetic interface constraints")
    args = ap.parse_args()
    if args.mechanical and args.mode!="predict":
        ap.error("use --mechanical with predict")
    result = (predict(args.first,args.second,mechanical=args.mechanical)
              if args.mode=="predict" else audit(args.first,args.second))
    with args.output.open("x",encoding="utf-8") as stream:
        json.dump(result,stream,sort_keys=True,allow_nan=False,indent=2)
    print(digest(args.output))


if __name__=="__main__":
    main()
