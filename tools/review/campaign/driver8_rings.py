# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare releases with changed physics, separating solver changes from different edits.

After the strict driver replay in each frozen campaign directory:

    "$HASLAM_KICAD_PYTHON" -B driver8_rings.py host8-rings --before host8-sense

Use --partial to inspect completed receipt pairs while either run is active.
Only the complete run checks net-by-layer coverage when raw objects differ.
No solves, native saves or hidden grades. The prior run is read-only.
"""
import argparse
from collections import Counter
from hashlib import sha256
import math
from pathlib import Path
from statistics import median

import driver8 as d
from fixtures8 import read, save, sha


def canonical_edit(edit):
    """Ignore insertion order, undirected segment reversal and pending reminders."""
    if "geometry" not in edit:
        return d._digest(edit)
    shapes = dict(edit["geometry"])
    shapes.pop("pending",None)
    for kind in ("tracks","vias","pours"):
        if kind not in shapes:
            continue
        items = []
        for item in shapes[kind]:
            if kind=="tracks" and item["start"]>item["end"]:
                item = dict(item,start=item["end"],end=item["start"])
            items.append(d._digest(item))
        shapes[kind] = sorted(items)
    return d._digest(dict(edit,geometry=shapes))


def menu(request):
    """An electrical prediction can change without changing the actual editor payload."""
    verified = d.verified_variants(request)
    return [{"id":uid,"kind":v["kind"],"edit":d._digest(v["edit"]),"canonical":canonical_edit(v["edit"]),
             "proposal":d._digest(v),"estimated_delta_W":v.get("estimated_delta_W")}
            for uid,v in verified.items()]


def changes(before, after, field="edit"):
    left,right = ([v[field] for v in rows] for rows in (before,after))
    same_index = sum(a==b for a,b in zip(left,right))
    common = (Counter(left)&Counter(right)).total()
    return dict(before=len(left),after=len(right),same_order=left==right,
                same_index=same_index,reordered=common-same_index,
                retired=len(left)-common,added=len(right)-common)


def compare_edits(first, second):
    """Compare widths and added objects. A proposal may change only its metadata."""
    a,b = (e.get("tracks",{}) for e in (first,second))
    widths = {k:[a.get(k),b.get(k)] for k in sorted(a.keys()|b.keys()) if a.get(k)!=b.get(k)}
    delta = {}
    for kind in ("tracks","vias","pours"):
        x,y = (Counter(d._digest(i) for i in e.get("geometry",{}).get(kind,[])) for e in (first,second))
        if x!=y:
            delta[kind] = dict(removed=(x-y).total(),added=(y-x).total())
    return dict(widths=widths,geometry=delta)


def energy(report):
    """Compare terminal work with the recorded sheet and barrel dissipation per rail."""
    result = {}
    for net,r in report["results"].items():
        if "loss_W" not in r:
            continue
        work = math.fsum(value*r["pad_V"][pin] for pin,value in r["injection_A"].items())
        sheet = math.fsum(r["sheet_loss_W"].values())
        barrel = math.fsum(v[-1] for v in r["vias"])
        result[net] = dict(work_W=work,loss_W=r["loss_W"],via_links=len(r["vias"]),
                           sheet_W=sheet,barrel_W=barrel,
                           residual_W=max(abs(work-r["loss_W"]),abs(work-sheet-barrel)))
    return result


def predictions(layouts, variants, comparison):
    """Compare issued per-rail estimates to the later native refill and two-grid samples."""
    summaries = {}
    base = comparison["records"]["input"]["samples"]
    for name,row in comparison["records"].items():
        if name=="input" or name in comparison["unresolved"]:
            continue
        sample = row["samples"]
        direction = d.directions(base,sample)
        forecast = variants[layouts[name]["id"]].get("estimated_delta_W") or {}
        checks = {}
        for net,value in forecast.items():
            key = "loss_W/"+net
            if value is None or key not in direction:
                continue
            checks[net] = dict(estimated_W=value,observed_W=sample[key][-1]-base[key][-1],
                               predicted="lower" if value<0 else "higher" if value>0 else "same",
                               observed=direction[key])
        summaries[name] = dict(nets=checks,probe=direction["probe_W"],drop=direction["max_drop_V"],
                               unpredicted={m[7:]:v for m,v in direction.items()
                                            if m.startswith("loss_W/") and m[7:] not in checks},
                               probe_delta_W=sample["probe_W"][-1]-base["probe_W"][-1])
    return summaries


def check_front(q):
    """Rebuild strict dominance from samples, including unresolved signs and missing axes."""
    records = {k:v for k,v in q["records"].items() if k not in q["unresolved"]}
    axes = set().union(*(set(v["samples"]) for v in records.values()))
    bounds = {}
    for name,v in records.items():
        s = v["samples"]
        if v["missing"] or s.keys()!=axes:
            continue
        pairs = {m:(min(samples),max(samples)) for m,samples in s.items()}
        for metric,prefix,op in (("probe_W","loss_W/",math.fsum),("max_drop_V","drop_V/",max)):
            by_net = [pair for key,pair in pairs.items() if key.startswith(prefix)]
            if by_net:
                pairs[metric] = tuple(op(values) for values in zip(*by_net))
        bounds[name] = pairs
    behind = {}
    for target,limits in bounds.items():
        for other,candidate in bounds.items():
            if target==other:
                continue
            a,b = (records[k].get("signed",{}) for k in (target,other))
            if any(min(a[k]+b[k])<0<max(a[k]+b[k]) for k in a.keys()&b.keys()):
                continue
            gaps = [limits[m][0]-candidate[m][1] for m in axes]
            if gaps and min(gaps)>=0 and max(gaps)>0:
                behind.setdefault(target,[]).append(other)
    frontier = sorted(set(records)-set(behind))
    if (frontier!=q["frontier"] or {k:sorted(v) for k,v in behind.items()}!=
            {k:sorted(v) for k,v in q["dominated_by"].items()}):
        raise ValueError("unreproducible frontier or dominance relation")
    return frontier


def native(folder, row, locks):
    """Identify copper by KiCad routes and saved polygon edges independent of trial order."""
    layout = {}
    for name,r in row["rows"].items():
        if ".kicad_pcb" not in r["files"]:
            continue
        pcb = folder/"trials"/name/d.BOARD
        shapes,edges,fixed = d.geometry(pcb,locked=True)
        if fixed!=locks:
            raise ValueError("changed locked route or footprint")
        if any(r["files"].get(k)!=row["parent"].get(k) for k in (".kicad_pro",".kicad_dru")):
            raise ValueError("changed project rules")
        # Include footprint pads and poses. Ignore editor UUIDs and top-level ordering.
        footprints = [sha256(raw).hexdigest() for raw in d.native_text(pcb)
                      if raw.startswith(b"\t(footprint ")]
        if not footprints:
            raise ValueError("no saved footprints on native comparison")
        vias = Counter({part:n for part,n in shapes.items() if part[0]=="PCB_VIA"})
        contacts = d._digest([footprints,d.digest_counts(vias)])
        key = d._digest([d.digest_counts(shapes),d.digest_counts(edges),contacts])
        layout[name] = dict(sha256=sha(pcb),objects=key,copper=key,contacts=contacts,
                            id=r["id"],status=r["status"],drc=r.get("native"),
                            warning_delta=r.get("warning_delta"))
    return layout


def coverage(paths):
    """Compare actual net surfaces on both layers when route or fill objects changed.

    A wider primitive wholly within an existing same-net pour need not
    change surface area. Keep barrel and route fingerprints separately.
    """
    import pcbnew as k
    from driver8_faces import copper, ERRORS_NM
    boards = [k.LoadBoard(str(p)) for p in paths]
    result = []
    for error in ERRORS_NM:
        copper_sets = []
        for board in boards:
            layers = list(board.GetEnabledLayers().CuStack())
            metals = copper(k,board,layers,error)
            copper_sets.append({(board.GetLayerName(layer),net):shape
                                for layer,items in metals.items() for net,shape in items.items()})
        a,b = copper_sets
        def minus(old,new):
            if old is None:
                return 0.
            diff = k.SHAPE_POLY_SET(old)
            if new is not None:
                diff.BooleanSubtract(new)
            return diff.Area()/1e12
        differences = []
        for key in sorted(a.keys()|b.keys()):
            removed,added = minus(a.get(key),b.get(key)),minus(b.get(key),a.get(key))
            if removed or added:
                differences.append(dict(layer=key[0],net=key[1],removed_mm2=removed,added_mm2=added))
        result.append(dict(tolerance_nm=error,details=differences,
                           changed_mm2=math.fsum(x["removed_mm2"]+x["added_mm2"] for x in differences)))
    return result


def match_shapes(name, folders, layouts):
    """Use unchanged pad/via objects plus two independent surface comparisons."""
    old,new = layouts
    row = new[name]
    checks = {}
    for prior in [name,*sorted(old.keys()-{name,"input"})]:
        if prior!=name and old[prior]["contacts"]!=row["contacts"]:
            continue
        paths = [f/"trials"/k/d.BOARD for f,k in zip(folders,(prior,name))]
        checks[prior] = coverage(paths)
        if old[prior]["contacts"]==row["contacts"] and all(x["changed_mm2"]==0 for x in checks[prior]):
            row["copper"] = old[prior]["copper"]
            break
    return checks


def measurements(old, new, copper, counts):
    """Count trial directions only for physically identical trial and input pairs."""
    previous,current = copper
    if previous["input"]["copper"]!=current["input"]["copper"]:
        raise ValueError("changed native baseline")
    front = [{geom[k]["copper"] for k in check_front(q)} for geom,q in zip(copper,(old,new))]
    counts["comparisons"] += 1
    counts["matching_frontiers"] += front[0]==front[1]
    measurements = {}
    for name,row in new["records"].items():
        candidates = [k for k in old["records"] if (k=="input")==(name=="input") and
                      previous[k]["copper"]==current[name]["copper"]]
        if not candidates:
            continue
        prior = name if name in candidates else candidates[0]
        pair = [old["records"][prior]["samples"],row["samples"]]
        detail = measurements[name] = dict(prior=prior)
        for metric in ("probe_W","max_drop_V"):
            detail[metric] = [s[metric] for s in pair]
        if name=="input":
            continue
        a,b = (d.directions(q["records"]["input"]["samples"],s) for q,s in zip((old,new),pair))
        axes = a.keys()&b.keys()
        detail.update(axes=len(axes),added=sorted(b.keys()-a.keys()),removed=sorted(a.keys()-b.keys()),
                      changes={m:[a[m],b[m]] for m in sorted(axes) if a[m]!=b[m]})
        counts["matched_trials"] += 1
        counts["matched_axes"] += len(axes)
        counts["changed_directions"] += len(detail["changes"])
        counts["reversed"] += sum(set(signs)=={"higher","lower"} for signs in detail["changes"].values())
    return dict(frontiers=[sorted(x) for x in front],matched=measurements)


def analyze(key, info, before, after, counts, *, surfaces=True):
    folders = before/key,after/key
    rows = [d.summarize(key,info,f) for f in folders]
    reports = [read(f/"request.json") for f in folders]
    if reports[0]["assist"]["policy"]!=reports[1]["assist"]["policy"]:
        raise ValueError("changed review policy")
    menus = list(map(menu,reports))
    order = changes(*menus)
    canonical = changes(*menus,field="canonical")
    locks = d.geometry(Path("starts")/key/d.BOARD,locked=True)[2]
    layouts = [native(f,r,locks) for f,r in zip(folders,rows)]
    counts["starts"] += 1
    counts.update({"menu_"+k:int(v) for k,v in order.items()})
    counts.update({"canonical_"+k:int(v) for k,v in canonical.items()})
    counts["same_choice_names"] += all(rows[0].get(k)==rows[1].get(k)
                                      for k in ("status","selected","alternative"))
    variants = list(map(d.verified_variants,reports))
    trials = {}
    for name in sorted((layouts[0].keys()|layouts[1].keys())-{"input"}):
        counts["trial_slots"] += 1
        earlier,later = (m.get(name) for m in layouts)
        if not earlier or not later:
            trials[name] = dict(missing="before" if not earlier else "after")
            continue
        first,second = (v[m[name]["id"]]["edit"] for v,m in zip(variants,layouts))
        same_objects = earlier["objects"]==later["objects"]
        checks = match_shapes(name,folders,layouts) if not same_objects and surfaces else {}
        identical = earlier["copper"]==later["copper"]
        same_drc = earlier["drc"]==later["drc"]
        previous = [k for k,item in layouts[0].items() if item["copper"]==later["copper"]]
        same_action = canonical_edit(first)==canonical_edit(second)
        counts.update(same_trial_objects=same_objects,same_trial_copper=identical,same_trial_drc=same_drc,
                      same_trial_edit=first==second,same_action=same_action,new_copper=not previous)
        trials[name] = dict(same_edit=first==second,same_action=same_action,same_objects=same_objects,same_copper=identical,
                            same_drc=same_drc,previous=previous,delta=compare_edits(first,second),coverage=checks)
        if checks:
            measures = checks[name]
            counts["changed_surfaces"] += all(x["changed_mm2"]>0 for x in measures)
            counts["same_surfaces"] += all(x["changed_mm2"]==0 for x in measures)
    for label in ("selected","alternative"):
        if any(r.get(label) for r in rows):
            counts[label+"_offered"] += 1
            counts[label+"_same_copper"] += len({m[r[label]]["copper"] if r.get(label) else None
                                                  for m,r in zip(layouts,rows)})==1
    records = dict(receipts=[r["receipt_sha256"] for r in rows],menus=menus,
                   menu_changes=order,canonical_changes=canonical,layouts=layouts,trials=trials,
                   initial_energy=[energy(r) for r in reports],
                   unavailable=[sorted(n for n,v in r["results"].items() if "loss_W" not in v)
                                for r in reports],
                   outcomes=[[r["status"],r["selected"],r.get("alternative")] for r in rows])
    paths = [f/"trials"/"comparison.json" for f in folders]
    if all(p.is_file() for p in paths):
        a,b = map(read,paths)
        records["comparison"] = measurements(a,b,layouts,counts)
        records["forecasts"] = [predictions(m,v,q) for m,v,q in zip(layouts,variants,(a,b))]
    return records


def electrical(records):
    """Summarize model sensitivity and direction without declaring an accuracy threshold."""
    def describe(items):
        return dict(n=len(items),minimum=min(items),median=median(items),maximum=max(items)) if items else None
    nets,probes,area = [],[],[]
    for row in records.values():
        a,b = row["initial_energy"]
        nets.extend((a[k],b[k]) for k in a.keys()&b.keys())
        probes.extend((name,rec["probe_W"]) for name,rec in row.get("comparison",{}).get("matched",{}).items())
        area.extend(t["coverage"][name][-1]["changed_mm2"] for name,t in row["trials"].items()
                    if name in t.get("coverage",{}))
    by_version = []
    for i in (0,1):
        forecasts = [item for r in records.values() if "forecasts" in r for item in r["forecasts"][i].values()]
        issued = Counter(n["predicted"]+"_to_"+n["observed"] for f in forecasts for n in f["nets"].values())
        absent = Counter(direction for f in forecasts for direction in f["unpredicted"].values())
        by_version.append(dict(predicted=issued,unpredicted=absent,
                               energy_error_W=describe([pair[i]["residual_W"] for pair in nets]),
                               relative_error=describe([pair[i]["residual_W"]/abs(pair[i]["work_W"])
                                                       for pair in nets if pair[i]["work_W"]])))
    return dict(versions=by_version,changed_surface_mm2=describe([a for a in area if a]),
                rail_change_pct={name:describe([100*(b["work_W"]-a["work_W"])/a["work_W"]
                                 for a,b in nets if a["work_W"] and bool(a["via_links"])==flag])
                                 for name,flag in (("via",True),("no_via",False))},
                matched_probe_change_pct={name:describe([100*(b[-1]-a[-1])/a[-1] for k,(a,b) in probes
                                          if (k=="input")==flag and a[-1]])
                                          for name,flag in (("input",True),("trial",False))})


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out",type=Path)
    p.add_argument("--before",required=True,type=Path)
    p.add_argument("--partial",action="store_true")
    args = p.parse_args()
    jobs = d.plans()
    for path in (args.before,args.out):
        d.checked_plan(path,jobs)
    records,counts = {},Counter()
    analysis = dict(records=records,summary=counts,checked_surfaces=not args.partial)
    for key,info in jobs.items():
        if args.partial and any(not (folder/key/"receipt.json").exists() for folder in (args.before,args.out)):
            continue
        records[key] = analyze(key,info,args.before,args.out,counts,surfaces=not args.partial)
    analysis["electrical"] = electrical(records)
    if not args.partial:
        file = args.out/"replay.json"
        study = read(file)
        if (study["pending"] or study["plans"]!=[sha(p/"plan.json") for p in (args.before,args.out)] or
                any(rec["receipts"]!=study["records"][k]["receipts"] for k,rec in records.items())):
            raise ValueError("different release replay")
        analysis.update(replay_sha256=sha(file),before=study["before"],after=study["after"])
    save(args.out/("partial-rings.json" if args.partial else "rings.json"),analysis)
    print(dict(counts))


if __name__=="__main__":
    main()
