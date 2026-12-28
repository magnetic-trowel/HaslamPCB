# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Native integer projection control for drilled copper after union.

The earlier 0.5.4 check cut drills in pads and vias only. A zone or a
stroke unioned with a pad can cover its hole again. Compare both treatments
on the same saved polygons at the same two curve tolerances, without a save,
refill or solve. The separate rank command reads the installed kit only.
"""
import argparse
from collections import Counter, defaultdict
from copy import deepcopy
import math
from pathlib import Path

import driver8 as d
from driver8_faces import copper, ERRORS_NM, material, plate
from driver8_face_rank import signals
from fixtures8 import read, save, sha


def masks(k, board, layers, error):
    """Use native holes, including slot shapes and the actual via spans."""
    bores = {l:k.SHAPE_POLY_SET() for l in layers}
    for component in board.GetFootprints():
        for pad in component.Pads():
            if pad.GetDrillSize().x:
                hole = k.SHAPE_POLY_SET()
                pad.TransformHoleToPolygon(hole,0,error,k.ERROR_INSIDE)
                for l in layers:
                    bores[l].Append(hole)
    for obj in board.GetTracks():
        if isinstance(obj,k.PCB_VIA):
            hole = k.SHAPE_POLY_SET()
            obj.GetEffectiveHoleShape().TransformToPolygon(hole,error,k.ERROR_INSIDE)
            for l in layers:
                if obj.IsOnLayer(l):
                    bores[l].Append(hole)
    for holes in bores.values():
        holes.Simplify()
    return bores


def faces(k, metals, layers, compact, dielectric):
    """Project both opposing faces after applying the same bore treatment."""
    data = {}
    for source in compact:
        areas,overlap = [],defaultdict(list)
        for layer,other in zip(layers,reversed(layers)):
            if source not in metals[layer]:
                continue
            active = metals[layer][source]
            areas.append(active.Area()/1e12)
            for n,shape in metals[other].items():
                if n==source:
                    continue
                cross = k.SHAPE_POLY_SET()
                cross.BooleanIntersection(active,shape)
                if cross.Area()>0:
                    overlap[n].append(cross.Area()/1e12)
        if not areas:
            raise ValueError("no native switch metal")
        pairs = {n:dict(mm2=math.fsum(v),pF=plate(math.fsum(v),dielectric)) for n,v in overlap.items()}
        data[source] = dict(area_mm2=math.fsum(areas),facing=pairs)
    return data


def measure(path, compact):
    import pcbnew as k
    board = k.LoadBoard(str(path))
    layers = list(board.GetEnabledLayers().CuStack())
    if len(layers)!=2:
        raise ValueError("this campaign verifies two-layer boards only")
    material_info = material(path.read_text(),board.GetDesignSettings().GetBoardThickness()/1e6)
    probes = []
    for error in ERRORS_NM:
        metals = copper(k,board,layers,error)
        bores = masks(k,board,layers,error)
        raw = faces(k,metals,layers,compact,material_info)
        for layer,nets in metals.items():
            for shape in nets.values():
                shape.BooleanSubtract(bores[layer])
        clipped = faces(k,metals,layers,compact,material_info)
        probes.append(dict(nm=error,primitive=raw,clipped=clipped))
    return dict(board_sha256=sha(path),dielectric=material_info,probes=probes)


def analyze(folder, receipt):
    comparison = folder/"trials"/"comparison.json"
    if not comparison.is_file():
        return
    if receipt["files"]["trials/comparison.json"]!=sha(comparison):
        raise ValueError("changed measurements")
    records = read(comparison)["records"]
    compact = sorted(set().union(*(r.get("facing",{}) for r in records.values())))
    if not compact:
        return
    boards = {}
    for name,row in records.items():
        path = folder/"trials"/name/d.BOARD
        if sha(path)!=row["board_sha256"]:
            raise ValueError("changed comparison board")
        boards[name] = measure(path,compact)
    return dict(boards=boards,comparison_sha256=sha(comparison))


def projected(records, native, index, label):
    """Rebuild gross area and both per-pair and aggregate facing evidence."""
    result = deepcopy(records)
    for name,row in result.items():
        probe = native[name]["probes"][index][label]
        for net,item in probe.items():
            row["samples"]["area_mm2/"+net] = [item["area_mm2"]]
            row["facing"][net] = item["facing"]
            for prefix,unit in (("overlap_mm2/","mm2"),("plate_pF/","pF")):
                row["samples"][prefix+net] = [math.fsum(v[unit] for v in item["facing"].values())]
        for key in list(row["samples"]):
            if key.startswith(("facing_mm2/","facing_pF/")):
                del row["samples"][key]
    return result


def changes(trade, a, b):
    """Report changed card signals separately from ranking and absolute metrics."""
    left,right = [signals(trade,v) for v in (a,b)]
    fields = {k:[v,right[k]] for k,v in left.items() if v!=right[k]}
    rows = []
    for name in a["records"]:
        if name==a["baseline"]:
            continue
        x,y = [d.directions(v["records"][v["baseline"]]["samples"],v["records"][name]["samples"])
               for v in (a,b)]
        for k in sorted(x.keys()|y.keys()):
            if x.get(k)!=y.get(k):
                rows.append([name,k,x.get(k),y.get(k)])
    return dict(fields=fields,directions=rows)


def sensitivity(trade, source, boards):
    reference = source["baseline"]
    def rank(records):
        return trade.rank(records,reference,prefer=source["prefer"])
    initial = rank(source["records"])
    if signals(trade,initial)!=signals(trade,source):
        raise ValueError("cannot reproduce original decision")
    scenarios = {}
    for index,error in enumerate(ERRORS_NM):
        a,b = [rank(projected(source["records"],boards,index,k)) for k in ("primitive","clipped")]
        detail = {}
        for name in source["records"]:
            net = {}
            for axis,old in a["records"][name]["samples"].items():
                if axis.startswith(("area_mm2/","plate_pF/","overlap_mm2/")):
                    key = axis.split("/",1)[1]
                    left = source["records"][name]["samples"][axis][0]
                    right = b["records"][name]["samples"][axis][0]
                    net.setdefault(key,{})[axis.split("/",1)[0]] = [left,old[0],right]
            detail[name] = net
        scenarios[error] = dict(native_only=changes(trade,a,b),combined=changes(trade,initial,b),metrics=detail)
    return scenarios


def run(host, partial):
    jobs = d.plans()
    d.checked_plan(host,jobs)
    rows = {}
    for key,info in jobs.items():
        folder = host/key
        if partial and not (folder/"receipt.json").exists():
            continue
        receipt = d.summarize(key,info,folder)
        if item := analyze(folder,receipt):
            rows[key] = item
    path = host/("partial-driver8-bores.json" if partial else "driver8-bores.json")
    save(path,dict(plan_sha256=sha(host/"plan.json"),records=rows,errors_nm=ERRORS_NM))
    print(len(rows),"starts",sum(len(x["boards"]) for x in rows.values()),"layouts")


def rank(host, partial):
    from haslam_review.review import trade, __version__
    base = "partial-driver8-bores" if partial else "driver8-bores"
    path = host/(base+".json")
    study = read(path)
    if study["plan_sha256"]!=sha(host/"plan.json") or study["errors_nm"]!=list(ERRORS_NM):
        raise ValueError("changed study")
    rows,totals = {},{}
    for key,item in study["records"].items():
        folder = host/key
        p = folder/"trials"/"comparison.json"
        if sha(p)!=item["comparison_sha256"] or read(folder/"request.json")["solver_version"]!=__version__:
            raise ValueError("use the original evidence and wheel")
        detail = rows[key] = sensitivity(trade,read(p),item["boards"])
        for error,scenarios in detail.items():
            for field in ("native_only","combined"):
                counts = totals.setdefault(str(error)+"/"+field,Counter())
                counts.update(scenarios[field]["fields"].keys())
                counts["directions"] += len(scenarios[field]["directions"])
                counts["cases"] += 1
    save(host/(base+"-rank.json"),dict(wheel=__version__,evidence_sha256=sha(path),records=rows,counts=totals))
    print(totals)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("host",type=Path)
    p.add_argument("--rank",action="store_true")
    p.add_argument("--partial",action="store_true")
    args = p.parse_args()
    (rank if args.rank else run)(args.host,args.partial)


if __name__=="__main__":
    main()
