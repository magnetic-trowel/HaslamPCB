# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Rebuild neighbor evidence on archived two-layer boards in KiCad integers.

No model, solver, refill or save. Inputs are original pad currents and
checks, not the reviewer's list of observed nets or its reported hotspots.
"""
import argparse
from collections import Counter, defaultdict
from pathlib import Path

import driver8 as d
from driver8_bores import masks
from driver8_faces import copper, ERRORS_NM, material, plate
from fixtures8 import read, save, sha


def roles(loads, checks, direct):
    compact = set(checks.get("compact_nets",[]))
    drives = set(loads) | compact
    named = set(checks.get("returns",{})) | set(checks.get("preserve_nets",[]))
    for loop in checks.get("loops",{}).values():
        nets = {leg[0] for leg in loop["drive"]}
        drives.update(nets)
        named.update(leg[0] for leg in loop.get("receiver",[]) if leg[0] not in nets)
    # Native comparisons have separate compact-source facing records.
    return drives if direct else drives-compact,drives,named


def geometry(path, context):
    import pcbnew as k
    board = k.LoadBoard(str(path))
    layers = list(board.GetEnabledLayers().CuStack())
    if len(layers)!=2:
        raise ValueError("this reference covers two-layer boards")
    names = {layer:board.GetLayerName(layer) for layer in layers}
    build = material(path.read_text(),board.GetDesignSettings().GetBoardThickness()/1e6)
    pads = defaultdict(set)
    for f in board.GetFootprints():
        for pad in f.Pads():
            if pad.GetAttribute()!=k.PAD_ATTRIB_NPTH and any(pad.IsOnLayer(l) for l in layers):
                pads[pad.GetNetname()].add(f.GetReference()+"."+pad.GetNumber())
    sources,driven,declared = context
    targets = (set(pads)-driven | declared)-{""}
    results = []
    for error in ERRORS_NM:
        metals = copper(k,board,layers,error)
        bores = masks(k,board,layers,error)
        for layer,nets in metals.items():
            for shape in nets.values():
                shape.BooleanSubtract(bores[layer])
        pairs = {}
        for layer,opposite in zip(layers,reversed(layers)):
            for sink in targets&metals[layer].keys():
                for source in sources&metals[opposite].keys()-{sink}:
                    area = k.SHAPE_POLY_SET()
                    area.BooleanIntersection(metals[layer][sink],metals[opposite][source])
                    mm2 = area.Area()/1e12
                    if mm2>0:
                        pair = sink,names[layer],source,names[opposite]
                        pairs[pair] = (mm2,plate(mm2,build))
        results.append(pairs)
    return pads,results


def measured(path, inputs, report):
    pads,raw = geometry(path,inputs)
    reported = {}
    for item in report.get("faces",[]):
        key = tuple(item[k] for k in ("net","layer","neighbor","opposite"))
        if key in reported:
            raise ValueError("duplicate face observation")
        reported[key] = item["mm2"],item["plate_pF"]
    for net,pins in report.get("contacts",{}).items():
        if sorted(pads[net])!=pins:
            raise ValueError("contacts disagree with the original pads")
    errors = Counter()
    union = set(reported).union(*raw)
    for pair in union:
        x = reported.get(pair,(0.,0.))
        y = raw[-1].get(pair,(0.,0.))
        errors["mm2"] = max(errors["mm2"],abs(x[0]-y[0]))
        if x[1] is not None:
            errors["pF"] = max(errors["pF"],abs(x[1]-y[1]))
    return dict(source=sha(path),count=len(reported),missing=sorted(raw[-1].keys()-reported.keys()),
                extra=sorted(reported.keys()-raw[-1].keys()),max_abs=errors),[reported,*raw]


def direction(a,b):
    if a==b:
        return "same"
    if not a or not b:
        return "new" if not a else "lost"
    return "increase" if b>a else "decrease"


def movement(first,second):
    rows = []
    for key in sorted(set().union(*first,*second)):
        before = [p.get(key,(0.,))[0] for p in first]
        after = [p.get(key,(0.,))[0] for p in second]
        signs = [direction(x,y) for x,y in zip(before,after,strict=True)]
        if all(x=="same" for x in signs):
            continue
        rows.append(dict(pair=list(key),directions=signs,before_mm2=before,after_mm2=after,
                         delta_mm2=[y-x for x,y in zip(before,after,strict=True)]))
    return rows


def visible(rows, card, contacts):
    """Check displayed numbers and named endpoints against unrounded observations."""
    changes = {tuple(r["pair"]):r for r in rows if r["directions"][0]!="same"}
    groups = {k[:2] for k in changes}
    shown = card.get("check_neighbors",[])
    if card.get("neighbor_count",len(shown))!=len(groups):
        raise ValueError("lost neighbor group")
    output = []
    for item in shown:
        net,layer = item["net"],item["layer"]
        known = contacts[net]
        if item["pads"]!=known[:len(item["pads"])] or item.get("pad_count",len(item["pads"]))!=len(known):
            raise ValueError("wrong receiver pins")
        if item.get("change_count",len(item["changes"]))!=sum(k[:2]==(net,layer) for k in changes):
            raise ValueError("lost neighbor change")
        for change in item["changes"]:
            key = net,layer,change["net"],change["layer"]
            row = changes[key]
            if (change["change"]!=row["directions"][0] or
                    change["delta_mm2"]!=float(format(row["delta_mm2"][0],".6g"))):
                raise ValueError("wrong signed area on card")
            output.append(list(key))
    return output


def run_case(paths, observations, roleset, baseline, cards, table=None):
    boards,samples = {},{}
    for name,path in paths.items():
        boards[name],samples[name] = measured(path,roleset,observations[name])
    cases = {}
    for name,current in samples.items():
        if name==baseline:
            continue
        rows = movement(samples[baseline],current)
        contacts = {**observations[baseline].get("contacts",{}),**observations[name].get("contacts",{})}
        brief = visible(rows,cards[name],contacts) if name in cards else []
        if table is not None:
            full = visible(rows,table[name],contacts)
            expected = [r["pair"] for r in rows if r["directions"][0]!="same"]
            if sorted(full)!=sorted(expected):
                raise ValueError("full table omitted a measured change")
            if name in cards:
                limited = cards[name].get("check_neighbors",[])
                if len(limited)>3 or any(len(r["changes"])>3 or len(r["pads"])>3 for r in limited):
                    raise ValueError("card exceeded the public display limit")
                groups = list(dict.fromkeys(tuple(p[:2]) for p in full))
                if list(dict.fromkeys(tuple(p[:2]) for p in brief))!=groups[:3]:
                    raise ValueError("card omitted the most prominent receiver")
        cases[name] = dict(changes=rows,shown=brief,has_card=name in cards)
    return dict(boards=boards,cases=cases)


def width(key,parent,root):
    brief = root/(key+"-next.json")
    report = root/(key+".json")
    request,card = read(report),read(brief)
    loads = read(Path("data")/key.rsplit("-",1)[0]/"loads.json")
    checks = read(Path("installed")/key/"checks.json")
    paths = {label:base/"starts"/key/d.BOARD for base,label in ((parent,"input"),(Path("."),"width"))}
    delta = request["change"]
    if (sha(paths["input"])!=delta["before_sha256"] or sha(paths["width"])!=request["board_sha256"]
            or request["board_sha256"]!=card["board_sha256"] or d._digest(loads)!=request["loads_sha256"]
            or d._digest(checks)!=request["checks_sha256"]):
        raise ValueError("wrong signed inputs for "+key)
    observations = dict(zip(paths,delta["neighbors"],strict=True))
    result = run_case(paths,observations,roles(loads,checks,True),"input",{"width":card})
    return dict(result,report_sha256=sha(report),card_sha256=sha(brief))


def comparison(folder,key,info):
    row = d.summarize(key,info,folder)
    f = folder/"trials"/"comparison.json"
    if not f.exists():
        return None
    q = read(f)
    cards = read(folder/"output.json")["decision"]
    original = read(folder/"request.json")
    values = read(Path("data")/info["board"]/"loads.json")
    checks = read(Path("installed")/key/"checks.json")
    if d._digest(values)!=original["loads_sha256"] or d._digest(checks)!=original["checks_sha256"]:
        raise ValueError("source inputs disagree with the comparison")
    paths = {name:folder/"trials"/name/d.BOARD for name in q["records"]}
    observations = {name:r.get("neighbors",{}) for name,r in q["records"].items()}
    selected = {cards[which]["choice"]:cards[which] for which in ("primary","alternative") if which in cards}
    table = read(folder/"trials"/"result.json")["table"]["rows"]
    result = run_case(paths,observations,roles(values,checks,False),q["baseline"],selected,table)
    return dict(result,receipt_sha256=row["receipt_sha256"])


def summary(data):
    boards = [b for v in data.values() for b in v["boards"].values()]
    cases = [c for v in data.values() for c in v["cases"].values()]
    all_rows = [r for c in cases for r in c["changes"]]
    shown = [r for c in cases for r in c["changes"] if r["pair"] in c["shown"]]
    hidden = [r for c in cases if c["has_card"] for r in c["changes"]
              if r["pair"] not in c["shown"] and r["directions"][0]!="same"]
    def counts(rows):
        return dict(n=len(rows),directions=Counter(r["directions"][0] for r in rows),
                    both=sum(len(set(r["directions"]))==1 for r in rows),
                    fine=sum(r["directions"][0]==r["directions"][-1] for r in rows),
                    largest_disputed_mm2=max((abs(r["delta_mm2"][0]) for r in rows
                                              if len(set(r["directions"]))!=1),default=0.),
                    max_delta_error=max((abs(r["delta_mm2"][0]-r["delta_mm2"][-1]) for r in rows),default=0.))
    return dict(starts=len(data),boards=len(boards),observations=sum(v["count"] for v in boards),
                missing=sum(len(v["missing"]) for v in boards),extra=sum(len(v["extra"]) for v in boards),
                max_error={k:max((v["max_abs"].get(k,0.) for v in boards),default=0.) for k in ("mm2","pF")},
                comparisons=len(cases),with_changes=sum(bool(c["changes"]) for c in cases),
                cards=sum(c["has_card"] for c in cases),cards_with_changes=sum(bool(c["shown"]) for c in cases),
                movement=counts(all_rows),shown=counts(shown),truncated=counts(hidden))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("--parent",type=Path,help="separate original campaign for the width comparison")
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--partial",action="store_true")
    args = p.parse_args()
    if args.parent:
        data = {f.stem:width(f.stem,args.parent,args.root)
                for f in sorted(args.root.glob("*.json")) if not f.stem.endswith("-next")}
    else:
        jobs = d.plans()
        d.checked_plan(args.root,jobs)
        data = {}
        for key,info in jobs.items():
            folder = args.root/key
            if args.partial and not (folder/"receipt.json").exists():
                continue
            if row := comparison(folder,key,info):
                data[key] = row
    totals = summary(data)
    save(args.out,dict(order=["reported",*ERRORS_NM],records=data,summary=totals))
    print(totals)


if __name__=="__main__":
    main()
