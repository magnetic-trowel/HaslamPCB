# SPDX-License-Identifier: GPL-3.0-or-later
"""Map actual planar copper added and displaced in every admitted intervention."""
from argparse import ArgumentParser
from collections import defaultdict
from math import isclose
from pathlib import Path

import shapely as sh

from copper21 import SUPPLY
from copper_results21 import (BOARDS, HERE, PARENTS, SEEDS, FAMILIES, bundle, check, digest, ledger,
                              read, stamp, verify_plan, write)
from copper_visual21 import (AXES, BRIGHT, COLORS, DEEP, GREEN, INK, MUTED, TITLE, canvas, csv_rows,
                             display_name, edit_counts, interval_text, label, paint, quantity,
                             range_of, range_precision, reason, rect, subset)



FOIL = "#79899a"
SOURCE = "#ffba41"
RECEIVER = "#f59ecb"
ADD = "#31efbe"
ADD_SOURCE = "#fff36a"
REMOVE = "#ff6059"
SUBSTRATE = "#0e2235"


def surface(snapshot):
    """Count overlapping same-net pads, tracks and zone fill only once on each layer."""
    shapes = defaultdict(list)
    for layer, parts in snapshot._shapes.items():
        for net, geometry, _ in parts:
            shapes[net, layer].append(geometry)
    return {k: sh.union_all(v) for k, v in shapes.items()}


def changes(old, new, layers, source, receiver, references):
    """Keep source and receiver zero-change rows as controls, even on unoccupied layers."""
    keys = {*old, *new, *((n, layer) for layer in layers for n in (source, receiver))}
    check(all(layer in layers for _, layer in keys), "layer mismatch")
    for key in sorted(keys, key=lambda x: (layers.index(x[1]), x[0])):
        net, layer = key
        original = old.get(key, sh.Polygon())
        edited = new.get(key, sh.Polygon())
        added, removed = edited.difference(original), original.difference(edited)
        check(isclose(original.area + added.area, edited.area + removed.area,
                      rel_tol=1e-10, abs_tol=1e-10), "invalid area balance")
        kind = ("supply" if net == source else "receiver" if net == receiver
                else "reference" if net in references else "other")
        item = dict(layer=layer, net=net, function=kind, before_mm2=original.area,
                    after_mm2=edited.area, added_mm2=added.area, removed_mm2=removed.area)
        yield item, added, removed


def path(geometry, color, left, top, scale):
    """Use physical coordinates with one isotropic scale for every view. Keep holes open."""
    if geometry.is_empty or geometry.area == 0:
        return ""
    if geometry.geom_type != "Polygon":
        return "".join(path(g, color, left, top, scale) for g in geometry.geoms)
    rings = []
    for ring in (geometry.exterior, *geometry.interiors):
        points = (f"{left + x*scale:.3f},{top + y*scale:.3f}" for x, y in ring.coords)
        rings.append("M" + " ".join(points) + "Z")
    return f'<path fill="{color}" fill-rule="evenodd" d="{"".join(rings)}"/>'


