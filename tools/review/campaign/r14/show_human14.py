# SPDX-License-Identifier: GPL-3.0-or-later
"""Replay supplementary field rows on the exact native-approved board artwork."""
from argparse import ArgumentParser
import csv
from math import isfinite
from pathlib import Path

from compare14 import PRIMARY, required_models, stamp, validated
from showcase14 import artwork, label, NAMES, paint, span

TABLE = "70f275b261247b1825f7380b54c94fd7cca7e49a22180de2a41096b3789b019a"


def interval(sample, key, method, human):
    rows = [r for r in sample if r["axis"].partition("/")[0] == key and
            (r["model"] == method if method != "fv" else r["model"] != "peec")]
    models = {v["model"] for v in rows}
    expected = {method} if method != "fv" else required_models("axes", key) - {"peec"}
    if (len(rows) != len(expected) or models != expected or len({v["axis"] for v in rows}) != 1
            or any(int(r["count"]) < 2 for r in rows)):
        raise ValueError("different ports or incomplete measurement")
    prefix = "human_" if human else "author_"
    lo, hi = min(float(r[prefix+"low"]) for r in rows), max(float(r[prefix+"high"]) for r in rows)
    if not 0 <= lo <= hi or not isfinite(hi):
        raise ValueError("invalid magnitude")
    return lo, hi


def paired(grade, data, seed, arms):
    """Prevent mixing two individually valid but differently supported comparisons."""
    if stamp(data) != TABLE:
        raise ValueError("different supplementary ledger")
    eligible = [r for r in validated(grade/"judgments.json")["records"]
                if r["strict"] and int(r["seed"]) == seed]
    board, = {r["board"] for r in eligible}
    reference, = [x for x in eligible if x["arm"] == "human"]
    with data.open(newline="") as f:
        records = [x for x in csv.DictReader(f) if x["seed"] == str(seed) and x["board"] == board]
    sources, supports = [], set()
    for arm in arms:
        r, = [x for x in eligible if x["arm"] == arm]
        sample = [x for x in records if x["arm"] == arm]
        if not sample or any(x["file_sha"] != r["file_sha"] or
                             x["human_sha"] != reference["file_sha"] or x["support"] != "paired"
                             for x in sample):
            raise ValueError("unverified source")
        peec, = {x["peec_mm"] for x in sample}
        fv, = {x["fv_mm"] for x in sample if "wall" in required_models("axes", x["axis"])}
        if any(x["fv_mm"] and x["fv_mm"] != fv for x in sample):
            raise ValueError("unmatched finite volumes")
        supports.add((peec, fv))
        sources.append((r, sample))
    if not 1 <= len(sources) <= 3 or len({r["file_sha"] for r, _ in sources}) != len(arms):
        raise ValueError("use one to three distinct drawings against the human")
    (peec, fv), = supports
    for grid in (peec, fv):
        if len({float(v) for v in grid.split()}) < 2:
            raise ValueError("insufficient grids")
    return sources, reference, board, (peec, fv), eligible


def render(grade, data, seed, arms):
    sources, human, board, (peec, fv), eligible = paired(grade, data, seed, arms)
    metrics = [("Loss", "dc_W", "peec", 1e3, "mW"),
               ("FV loss", "dc_W", "fv", 1e3, "mW"),
               ("Drop", "max_drop_V", "peec", 1e3, "mV"),
               ("Crowding", "concentration_A_mm2", "peec", 1, "A/mm²"),
               ("Drive L", "loop_H", "peec", 1e9, "nH"),
               ("Magnetic", "copper_mutual_H", "peec", 1e9, "nH"),
               ("Shared", "shared_ohm", "peec", 1e6, "µΩ"),
               ("Victim", "victim_F", "panel", 1e15, "fF"),
               ("Board rise", "thermal_rise_K", "steady", 1, "K")]
    columns = len(sources) + 1
    step = 544 if columns == 4 else 650
    width, height = columns*step+36, 1140
    figures = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
               f'<rect width="{width}" height="{height}" fill="#edf3f3"/>',
               label(30,44,"Published and generated copper",32,bold=True),
               label(width-30,44,f"{board.title()}  /  {seed}",24,right=True),
               label(30,83,"Supplementary human comparison   ·   Top copper in orange, bottom in cyan, components in white",21)]
    for i,(r,sample) in enumerate(sources+[(human, None)]):
        x = 30 + i*step
        w = step - 24
        origin = NAMES[r["arm"]]
        identical = {m for m, pair in PRIMARY.items() for v in eligible
                     if v["file_sha"] == r["file_sha"] and v["arm"] in pair}
        if len(identical) > 1:
            origin = " + ".join(m for m in PRIMARY if m in identical)
        figures.extend([f'<rect x="{x}" y="106" width="{w}" height="906" fill="white"/>',
                        label(x+17,145,origin,25,bold=True),
                        label(x+w-15,145,"strict",19,"#11654d",right=True),
                        f'<rect x="{x}" y="160" width="{w}" height="419" fill="#091826"/>'])
        svg = grade / "gallery/boards" / (r["artifact_sha"][:24]+".svg")
        figures.append(artwork(svg.read_text(encoding="utf8"),i,x+5,165,w-10,409))
        for j,(title,key,method,mult,unit) in enumerate(metrics):
            refs = {interval(s,key,method,True) for _,s in sources}
            original, = refs
            lo,hi = original if sample is None else interval(sample,key,method,False)
            places = 2 if r["arm"]=="human" and key=="shared_ohm" else 4
            value = span(lo*mult,hi*mult,unit,places)
            y = 617 + j*46
            figures.extend([label(x+17,y,title,21),label(x+w-15,y,value,22,bold=True,right=True)])
    notes = [f"PEEC pitches {' and '.join(peec.split())} mm. FV loss spans four contact models on {' and '.join(fv.split())} mm grids.",
             "Electrostatic coupling and steady board rise use the matched test sources. Transfer magnitudes are different risks.",
             "Earlier holds still count. Human copper uses the original plane policy. A different ground plane can change both loss and heat."]
    for i,note in enumerate(notes):
        figures.append(label(30,1049+34*i,note,18))
    return "".join(figures+["</svg>"])


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("grade", type=Path)
    parser.add_argument("values", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("seed", type=int)
    parser.add_argument("arms", nargs="+")
    args = parser.parse_args()
    paint(render(args.grade,args.values,args.seed,args.arms),args.out)
