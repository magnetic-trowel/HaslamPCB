# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Check saved two-layer facing metrics with KiCad's native integer geometry.

Run in each frozen R8 campaign root after driver8.py run:

    "$HASLAM_KICAD_PYTHON" -B driver8_faces.py host8-final

Use the package only to produce the original records. This check has no
reviewer or geometry-library imports. It performs no refill or board save.
"""
import argparse
from collections import Counter, defaultdict
from pathlib import Path
import re
from statistics import median
from time import perf_counter

from fixtures8 import read,save,sha


BOARD = "board.kicad_pcb"
ERRORS_NM = (1000,100)


def material(text, thickness_mm):
    """Read one dielectric, or reproduce the two-layer campaign assumption explicitly."""
    cores = re.findall(r'\(layer\s+"dielectric [^"]+"(.*?)\n\s*\)',text,re.S)
    if not cores:
        if "(stackup" in text:
            raise ValueError("unrecognized stackup")
        return dict(source="assumed",mm=thickness_mm-2*(.035+.010),er=4.5)
    core, = cores
    def number(field):
        value, = re.findall(r'\('+field+r'\s+([.0-9]+)\s*\)',core)
        return float(value)
    return dict(source="file",mm=number("thickness"),er=number("epsilon_r"))


def copper(k, board, layers, error):
    """Project board primitives and actual saved pours by layer and electrical net."""
    by_layer = defaultdict(dict)
    def add(net,layer,shape):
        metals = by_layer[layer]
        if net not in metals:
            metals[net] = k.SHAPE_POLY_SET()
        metals[net].Append(shape)

    def primitive(item):
        hole = k.SHAPE_POLY_SET()
        if isinstance(item,k.PAD):
            if item.GetAttribute()==k.PAD_ATTRIB_NPTH:
                return
            if item.GetDrillSize().x:
                item.TransformHoleToPolygon(hole,0,error,k.ERROR_INSIDE)
        elif isinstance(item,k.PCB_VIA):
            item.GetEffectiveHoleShape().TransformToPolygon(hole,error,k.ERROR_INSIDE)
        for layer in layers:
            if not item.IsOnLayer(layer):
                continue
            region = k.SHAPE_POLY_SET()
            item.TransformShapeToPolygon(region,layer,0,error,k.ERROR_INSIDE)
            if hole.OutlineCount():
                region.BooleanSubtract(hole)
            net = item.GetNetname() if hasattr(item,"GetNetname") else ""
            add(net,layer,region)

    for footprint in board.GetFootprints():
        for pad in footprint.Pads():
            primitive(pad)
        for drawing in footprint.GraphicalItems():
            if drawing.GetLayer() in layers:
                primitive(drawing)
    for obj in board.GetTracks():
        primitive(obj)
    for drawing in board.GetDrawings():
        if drawing.GetLayer() in layers:
            primitive(drawing)
    for zone in board.Zones():
        if zone.GetIsRuleArea():
            continue
        for layer in layers:
            if zone.IsOnLayer(layer) and zone.HasFilledPolysForLayer(layer):
                saved = k.SHAPE_POLY_SET(zone.GetFilledPolysList(layer))
                saved.Unfracture()
                add(zone.GetNetname(),layer,saved)
    for metals in by_layer.values():
        for region in metals.values():
            region.Simplify()
    return by_layer


def measure(path, compact):
    import pcbnew as k
    board = k.LoadBoard(str(path))
    layers = list(board.GetEnabledLayers().CuStack())
    if len(layers)!=2:
        raise ValueError("this verification corpus requires two copper layers")
    material_info = material(path.read_text(),board.GetDesignSettings().GetBoardThickness()/1e6)
    results = []
    for error in ERRORS_NM:
        metals = copper(k,board,layers,error)
        area = Counter()
        for source in compact:
            for layer,other in zip(layers,reversed(layers)):
                if source not in metals[layer]:
                    continue
                for net,g in metals[other].items():
                    if source==net:
                        continue
                    cross = k.SHAPE_POLY_SET()
                    cross.BooleanIntersection(metals[layer][source],g)
                    if cross.Area()>0:
                        area[source,net] += cross.Area()/1e12
        results.append(area)
    return material_info,results


def plate(area_mm2, dielectric):
    area_m2 = area_mm2*1e-6
    distance_m = dielectric["mm"]*1e-3
    return (8.8541878128e-12*dielectric["er"]*area_m2/distance_m)*1e12


def direction(before, after):
    if min(after)>max(before):
        return "higher"
    if max(after)<min(before):
        return "lower"
    return "same" if after==before else "overlap"


def compare(measured, reported, baseline):
    """Use the union of observed faces. A physically absent face contributes zero."""
    observed = {name:{(source,net):data for source,others in r["facing"].items()
                      for net,data in others.items()} for name,r in reported.items()}
    pairs = set().union(*[r.keys() for r in observed.values()],
                        *[r.keys() for _,members in measured.values() for r in members])
    rows = []
    for source,net in sorted(pairs):
        key = source,net
        data = {}
        for name,(dielectric,members) in measured.items():
            if source not in reported[name]["facing"]:
                raise ValueError("compact source not measured")
            item = observed[name].get(key,dict(mm2=0.,pF=0.))
            areas = [m[key] for m in members]
            data[name] = dict(mm2=item["mm2"],pF=item["pF"],native_mm2=areas,
                              native_pF=[plate(a,dielectric) for a in areas])
        old = data[baseline]
        for name,row in data.items():
            if name!=baseline:
                deltas = [x-y for x,y in zip(row["native_mm2"],old["native_mm2"],strict=True)]
                row.update(change=direction([old["mm2"]],[row["mm2"]]),
                           native_change=direction(old["native_mm2"],row["native_mm2"]),
                           native_delta_mm2=deltas,paired_change=direction([0.]*len(deltas),deltas))
        rows.append(dict(source=source,opposite=net,layouts=data))
    return rows


def analyze(folder,receipt):
    def checked(name):
        path = folder/name
        if sha(path)!=receipt["files"][name]:
            raise ValueError("changed saved evidence")
        return path
    request = read(checked("request.json"))
    compact = request["assist"]["policy"]["compact_nets"]
    if not receipt["selected"]:
        return dict(status=receipt["status"])
    if not compact:
        return dict(status="no_compact_nets")
    comparison = read(checked("trials/comparison.json"))
    measured,boards = {},{}
    for name,r in comparison["records"].items():
        path = checked("trials/"+name+"/"+BOARD)
        if sha(path)!=r["board_sha256"] or set(r["facing"])!=set(compact):
            raise ValueError("incorrect board or compact-net evidence")
        measured[name] = measure(path,compact)
        boards[name] = dict(sha256=r["board_sha256"],dielectric=measured[name][0])
    return dict(status="checked",boards=boards,
                pairs=compare(measured,comparison["records"],comparison["baseline"]))


def summarize(records):
    counts = Counter(x["status"] for x in records.values())
    boards = [b for r in records.values() for b in r.get("boards",{}).values()]
    pairs = [p for r in records.values() for p in r.get("pairs",[])]
    samples = [x for p in pairs for x in p["layouts"].values()]
    def spread(values):
        return dict(median=median(values),max=max(values)) if values else None
    def changes(key):
        return dict(Counter(s["change"]+" to "+s[key] for s in samples if "change" in s))
    return dict(starts=dict(counts),boards=len(boards),pairs=len(pairs),observations=len(samples),
                builds=dict(Counter(b["dielectric"]["source"] for b in boards)),
                direction=changes("native_change"),paired_direction=changes("paired_change"),
                unmatched_presence=sum(bool(r["mm2"])!=bool(r["native_mm2"][-1]) for r in samples),
                abs_area_mm2=spread([abs(r["mm2"]-r["native_mm2"][-1]) for r in samples]),
                abs_plate_pF=spread([abs(r["pF"]-r["native_pF"][-1]) for r in samples]),
                native_spread_mm2=spread([abs(r["native_mm2"][0]-r["native_mm2"][-1]) for r in samples]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host",type=Path)
    parser.add_argument("--partial",action="store_true")
    args = parser.parse_args()
    started = perf_counter()
    keys = read(args.host/"plan.json")["keys"]
    records,pending = {},[]
    for key in keys:
        folder = args.host/key
        path = folder/"receipt.json"
        if args.partial and not path.exists():
            pending.append(key)
            continue
        records[key] = dict(analyze(folder,read(path)),receipt_sha256=sha(path))
    data = dict(records=records,pending=pending,errors_nm=ERRORS_NM,summary=summarize(records),
                elapsed_s=perf_counter()-started)
    save(args.host/("partial-faces.json" if args.partial else "native-faces.json"),data)
    print(data["summary"],flush=True)


if __name__=="__main__":
    main()