def maps(x, y, width, outline, layers, shapes, details, source, victim):
    x0, y0, x1, y1 = outline.bounds
    across = 2 if x1 - x0 < y1 - y0 else 1
    col = width // across
    scale = (col - 30) / (x1 - x0)
    height = round((y1 - y0) * scale) + 51
    body = []
    for i, layer in enumerate(layers):
        a, b = x + (i % across) * col, y + (i // across) * height
        coords = a + 15 - x0 * scale, b + 36 - y0 * scale, scale
        body += [label(a + 15, b + 26, layer, 20, INK, True), path(outline, SUBSTRATE, *coords)]
        for (net, face), shape in shapes.items():
            if face != layer:
                continue
            color = SOURCE if net == source else RECEIVER if net == victim else FOIL
            body.append(path(shape, color, *coords))
        added = 0.
        for item, gain, loss in details:
            if item["layer"] == layer:
                added += item["added_mm2"]
                body.append(path(loss, REMOVE, *coords))
        # A local pour may replace ground at identical XY coordinates.
        # Keep the new net visible and show the clearance cut around it.
        for item, gain, _ in details:
            if item["layer"] == layer:
                body.append(path(gain, ADD_SOURCE if item["net"] == source else ADD, *coords))
        if details:
            body.append(label(a + col - 15, b + 26, f"{added:.3f} mm² added", 18, MUTED, False, True))
    return body, y + ((len(layers) + across - 1) // across) * height


def measures(body, y, names, before, fields, roster, board, seed):
    """Show actual ranges and classify the whole matched comparison."""
    comparisons = {}
    for arm in names[1:]:
        if roster[arm]["usable"] != "True":
            continue
        rows = subset(fields, board, seed, before, arm)
        for side, key in (("before",before),("after",arm)):
            check(all(r[side + "_artifact"]==roster[key]["artifact"] and
                      r[side + "_file"]==roster[key]["saved"] and r[side + "_job"]==roster[key]["job"]
                      for r in rows.values()), "wrong comparison identity")
        comparisons[arm]=rows
    if comparisons and all(r["independent"] == "missing" for rows in comparisons.values() for r in rows.values()):
        body.append(label(32,y,"Primary field comparison held    ·    See the separate contact and field sensitivity panels for supported comparisons.",27,INK,True))
        return y+8
    palette = {"lower":(BRIGHT,GREEN),"higher":("#ffe8d9","#893904"),
               "mixed":("#fbf0c8","#70470c"),"missing":("#e8edf3","#496178")}
    body.append(label(32,y,"Field intervals and direction against the original route",30,INK,True))
    y+=22
    start,step=367,505
    for j,caption in enumerate(("Original route","Combined","Balanced","Guarded","Local supply")):
        x=start+j*step
        body.extend([rect(x,y,step-5,47,DEEP),label(x+13,y+32,caption,22,"white",True)])
    y+=52
    for axis,caption in AXES:
        body.extend([rect(32,y,start-37,44,"white"),label(44,y+29,caption,21,INK,True)])
        original={range_of(rows[axis],"shown_before") for rows in comparisons.values()}
        check(len(original)==1,"mixed parent evidence")
        spans={before:original.pop(),**{k:range_of(rows[axis],"shown_after") for k,rows in comparisons.items()}}
        factor,units=quantity(axis,list(spans.values()))
        digits=min(6,range_precision(list(spans.values()),factor))
        for j,arm in enumerate(names):
            x=start+j*step
            if arm not in spans:
                body.append(label(x+16,y+29,"Unavailable",21,MUTED))
                continue
            text=interval_text(spans[arm],factor,units,digits)
            sign="" if j==0 else comparisons[arm][axis]["independent"]
            bg,fg=palette.get(sign,("white",MUTED))
            body.extend([rect(x,y,step-5,44,bg),label(x+13,y+29,text,20 if len(text)<=26 else 17,INK),
                         label(x+step-19,y+29,"Held" if sign=="missing" else sign.capitalize(),
                               20,fg,sign in ("lower","higher"),True)])
        y+=48
    return y


def plate(board, seed, family, trials, fields, archive, inputs):
    from haslam_review.review.dc import Snapshot

    names = FAMILIES[family]
    roster = {r["arm"]:r for r in trials if (r["board"],int(r["seed"]))==(board,seed)}
    snaps = {}
    for arm in names:
        row=roster[arm]
        if row["usable"]!="True":
            continue
        item=archive[seed,arm]
        pcb=Path(item["file"])
        check(row["strict"]=="True" and row["saved"]==stamp(pcb)==item["sha256"]
              and row["artifact"]==digest(bundle(pcb)) and inputs[seed,arm]["job"]==row["job"],
              "changed route or checks")
        snaps[arm]=Snapshot(pcb)
    if len(snaps)<2:
        return None,[]
    probe,=read(HERE/"sources21.json")[board]["sources"]
    source,victim=SUPPLY[board],probe["victims"][0]
    original=surface(snaps[family])
    outline=sh.union_all(snaps[family].board.outline)
    layers=tuple(snaps[family].z)
    check(all(sh.equals(outline,sh.union_all(s.board.outline)) and tuple(s.z)==layers for s in snaps.values()),
          "board outline or layers changed")
    title=f"{TITLE[board]}   /   {seed}   ·   {display_name(family)}"
    width,step=2920,572
    body=[label(32,60,title,42,INK,True),
          label(33,105,"Actual refill changes from one routed file. View each layer from above at a common scale.",24,MUTED),
          label(width-38,59,f"Supply    {source}     ·     Charge probe    {probe['net']} → {victim}",22,INK,True,True),
          label(width-38,103,f"{len(layers)} layers    ·    Saved fill",22,MUTED,False,True),
          rect(30,134,width-65,60,SUBSTRATE)]
    for x,color,text in ((54,FOIL,"Other copper"),(530,SOURCE,"Supply"),(945,RECEIVER,"Receiver"),
                         (1385,ADD_SOURCE,"Added on supply"),(1895,ADD,"Added elsewhere"),(2480,REMOVE,"Removed")):
        body.extend([rect(x,153,26,23,color),label(x+42,174,text,23,"white",True)])
    areas=[]
    end=0
    for i,arm in enumerate(names):
        x=30+step*i
        row=roster[arm]
        desc=("Original route","Combined","Balanced","Guarded","Local supply")[i]
        body.extend([rect(x,211,step-6,58,COLORS[family] if not i else DEEP),
                     label(x+14,250,desc,28,"white",True)])
        if arm not in snaps:
            body.append(label(x+13,307,reason(row),22,MUTED))
            continue
        shapes=original if not i else surface(snaps[arm])
        edits=[] if not i else list(changes(original,shapes,layers,source,victim,probe["reference"]))
        views,bottom=maps(x,322,step-6,outline,layers,shapes,edits,source,victim)
        end=max(end,bottom)
        caption=edit_counts(row) if i else "Original copper"
        body.extend([rect(x,271,step-6,bottom-271+93,"white"),label(x+14,306,caption,20,MUTED),*views])
        if not i:
            first=f"Planar metal   {sum(g.area for g in shapes.values()):.3f} mm²"
            second="Each edit starts from this route."
        else:
            add,lost=(sum(v[k] for v,_,_ in edits) for k in ("added_mm2","removed_mm2"))
            gain=sum(v["added_mm2"] for v,_,_ in edits if v["net"]==source)
            back=sum(v["removed_mm2"] for v,_,_ in edits if v["net"]=="GND")
            first=f"Added    {add:.3f} mm²    ·    Removed    {lost:.3f} mm²"
            second=f"Supply +{gain:.3f} mm²    ·    GND cut {back:.3f} mm²"
            for v,_,_ in edits:
                if v["added_mm2"]+v["removed_mm2"]>0 or v["function"] in ("supply","receiver","reference"):
                    areas.append(dict(board=board,seed=seed,before=family,after=arm,
                                      before_artifact=roster[family]["artifact"],after_artifact=roster[arm]["artifact"],**v))
        body.extend([label(x+14,bottom+31,first,20,INK,True),label(x+14,bottom+65,second,20,MUTED)])
    y=measures(body,end+152,names,family,fields,roster,board,seed)
    for line in (
            "Planar unions count overlapping pads, tracks and zones once per net and layer. Vertical barrel surfaces are excluded. Very small differences can round to zero.",
            "Red shows removals where no new net covers them. Added metal is drawn on top. Removal totals include all displaced return fill.",
            "The supply and charge source can differ. A longer return path can offset supply gains even when connections are preserved.",
            "Lower or higher requires separation across all prescribed checks. Mixed includes conflicting directions and overlaps. A held comparison receives no credit.",
    ):
        y+=33
        body.append(label(34,y,line,22,MUTED))
    return canvas(width,y+36,title,body),areas


if __name__=="__main__":
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    parser.add_argument("out",type=Path)
    args=parser.parse_args()
    root=args.root.resolve()
    verify_plan(root)
    trials=csv_rows(args.out/"copper-trials.csv")
    fields=csv_rows(args.out/"copper-fields.csv")
    rows=[]
    for b in BOARDS:
        _,items,source=ledger(root,b)
        archive={(m["seed"],m["arm"]):m for m in items}
        for s in SEEDS:
            for parent in PARENTS:
                document,areas=plate(b,s,parent,trials,fields,archive,source)
                if document:
                    paint(document,args.out/f"{b}-{s}-{parent}-layers.svg")
                rows.extend(areas)
    if rows:
        write(args.out/"copper-area.csv",rows)
    print(len(rows),"saved area changes")
