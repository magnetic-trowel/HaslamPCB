# SPDX-License-Identifier: GPL-3.0-or-later
"""Audit R8 pre-refill estimates against exact independently refilled revisions.

Run after delivered8 and grade8, once per campaign directory. The installed
options are the predictions. The checker supplies disjoint-mesh directions
and the fine observation. A change in compact area is a net area proxy for
added metal, not a field or noise estimate. No estimate is used for selection.
"""
import argparse
from collections import Counter, defaultdict
from itertools import combinations
import math
from pathlib import Path
from statistics import mean, median

from fixtures8 import read, save, sha

AXES = (("loss_uW","probe_W",1e6), ("drop_mV","drop_V",1e3), ("area_mm2","area_mm2",1.))
BOARD = "board.kicad_pcb"


def display(report, card):
    """Pair values at display precision. Adding a zero prediction is not the same as missing data."""
    base = list(report["results"].values())
    predicted = {}
    if "estimated_total_uW" in card:
        start = math.fsum(r["loss_W"] for r in base)*1e6
        predicted["loss_uW"] = (float(f"{start:.6g}"),card["estimated_total_uW"])
    if "estimated_worst_mV" in card:
        start = max(r["drop_V"] for r in base)*1e3
        predicted["drop_mV"] = (float(f"{start:.6g}"),card["estimated_worst_mV"])
    area = card.get("estimated_compact_added_mm2",{})
    if area and None not in area.values() and area.keys()==set(report["assist"]["policy"]["compact_nets"]):
        predicted["area_mm2"] = (0.,math.fsum(area.values()))
    return predicted


def sensitivity(report):
    """Original mesh shift supplies scale only. It cannot bound a new trial's error."""
    a = list(report["results"].values())
    b = [r.get("refinement",{}) for r in a]
    if not a or any(not r.get("denser") or r.get("same_mesh") or "error" in r for r in b):
        return {}
    def loss(rows):
        return math.fsum(r["loss_W"] for r in rows)*1e6
    def drop(rows):
        return max(r["drop_V"] for r in rows)*1e3
    return dict(loss_uW=(loss(a),loss(b)),drop_mV=(drop(a),drop(b)))


def preview_gaps(rows, field):
    """Count display ties before consulting eligibility. Keep report order for ties."""
    menus=defaultdict(list)
    for r in rows:
        if field in r["provisional"]:
            menus[r["key"]].append(r)
    first=Counter()
    near=tied=0
    gaps=[]
    for menu in menus.values():
        if len(menu)<2:
            continue
        a,b=sorted(menu,key=lambda r:r["provisional"][field][1])[:2]
        first[a["kind"]]+=1
        gap=b["provisional"][field][1]-a["provisional"][field][1]
        tied+=gap==0
        if field in a.get("parent_mesh",{}):
            before,after=a["parent_mesh"][field]
            if before>0:
                gaps.append(100*gap/before)
                near+=gap<abs(after-before)
    return dict(menus=sum(first.values()),lowest_in_report_order=dict(first),ties=tied,
                distinct_parent_mesh=len(gaps),gap_below_parent_shift=near,
                median_gap_pct_parent=median(gaps) if gaps else None)


