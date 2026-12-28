# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Rebuild saved sweep areas and facing pairs with KiCad integer polygons.

    "$HASLAM_KICAD_PYTHON" -B driver8_sweep_surface.py sweep10 sweep10-replay11 sweep10-native11.json

Read only. No refill or electrical solve. Match each physical layout by hash.
"""
import argparse
from collections import Counter,defaultdict
import math
from pathlib import Path
from statistics import median

from driver8_bores import measure
from fixtures8 import read, save, sha


AXES = ("area_mm2","overlap_mm2","plate_pF")


def totals(probe):
    result = probe["clipped"]
    for item in result.values():
        pairs = item["facing"].values()
        item["overlap_mm2"] = math.fsum(p["mm2"] for p in pairs)
        item["plate_pF"] = math.fsum(p["pF"] for p in pairs)
    return result


def collect(source, review):
    records,ratios,hashes = {},{},{}
    errors,materials = defaultdict(list),Counter()
    for key in read(source/"plan.json")["keys"]:
        folder = source/key
        roles = read(folder/"request.json")["assist"]["policy"]["compact_nets"]
        card = read(folder/"next.json")["trial"]
        middle = card.get("limited_compact_additions",{}).get("id")
        actions = read(folder/"trials/result.json")["rows"]
        archive = review/key/"comparison.json"
        hashes[key] = sha(archive)
        report = read(archive)
        if actions.keys()!=report["records"].keys() or report["unresolved"]:
            raise ValueError("incomplete saved sweep for "+key)
        layouts = records[key] = {}
        for label,action in actions.items():
            observed = report["records"][label]
            if set(observed.get("facing",{}))!=set(roles):
                raise ValueError("missing or extra compact source")
            path = folder/"trials"/label/"board.kicad_pcb"
            data = measure(path,roles)
            if data["board_sha256"]!=observed["board_sha256"]:
                raise ValueError("source hash mismatch")
            samples = {probe["nm"]:totals(probe) for probe in data.pop("probes")}
            materials[data["dielectric"]["source"]] += 1
            native = samples[100]
            record = layouts[label] = dict(data,kind=action["kind"],id=action.get("id"),
                middle=bool(middle and middle==action.get("id")),native=native,coarse=samples[1000],reported={})
            for net,row in native.items():
                ref = record["reported"][net] = {a:observed["samples"][a+"/"+net][0] for a in AXES}
                ref["facing"] = observed["facing"][net]
                for axis in AXES:
                    errors[axis].append(abs(row[axis]-ref[axis]))
                for target in row["facing"].keys()|ref["facing"].keys():
                    for unit in ("mm2","pF"):
                        values = [v["facing"].get(target,{unit:0.})[unit] for v in (row,ref)]
                        errors["facing_"+unit].append(abs(values[1]-values[0]))
        base = layouts[report["baseline"]]["native"]
        for row in layouts.values():
            row["delta"] = {n:{a:v[a]-base[n][a] for a in AXES} for n,v in row["native"].items()}
        if middle:
            mid, = (r for r in layouts.values() if r["middle"])
            full, = (r for r in layouts.values() if r["id"]==card["id"])
            held, = (r for r in layouts.values() if r["kind"]=="switch-held")
            def area(item):
                return math.fsum(v["area_mm2"] for v in item["delta"].values())
            m,f,h = map(area,(mid,full,held))
            ratios[key] = dict(middle_mm2=m,full_mm2=f,held_mm2=h,
                               fraction=m/f if f else None,vs_held=(m-h)/(f-h) if f!=h else None)
    summary = dict(starts=len(records),layouts=sum(map(len,records.values())),switch_starts=len(ratios),
                   materials=materials,abs_error={k:dict(n=len(v),median=median(v),max=max(v)) for k,v in errors.items()},
                   median_fraction=median(r["fraction"] for r in ratios.values() if r["fraction"] is not None),
                   median_vs_held=median(r["vs_held"] for r in ratios.values() if r["vs_held"] is not None))
    return dict(records=records,summary=summary,ratios=ratios,comparison_sha256=hashes,
                plan_sha256=sha(source/"plan.json"),tolerance_nm=dict(native=100,coarse=1000))


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("source","review","out"):
        parser.add_argument(field,type=Path)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("provide a new output path")
    result = collect(args.source,args.review)
    save(args.out,result)
    print(result["summary"],sha(args.out))
