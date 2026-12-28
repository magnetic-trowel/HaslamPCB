# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Audit the 0.5.10 two-trial defaults and newly offered switch pours.

Run with KiCad Python after the normal driver8.py replay. No editor or
solver runs here. Compare provisional polygons independently in integer
coordinates. Only native trials have evidence of final filled copper.
"""
import argparse
from collections import Counter, defaultdict
from copy import deepcopy
import math
from pathlib import Path

import driver8 as d
from driver8_faces import copper, ERRORS_NM
from driver8_bores import masks
from driver8_identity import rebind
from driver8_precision import precision, realized, stats
from fixtures8 import read, save, sha


MODES = ("switch-held","switch-follow","switch-bridge")


def fixed(edit, compact):
    """Strip only the switch pours and normalize empty containers."""
    result = deepcopy(edit)
    geometry = result.pop("geometry",{})
    if "pours" in geometry:
        geometry["pours"] = [p for p in geometry["pours"] if p["net"] not in compact]
    if kept := {k:v for k,v in geometry.items() if v}:
        result["geometry"] = kept
    return result


def isolate(first, additions, compact):
    """An intermediate should differ only in compact pour copper and its forecast."""
    kinds = [item["kind"] for item in additions]
    if kinds!=[name for name in MODES if name in kinds]:
        raise ValueError("unexpected new mode or order")
    for item in additions:
        if (not compact or first["kind"]!=item["derived_from"]
                or fixed(item["edit"],compact)!=fixed(first["edit"],compact)):
            raise ValueError("switch proposal altered unrelated geometry")
        for field in ("estimated_delta_W","estimated_drop_V"):
            def other(v):
                return {n:x for n,x in v[field].items() if n not in compact}
            if other(item)!=other(first):
                raise ValueError("switch proposal changed another forecast")
        areas = item["estimated_compact_added_mm2"]
        if set(areas)!=compact or min(areas.values())<0:
            raise ValueError("unaccounted compact node")
        if item["kind"]=="switch-held":
            if any(areas.values()) or fixed(item["edit"],compact)!=fixed(item["edit"],set()):
                raise ValueError("held control added switch copper")


def total_uW(report, item):
    """Only fully priced options support a provisional total."""
    affected = set(item.get("nets",[])) | set(item.get("exposed_planes",[]))
    delta = item["estimated_delta_W"]
    rails = report["results"]
    if not affected or not affected<=delta.keys()&rails.keys() or any("loss_W" not in r for r in rails.values()):
        return None
    return 1e6*math.fsum(r["loss_W"]+delta.get(n,0.) for n,r in rails.items())


def middle(report, extras, high):
    """Reconstruct the intermediate handle from all eligible saved alternatives."""
    choices = []
    for item in extras:
        if item["kind"]=="switch-held":
            continue
        raw = total_uW(report,item)
        area = {n:float(f"{v:.5g}") for n,v in item["estimated_compact_added_mm2"].items()}
        if (raw is None or area.keys()!=high.keys() or any(high[n] is None or v>high[n] for n,v in area.items())
                or not 0<math.fsum(area.values())<math.fsum(high.values())):
            continue
        choices.append(dict(kind=item["kind"],id=item["id"],estimated_total_uW=float(f"{raw:.6g}"),
                            estimated_compact_added_mm2=area))
    return min(choices,key=lambda r:r["estimated_total_uW"],default=None)


def exchange(old, prior, report, card):
    """Predict the complete new card without using its displayed choices."""
    baseline = len(old["assist"]["variants"])
    all_items = report["assist"]["variants"]
    d.verified_variants(report)
    trimmed = deepcopy(report)
    del trimmed["assist"]["variants"][baseline:]
    expected,initial = rebind(old,prior,trimmed)
    extras = all_items[baseline:]
    if extras:
        compact = set(report["assist"]["policy"]["compact_nets"])
        isolate(all_items[0],extras,compact)
        initial["alternatives"] += len(extras)
        high = initial["trial"]["estimated_compact_added_mm2"]
        if option := middle(report,extras,high):
            initial["trial"]["limited_compact_additions"] = option
    changed = {}
    for name,left,right in (("request",expected,trimmed),("next",initial,card)):
        if d._digest(left)!=d._digest(right):
            changed[name] = [k for k in sorted(set(left)|set(right)) if left.get(k)!=right.get(k)]
    return extras,changed


def projection(k, board, items, compact, error):
    """Measure each outline union net of existing copper and drill bores."""
    layers = list(board.GetEnabledLayers().CuStack())
    occupied = copper(k,board,layers,error)
    bores = masks(k,board,layers,error)
    layer_map = {board.GetLayerName(l):l for l in layers}
    measured = {}
    for trial in items:
        outlines = defaultdict(k.SHAPE_POLY_SET)
        for pour in trial["edit"].get("geometry",{}).get("pours",[]):
            net = pour["net"]
            if net not in compact:
                continue
            polygon = k.SHAPE_POLY_SET()
            polygon.NewOutline()
            for x,y in pour["ring"]:
                polygon.Append(round(x*1e6),round(y*1e6))
            outlines[net,layer_map[pour["layer"]]].Append(polygon)
        new = dict.fromkeys(sorted(compact),0.)
        for (net,layer),shape in outlines.items():
            shape.Simplify()
            shape.BooleanSubtract(bores[layer])
            if net in occupied[layer]:
                shape.BooleanSubtract(occupied[layer][net])
            new[net] += shape.Area()/1e12
        measured[trial["id"]] = new
    return measured


def areas(path, report, extras, handle):
    """Check ordering with two independent curve tolerances before native refill."""
    import pcbnew as k
    board = k.LoadBoard(str(path))
    first = report["assist"]["variants"][0]
    compact = set(report["assist"]["policy"]["compact_nets"])
    items = [first,*extras]
    by_error = [projection(k,board,items,compact,error) for error in ERRORS_NM]
    leading = [obs[first["id"]] for obs in by_error]
    details = []
    for item in items:
        approx = item["estimated_compact_added_mm2"]
        samples = [obs[item["id"]] for obs in by_error]
        inside = all(0<math.fsum(row.values())<math.fsum(top.values())
                     and all(row[n]<=top[n] for n in row)
                     for row,top in zip(samples,leading,strict=True))
        error = max(abs(samples[-1][n]-v) for n,v in approx.items() if v is not None)
        details.append(dict(kind=item["kind"],id=item["id"],expected_mm2=approx,observed_mm2=samples,
                            max_abs_mm2=error,intermediate=inside,shown=item["id"]==handle,
                            estimated_total_uW=total_uW(report,item)))
    return details


def preview_trade(items):
    """Compare loss estimates only when both endpoints keep the same other edits."""
    held = next((r for r in items if r["kind"]=="switch-held"),None)
    limited = next((r for r in items if r["shown"]),None)
    if not held or not limited:
        return {}
    full = items[0]
    high = math.fsum(full["observed_mm2"][-1].values())
    result = {}
    if high>0:
        result["area_fraction"] = math.fsum(limited["observed_mm2"][-1].values())/high
    if None not in full["expected_mm2"].values():
        high = math.fsum(full["expected_mm2"].values())
        if high>0:
            result["forecast_area_fraction"] = math.fsum(limited["expected_mm2"].values())/high
    if any(row["estimated_total_uW"] is None for row in (held,limited,full)):
        return result
    gain = held["estimated_total_uW"]-full["estimated_total_uW"]
    if gain>0:
        result["loss_gain_fraction"] = (held["estimated_total_uW"]-limited["estimated_total_uW"])/gain
    return result


def filled_trade(folder, first, control):
    """Check the actual default trial with the saved, natively refilled baseline."""
    path = folder/"trials"/"comparison.json"
    if not path.is_file():
        return {}
    comparison = read(path)
    if "trial-01" in comparison["unresolved"] or "trial-01" not in comparison["records"]:
        return {}
    a,b = [comparison["records"][name]["samples"] for name in (comparison["baseline"],"trial-01")]
    area = first["estimated_compact_added_mm2"]
    predicted = math.fsum(area.values())
    def delta(prefix):
        return math.fsum(b[prefix+n][-1]-a[prefix+n][-1] for n in area)
    actual = delta("area_mm2/")
    result = dict(predicted_mm2=predicted,reported_mm2=actual,area_change_mm2=actual-predicted,
                  plate_change_pF=delta("plate_pF/"),net_loss_change_uW=delta("loss_W/")*1e6)
    if control:
        if sha(path)!=control["comparison_sha256"]:
            raise ValueError("bore control used different trials")
        def clipped(name):
            probe = control["boards"][name]["probes"][-1]
            if probe["nm"]!=ERRORS_NM[-1]:
                raise ValueError("unexpected curve tolerance")
            return math.fsum(probe["clipped"][net]["area_mm2"] for net in area)
        corrected = clipped("trial-01")-clipped(comparison["baseline"])
        result.update(clipped_mm2=corrected,clipped_change_mm2=corrected-predicted)
    return result


def case(key,info,root,other,receipts,control=None):
    a,b = root/key,other/key
    before,after = (d.summarize(key,info,path) for path in (a,b))
    if [r["receipt_sha256"] for r in (before,after)]!=receipts:
        raise ValueError("changed release evidence")
    (old,prior),(report,card) = ((read(p/"request.json"),read(p/"next.json")) for p in (a,b))
    extras,changed = exchange(old,prior,report,card)
    handle = card.get("trial",{}).get("limited_compact_additions",{}).get("id")
    paths = [p/"output.json" for p in (a,b)]
    if any(p.exists() for p in paths) and (not all(p.exists() for p in paths) or sha(paths[0])!=sha(paths[1])):
        changed["output"] = True
    check = areas(Path("starts")/key/d.BOARD,report,extras,handle) if extras else []
    first = report["assist"]["variants"][0] if extras else None
    duplicates = [[x["kind"],y["kind"]] for x in extras for y in old["assist"]["variants"]
                  if fixed(x["edit"],set())==fixed(y["edit"],set())]
    return dict(receipts=receipts,source=report["board_sha256"],baseline=len(old["assist"]["variants"]),
                changes=changed,extra=len(extras),areas=check,handle=handle,
                preview=preview_trade(check),prior_edits=duplicates,filled=filled_trade(b,first,control) if first else {},
                timing=[before["timing"],after["timing"]],rounding=precision(report,card),
                realized=realized(b,card,report))


def paired(records):
    """Keep per-start deltas paired, including starts that never call the editor."""
    columns = defaultdict(list)
    for row in records:
        a,b = row["timing"]
        if [s["task"] for s in a]!=[s["task"] for s in b]:
            continue
        for group in ("request","next","editor_free","host","all"):
            def selected(steps):
                return [s for s in steps if group=="all" or group==s["task"]
                        or (group=="editor_free" and s["task"]!="host")]
            if not selected(a):
                continue
            for key in ("wall_s","cpu_s","output_B","max_rss_KiB"):
                combine = max if key=="max_rss_KiB" else sum
                columns[group+"/"+key].append([combine(s[key] for s in selected(t)) for t in (a,b)])
        columns["visible_B"].append([d.totals(t)["compact_B"] for t in (a,b)])
    return {key:dict(before=stats(x for x,y in pairs),after=stats(y for x,y in pairs),
                     delta=stats(y-x for x,y in pairs),delta_total=sum(y-x for x,y in pairs))
            for key,pairs in columns.items()}


def summary(rows):
    values = list(rows.values())
    extras = [v for v in values if v["extra"]]
    options = [r for v in extras for r in v["areas"][1:]]
    chosen = [r for r in options if r["shown"]]
    observations = [v["realized"] for v in values if v["realized"]]
    errors = defaultdict(list)
    for obs in observations:
        for metric,item in obs["estimates"].items():
            if item["relative_error"] is not None:
                errors[metric].append(item["relative_error"])
    return dict(starts=len(values),extended=len(extras),baseline=sum(r["baseline"] for r in values),
                changes={k:v["changes"] for k,v in rows.items() if v["changes"]},
                prior_edits={k:v["prior_edits"] for k,v in rows.items() if v["prior_edits"]},
                modes=Counter(r["kind"] for r in options),shown=Counter(r["kind"] for r in chosen),
                measured_intermediate=sum(r["intermediate"] for r in chosen),
                max_abs_mm2=max((r["max_abs_mm2"] for r in options),default=None),
                preview={k:stats(r["preview"][k] for r in extras if k in r["preview"])
                         for k in ("area_fraction","forecast_area_fraction","loss_gain_fraction")},
                after_fill_abs_mm2=stats(abs(r["filled"]["area_change_mm2"]) for r in extras if r["filled"]),
                after_clip_abs_mm2=stats(abs(r["filled"]["clipped_change_mm2"]) for r in extras
                                         if "clipped_change_mm2" in r["filled"]),
                timings=dict(all=paired(values),extended=paired(extras),
                             unchanged=paired([r for r in values if not r["extra"]])),
                default_errors={metric:stats(seq) for metric,seq in errors.items()})


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out",type=Path)
    p.add_argument("--before",required=True,type=Path)
    args = p.parse_args()
    replay = args.out/"replay.json"
    report = read(replay)
    jobs = d.plans()
    if (report["pending"] or set(report["records"])!=jobs.keys()
            or report["plans"]!=[sha(f/"plan.json") for f in (args.before,args.out)]):
        raise ValueError("incomplete or unrelated replay")
    for folder in (args.before,args.out):
        plan = d.checked_plan(folder,jobs)
        if plan.get("switches") or not plan["host_next"]:
            raise ValueError("expected default two-choice workflow")
    control = args.out/"driver8-bores.json"
    bore = read(control)["records"] if control.exists() else {}
    rows = {key:case(key,info,args.before,args.out,report["records"][key]["receipts"],bore.get(key))
            for key,info in jobs.items()}
    totals = summary(rows)
    save(args.out/"driver8-switch.json",dict(replay_sha256=sha(replay),curve_nm=ERRORS_NM,
                                              bores_sha256=sha(control) if control.exists() else None,
                                              records=rows,summary=totals))
    print({k:v for k,v in totals.items() if k not in ("timings","default_errors")})


if __name__=="__main__":
    main()