def plans(key, spec, runtime):
    """Bind the displayed options to the original loads, board, rules and IDs."""
    from haslam.review.assist import options
    from haslam.review.summary import digest
    src = Path("starts")/key
    home = runtime/key
    report,run = (read(home/n) for n in ("request.json","run.json"))
    loads = read(Path("data")/spec["board"]/"loads.json")
    files = {s:sha(src/("board"+s)) for s in (".kicad_pcb",".kicad_pro",".kicad_dru")
             if (src/("board"+s)).exists()}
    if (run["key"]!=key or files[".kicad_pcb"]!=spec["board_sha256"]
            or report["board_sha256"]!=files[".kicad_pcb"] or run["board_sha256"]!=files[".kicad_pcb"]
            or any(files.get(s)!=spec.get(s) for s in (".kicad_pro",".kicad_dru"))
            or report["loads_sha256"]!=digest(loads) or report["checks_sha256"]!=digest(read(home/"checks.json"))):
        raise ValueError("different input for "+key)
    view = options(report)
    if (home/"options.json").is_file() and read(home/"options.json")!=view:
        raise ValueError("changed option card for "+key)
    variants = {v["id"]:v for v in report["assist"]["variants"]}
    if len(variants)!=len(view["trials"]) or len(variants)!=run["proposals"]:
        raise ValueError("ambiguous trial identities")
    rows,mesh = {},sensitivity(report)
    for card in view["trials"]:
        uid = card["id"]
        compact = report["assist"]["policy"]["compact_nets"]
        # A change in total metal is comparable to *added* metal only for
        # additive pour edits to a compact net with no prior fill.
        geom = variants[uid]["edit"].get("geometry",{})
        affected = {p["net"] for k in ("tracks","vias") for p in geom.get(k,())}
        affected.update(z["net"] for z in report.get("zone_layers",()))
        rows[uid] = dict(key=key, group=spec["group"], kind=card["kind"], id=uid,
                        additive_area=not affected.intersection(compact),parent_mesh=mesh,
                        provisional=display(report,card), exposed=bool(card.get("exposed_planes")),
                        rail_model="estimated_delta_W" in variants[uid])
    path = src/"shipped/dispatch.json"
    if not path.is_file():
        return rows,"manifest"
    from delivered8 import LABELS
    manifest = read(path)
    if manifest.keys()!=set(LABELS):
        raise ValueError("incomplete dispatch for "+key)
    aliases = {}
    for label,r in manifest.items():
        kind = run.get("auto",{}).get("kind") if label=="auto" else label
        matches = [v for v in variants.values() if v["kind"]==kind]
        if not matches and r==dict(branch="start",status="no_proposal"):
            continue
        if len(matches)!=1 or r.get("kind")!=kind or r.get("id")!=matches[0]["id"]:
            raise ValueError("different issued option for "+key)
        uid = r["id"]
        if label in ("auto","projected") and run[label]["id"]!=uid:
            raise ValueError("different runtime trial")
        branch = r["branch"]
        if (aliases.setdefault(branch,uid)!=uid or rows[uid].setdefault("branch",branch)!=branch
                or not branch or Path(branch).name!=branch or branch in (".","..","start")):
            raise ValueError("ambiguous branch")
    if any("branch" not in r and r["provisional"] for r in rows.values()):
        raise ValueError("priced option missing from issued trials")
    root = Path("live")/key
    if any(not (root/k/"outcome.json").exists() for k in aliases):
        return rows,"editor"
    from apply8 import prepare_native
    for branch,uid in aliases.items():
        folder = root/branch
        request = prepare_native(variants[uid]["edit"])
        outcome = read(folder/"outcome.json")
        if (outcome["key"]!=key or outcome["arm"]!=branch or outcome["parent"]!="start"
                or request!=read(folder/"decision.json")
                or digest(["start",digest(files),request])!=outcome["request_sha256"]
                or any(sha(folder/"input"/("board"+s))!=h for s,h in files.items())):
            raise ValueError("different native request for "+key+"/"+branch)
        if outcome.get("board_sha256"):
            drc = read(folder/"drc.json")
            issues = [r for r in drc["violations"] if r["severity"]=="error"]+drc["unconnected_items"]
            if (outcome["board_sha256"]!=sha(folder/BOARD) or outcome["clear"]!= (not issues)
                    or outcome["errors"]!=Counter(x["type"] for x in issues)
                    or outcome["opens"]!=len(drc["unconnected_items"])):
                raise ValueError("native evidence changed")
        elif not outcome.get("editor_error"):
            raise ValueError("missing editor output")
        rows[uid]["editor"] = outcome.get("clear",False)
    return rows,None


def direction(new, old):
    return "lower" if new<old else "higher" if new>old else "flat"


def observe(a, b, predicted, reference, *, area=False):
    """a,b are observations of the unchanged parent and refilled alternative."""
    base, value = predicted
    if area:
        b,a = [b[0]-a[0]],[0.]
    delta_error = (value-base)-(b[-1]-a[-1])
    return dict(parent=base, estimate=value, checked_parent=a, checked=b,
                predicted_direction=direction(value,base), observed_direction=reference,
                fine_error=value-b[-1], coarse_error=value-b[0], change_error=delta_error,
                relative_error_pct=100*(value-b[-1])/b[-1] if not area and b[-1] else None)


def measure(row):
    from outcomes8 import load,score
    key = row["key"]
    base,trial = load(key,"start"),load(key,row["branch"])
    if any(item is None or (item["raw"] and item["raw"]["status"]!="done") for item in (base,trial)):
        return "pending"
    if base["failure"]:
        raise ValueError("ineligible parent")
    if trial["failure"] or not row["editor"]:
        return trial["failure"] or "editor"
    match = score(trial,base)
    if not match:
        raise ValueError("incompatible operating case or sources")
    for field,name,scale in AXES:
        if name not in match or match[name]=="unavailable":
            continue
        values = [[v*scale for v in item["sample"][name]] for item in (base,trial)]
        if field in row["provisional"]:
            if name!="area_mm2" or row["additive_area"]:
                row[field] = observe(*values,row["provisional"][field],match[name],area=name=="area_mm2")
        elif name!="area_mm2":
            row.setdefault("unpriced",{})[field]=values[1]
    return "eligible"


