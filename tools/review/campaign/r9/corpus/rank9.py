# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare the chosen R9 output with R8, unaided, retry and human references.

No outcome-based arm choice, inferred budget equivalence or cross-board power
averaging. Use alongside replay9.py. All file access is read-only except --out.
"""
from collections import Counter, defaultdict
import argparse
from math import fsum,isclose
from pathlib import Path
import json
from statistics import median

import replay9


METHODS = {"triangle":"triangle_W","fv":"fv_W","terminal":"prescribed_dc_W","drill_wall":"wall_W"}


def bind_integrity(audit,integrity):
    """Use identical physical trials as replicates only under an exact model contract.

    Keep raw audit data unchanged. Compare min/median/max over all measured copies
    of the same layout so insignificant summation order cannot create fake winners.
    """
    rows = {}
    copies = defaultdict(set)
    for key,record in audit["boards"].items():
        row = rows[key] = dict(record)
        test = integrity["boards"].get(key)
        if not test or not test.get("strict"):
            row["admissible"] = False
            continue
        replay9.require(test["submitted_sha256"] == row["pcb_sha256"],"physical receipt mismatch")
        if not row["admissible"]:
            continue
        shape = row["physical_digest"] = test["physical_digest"]
        copies[shape,row["contract"]].add(key)
    for group in copies.values():
        if len(group)<2:
            continue
        for label in ("axes","diagnostics"):
            values = [rows[key][label] for key in sorted(group)]
            replay9.require(all(set(v)==set(values[0]) for v in values),"different alias observables")
            aggregate = {name:[min(v[name][0] for v in values),
                               median(v[name][1] for v in values),
                               max(v[name][2] for v in values)] for name in values[0]}
            for key in group:
                rows[key][label] = aggregate
    return dict(audit,boards=rows)


def observables(row):
    """Expose each component separately and add only DC, AC copper and one hard-cycle charge."""
    if row.get("issues") or not row.get("contract"):
        return {}
    a,d = row["axes"],row["diagnostics"]
    out = {"charge_W":a["nominal/hard_cycle_W"],"cell_pulse_W":a["nominal/cell_pulse_W"],
           "L_nH":a["nominal/cell_L_nH"],"terminal_pulse_W":d["terminal_pulse_199_W"]}
    for k in ("declared_max_V","tracking_cycle_W"):
        field = "nominal/"+k
        if field in a or field in d:
            out[k] = a[field] if field in a else d[field]
    for key,values in a.items():
        if key.startswith("nominal/clamped_A/"):
            out[key.removeprefix("nominal/")] = values
    for name,key in METHODS.items():
        if key not in a:
            continue
        out["dc_W/"+name] = a[key]
        pulse = out["terminal_pulse_W" if name=="terminal" else "cell_pulse_W"]
        out["subtotal_W/"+name] = [fsum(items) for items in zip(a[key],pulse,out["charge_W"])]
        if "tracking_cycle_W" in out:
            out["tracking_subtotal_W/"+name] = [
                fsum(items) for items in zip(a[key],pulse,out["tracking_cycle_W"])]
    return out


def referee(record):
    """Read separately implemented verification summary for cross-check, never for rank selection."""
    out = {}
    for name,data in (record.get("nominal_layout_subtotal_W") or {}).items():
        out["subtotal_W/"+name] = data
    for name,data in (record.get("nominal_scenario_W") or {}).get("tracking",{}).items():
        out["tracking_subtotal_W/"+name] = data
    for name,data in record.get("dc_W",{}).items():
        out["dc_W/"+name.removesuffix("_W")] = data
    if len(record.get("nominal",{}))!=1:
        return out
    sw,m = next(iter(record["nominal"].items()))
    for k,target in [("L_nH","L_nH"),("pulse_W","cell_pulse_W"),
                     ("hard_cycle_W","charge_W"),("declared_pickup_V","declared_max_V")]:
        if k in m:
            out[target] = m[k]
    if record.get("terminal_pulse_W"):
        out["terminal_pulse_W"] = record["terminal_pulse_W"][sw]
    for case,measure in m.get("feedback",{}).items():
        for net,v in measure["victims"].items():
            if v and v.get("fixed_potential_peak_A"):
                out[f"clamped_A/{case}/{net}"] = v["fixed_potential_peak_A"]
    return out


def check_summary(audit,external):
    checked,errors,missing = Counter(),[],[]
    records = {x["code"]:x for x in external["candidates"] if x["code"] in audit["boards"]}
    for code,b in audit["boards"].items():
        observed = observables(b)
        if not observed:
            continue
        if code not in records:
            missing.append(code)
            continue
        values = referee(records[code])
        for key,stats in values.items():
            if key not in observed:
                errors.append([code,key,"not reproduced"])
                continue
            for name,raw in zip(("low","median","high"),observed[key]):
                # Arithmetic replay tolerance only. No tolerance in dominance or ranking.
                if not isclose(raw,stats[name],rel_tol=1e-10,abs_tol=1e-20):
                    errors.append([code,key,name,raw,stats[name]])
                else:
                    checked[key]+=1
    return dict(measurements=dict(checked),scalars=sum(checked.values()),mismatch=errors,
                missing=missing,complete=bool(checked) and not errors and not missing)


def ranks(values,aliases=None):
    """Ascending competition ranks and possible rank over the observed mesh envelopes."""
    items = sorted(values.items(),key=lambda p:(p[1][1],p[0]))
    ranked = {}
    for name,(lo,mid,hi) in items:
        others = [v for n,v in items if n!=name and
                  (not aliases or not aliases.get(name) or aliases[name]!=aliases.get(n))]
        ranked[name] = dict(point=1+sum(x[1]<mid for x in others),
                            best=1+sum(x[2]<lo for x in others),
                            worst=1+sum(x[0]<hi for x in others),observed=[lo,mid,hi])
    return ranked


def pair(a,b):
    if not a.get("contract") or a["contract"]!=b.get("contract"):
        return dict(eligible=False,unavailable="incomplete or unmatched source, probes or meshes")
    x,y = observables(a),observables(b)
    if not x or x.keys()!=y.keys():
        return dict(eligible=False,unavailable="different physical support")
    identical = replay9.same_layout(a,b)
    by_axis = {}
    for key,left in x.items():
        right = y[key]
        by_axis[key] = dict(envelope="equal" if identical else replay9.direction(left,right),
                            point=replay9.direction([left[1]]*3,[right[1]]*3),
                            delta=left[1]-right[1])
    def across(prefixes):
        labels = {row["envelope"] for k,row in by_axis.items() if k.startswith(prefixes)}
        if not labels:
            return "absent"
        if len(labels)==1:
            return next(iter(labels))
        if {"lower","higher"} <= labels:
            return "reversal"
        return "unresolved"

    trend = across("subtotal_W/")
    tracking = across("tracking_subtotal_W/")
    sensitivity = across(("subtotal_W/","tracking_subtotal_W/"))
    evidence = replay9.compare(a,b)
    return dict(eligible=evidence["eligible"],subtotal=trend,robust_pareto=evidence["robust"],
                tracking_subtotal=tracking,all_subtotals=sensitivity,
                sensitivity_pareto=evidence["with_pickup_sensitivity"],
                median_pareto=evidence["median"],identical_payload=a["pcb_sha256"]==b["pcb_sha256"],
                same_copper=identical,axes=by_axis)


def grade(audit,target,baselines):
    chosen = {(r["board"],r["seed"],r["arm"]) for r in audit["candidates"] if r["chosen"]}
    groups = {}
    counts = defaultdict(Counter)
    for token,data in audit["groups"].items():
        board,seed = token.rsplit("-",1)
        planned = [target,*baselines]
        keys = {n:data["arms"][n] for n in planned if n in data["arms"]
                and (board,int(seed),n) in chosen}
        rows = {n:audit["boards"][key] for n,key in keys.items() if key in audit["boards"]}
        eligible = {n:r for n,r in rows.items() if r["admissible"] and observables(r)}
        status = {n:("missing" if n not in keys else "pending" if n not in rows else
                     "eligible" if n in eligible else "diagnostic" if observables(rows[n]) else "failed")
                  for n in planned}
        observed = {n:observables(r) for n,r in rows.items()}
        summary = groups[token] = dict(status=status,chosen=keys,vs={},rank={},observed=observed,
                                        verified_front=replay9.front(keys,audit["boards"]))
        if len({r["contract"] for r in eligible.values()})==1 and eligible:
            common = set.intersection(*(set(observed[n]) for n in eligible))
            for key in sorted(common):
                summary["rank"][key] = ranks({n:observed[n][key] for n in eligible},
                    {n:r.get("physical_digest") or r["pcb_sha256"] for n,r in eligible.items()})
        for n in baselines:
            if n not in rows or target not in rows:
                counts[n]["missing_or_pending"]+=1
                continue
            comparison = summary["vs"][n] = pair(rows[target],rows[n])
            if comparison["eligible"]:
                counts[n][comparison["subtotal"]]+=1
            else:
                counts[n]["diagnostic_or_unavailable"]+=1
    return dict(schema="haslam.review.r9.rank/1",target=target,groups=groups,
                robust_subtotal_counts={k:dict(v) for k,v in counts.items()})


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("audit",type=Path,help="JSON from replay9.py with explicit authorized IDs")
    p.add_argument("--target",default="r9")
    p.add_argument("--against",nargs="+",default=["ordinary","retry","r8","human"])
    p.add_argument("--external",type=Path,help="Optional compact summary from the separate evaluator")
    p.add_argument("--integrity",type=Path,help="Independent strict physical and source replay")
    p.add_argument("--out",required=True,type=Path)
    args = p.parse_args()
    if args.target in args.against or len(set(args.against))!=len(args.against):
        p.error("use distinct arms")
    audit = replay9.read(args.audit)
    matched = bind_integrity(audit,replay9.read(args.integrity)) if args.integrity else audit
    report = grade(matched,args.target,args.against)
    report["physical_replay"] = bool(args.integrity)
    if args.external:
        report["external"] = check_summary(audit,replay9.read(args.external))
    args.out.write_text(json.dumps(report,allow_nan=False,sort_keys=True,indent=2)+"\n")
    print(json.dumps(report["robust_subtotal_counts"],sort_keys=True))
    if args.external:
        verify = report["external"]
        print("checked",verify["scalars"],"missing",len(verify["missing"]),
              "mismatch",len(verify["mismatch"]))
        if verify["mismatch"]:
            raise SystemExit("external measurements disagree")