def stats(items):
    if not items:
        return dict(n=0)
    relative = [abs(r["relative_error_pct"]) for r in items if r["relative_error_pct"] is not None]
    return dict(n=len(items),
                direction=dict(Counter(r["predicted_direction"]+"_"+r["observed_direction"] for r in items)),
                coarse_median_abs=median(abs(r["coarse_error"]) for r in items),
                fine_median_abs=median(abs(r["fine_error"]) for r in items),
                fine_max_abs=max(abs(r["fine_error"]) for r in items),
                fine_mean_bias=mean(r["fine_error"] for r in items),
                change_median_abs=median(abs(r["change_error"]) for r in items),
                fine_median_abs_pct=median(relative) if relative else None,
                fine_max_abs_pct=max(relative, default=None))


def order(groups, unpriced=None):
    """Compare siblings. Break display ties in original proposal order."""
    from outcomes8 import sense
    counts,leaders = Counter(),Counter()
    for key,data in groups.items():
        first = min(data,key=lambda r:r["estimate"])
        others = (unpriced or {}).get(key,[])
        if others:
            leaders["also_unpriced"]+=1
            leaders["unpriced_beats_pick"]+=any(sense(v,first["checked"])=="lower" for v in others)
            leaders["unpriced_beats_all"]+=any(all(sense(v,r["checked"])=="lower" for r in data)
                                               for v in others)
        if len(data)>1:
            leaders["display_tied"]+=sum(r["estimate"]==first["estimate"] for r in data)>1
            leaders["fine_min"]+=first["checked"][-1]==min(r["checked"][-1] for r in data)
            leaders["strictly_beaten"]+=any(sense(r["checked"],first["checked"])=="lower" for r in data)
        for a,b in combinations(data,2):
            p = direction(a["estimate"],b["estimate"])
            q = sense(a["checked"],b["checked"])
            if q not in ("higher","lower"):
                counts["unresolved_reference"]+=1
            elif p=="flat":
                counts["tied_prediction"]+=1
            else:
                counts["agree" if p==q else "opposite"]+=1
    return dict(starts=sum(len(v)>1 for v in groups.values()),pairs=sum(counts.values()),
                lowest_estimate=dict(leaders),**counts)


def summarize(rows, pending):
    rows=list(rows)
    output = dict(total_offered=len(rows),rail_model=sum(r["rail_model"] for r in rows),
                  issued=sum("branch" in r for r in rows),pending=sorted(pending),
                  by_status=dict(Counter(r.get("status","not issued") for r in rows)))
    for field,_,_ in AXES:
        shown = [r for r in rows if field in r["provisional"]]
        matched = [r for r in shown if field in r]
        groups = defaultdict(list)
        others = defaultdict(list)
        for r in rows:
            if field in r.get("unpriced",{}):
                others[r["key"]].append(r["unpriced"][field])
        for r in matched:
            if r["key"] not in pending:
                groups[r["key"]].append(r[field])
        output[field] = dict(shown=len(shown),status=dict(Counter(r["status"] for r in shown)),
                preview=preview_gaps(shown,field),
                measured=stats([r[field] for r in matched]),ordering=order(groups,others),
                held=stats([r[field] for r in matched if r["group"]!="development"]),
                by_kind={kind:stats([r[field] for r in matched if r["kind"]==kind])
                         for kind in sorted({r["kind"] for r in shown})},
                plane_exposed=stats([r[field] for r in matched if r["exposed"]]),
                plane_unflagged=stats([r[field] for r in matched if not r["exposed"]]))
    return output


def audit(runtime,partial):
    rows,pending=[],set()
    for key,spec in read(Path("starts.json")).items():
        if not spec.get("source"):
            continue
        plans_by_id,wait = plans(key,spec,runtime)
        for r in plans_by_id.values():
            rows.append(r)
            if wait:
                r["status"] = "pending "+wait
            elif "branch" in r:
                r["status"] = measure(r)
            if r.get("status","").startswith("pending"):
                pending.add(key)
        if key in pending and not partial:
            raise ValueError("verification unfinished for "+key)
    return dict(summary=summarize(rows,pending),trials=rows)


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    parser.add_argument("--runtime",type=Path,default=Path("installed"))
    parser.add_argument("--partial",action="store_true")
    args=parser.parse_args()
    result=audit(args.runtime,args.partial)
    save(args.output,result)
    for name,_,_ in AXES:
        d=result["summary"][name]
        print(name,d["shown"],d["measured"],d["ordering"])
