# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Recover spoke access by moving a bundle of parallel host tracks together."""
from pathlib import Path
import shutil

import numpy as np
import shapely as sh

from haslam.board import pcbnew_io
from haslam.board.kicad_file import load
from . import critical_write as writer, drc, pairs, thermal_close as thermal
from .critical_recheck import pad_poly
from .host_close import core_zones, lost_core, open_counts


def proposals(board, failures, protected=()):
    """Preserve endpoints and widths. Try common obstructions first."""
    lines = [(t,sh.LineString([t.start,t.end])) for t in board.tracks
             if not t.locked and not t.mid and t.net and t.net not in protected]
    scored = []
    # Reject obvious collisions before a full project refill. Pair rules
    # and all other constraints still go through KiCad.
    pads = {}
    for f in getattr(board,"footprints",()):
        for p in f.pads:
            for layer in board.stackup.copper:
                if layer in p.layers or "*.Cu" in p.layers:
                    pads.setdefault(layer,[]).append((p.net,pad_poly(f,p,layer)))
    for t,line in lines:
        for net,layer,pad,width,gap,web in failures:
            if t.layer != layer or t.net == net or line.length <= 2*gap:
                continue
            reach = gap+web+width/2+t.width/2
            if line.distance(pad) >= reach:
                continue
            axis = (np.asarray(t.end)-t.start)/line.length
            normal = np.array([-axis[1],axis[0]])
            if normal @ (np.array(pad.centroid.coords[0])-t.start) > 0:
                normal = -normal
            if min(sh.Point(end).distance(pad) for end in line.coords) <= line.distance(pad)+1e-6:
                continue
            count = sum(n==net and l==layer and line.distance(g)<reach and
                        normal @ (np.array(g.centroid.coords[0])-t.start)<0
                        for n,l,g,*_ in failures)
            scored.append((-count,line.distance(pad),t.uuid,t,line,normal,gap,web))
    tried = set()
    for _,_,_,t,line,normal,gap,web in sorted(scored,key=lambda q:q[:3]):
        group = [(t,line)]
        for other,side in lines:
            if other.layer!=t.layer or other.net==t.net or side.length<line.length:
                continue
            if abs(normal @ (np.array(other.end)-other.start))>1e-6:
                continue
            if normal @ (np.array(other.start)-t.start)>0 and side.distance(line)<2*(gap+web):
                group.append((other,side))
        group.sort(key=lambda q:normal @ (np.array(q[0].start)-t.start))
        key = tuple(x.uuid for x,_ in group),tuple(normal)
        if key in tried:
            continue
        tried.add(key)
        for distance in (gap,gap+web):
            additions = []
            for k,(item,segment) in enumerate(group):
                a,b = np.asarray(segment.coords)
                u = (b-a)/segment.length
                # Leave a little more room for each subsequent bend.
                d = distance + k*web/2
                if segment.length <= 2*d + item.width:
                    break
                points = [a,a+d*(normal+u),b+d*(normal-u),b]
                path = sh.LineString(points)
                if any(net!=item.net and path.distance(land)<item.width/2
                       for net,land in pads.get(item.layer,())):
                    break
                additions.extend(dict(net=item.net,layer=item.layer,width=item.width,
                                      a=list(x),b=list(y)) for x,y in zip(points,points[1:]))
            else:
                yield key[0], additions


def challenge(source, target, wd, seconds):
    """Reopen every changed board. Preserve old routing outside the transaction."""
    wd = Path(wd)
    base = drc.stage_board(source,source,wd/"base")
    before = drc.run(base,wd/"before.json",cache=False)
    trials = []
    result = dict(kept=False,trials=trials)
    if open_counts(before) or not all(v["type"]=="starved_thermal" for v in drc.errors(before)):
        return result
    old = load(base)
    info = pcbnew_io.export_dsn(base,wd/"base.dsn")
    zones = pcbnew_io.zone_fills(base)["zones"]
    if not core_zones(zones):
        return result
    failures = []
    for pad,z,l,g,_ in thermal._thermal(before,info,zones):
        width,gap,web = thermal._zone_rules(z,l,g,info)
        width,gap = pad.get("spoke_width") or width,pad.get("thermal_gap") or gap
        if all(x and x>0 for x in (width,gap,web)):
            failures.append((z["net"],l,g,width,gap,web))
    best = len(drc.errors(before))
    protected = {n for pair in pairs.detect(old) for n in (pair.p,pair.n)}
    text = base.read_text(encoding="utf8")
    segments = writer.routing(text)
    for removed,added in proposals(old,failures,protected):
        if len(trials)>=2*len(failures) or seconds<=0:
            break
        folder = wd/str(len(trials))
        path = drc.stage_board(base,base,folder)
        data = text
        for seg in reversed(segments):
            if seg["uuid"] in removed:
                data = data[:seg["start"]] + data[seg["end"]:]
        path.write_text(data,encoding="utf8")
        with writer.seeded_uuids(writer.uuid_seed("thermal_shift",data.encode())):
            writer.append_items(path,path,tracks=[(x["net"],x["layer"],x["width"],x["a"],x["b"],
                                                    writer.new_uuid(),False) for x in added])
        row = dict(moved=len(removed),added=len(added),nets=sorted({x["net"] for x in added}))
        trials.append(row)
        candidate = load(path)
        original = {t.uuid:t for t in old.tracks+old.vias}
        revised = {t.uuid:t for t in candidate.tracks+candidate.vias}
        if (old.footprints!=candidate.footprints or old.zones!=candidate.zones or
                original.keys()-revised.keys()!=set(removed) or
                len(revised.keys()-original.keys())!=len(added) or
                any(revised.get(k)!=v for k,v in original.items() if k not in removed)):
            row["reason"]="unrelated geometry changed"
            continue
        check = drc.run(path,folder/"check.json",cache=False)
        row.update(drc.summary(check))
        if not thermal._improved(before,check):
            continue
        if drc.errors(check):
            follow = thermal.challenge(path,folder/"linked.kicad_pcb",folder,phase_seconds=seconds)
            row["spokes"] = follow
            if follow["kept"]:
                (folder/"linked.kicad_pcb").replace(path)
                check = drc.run(path,folder/"final.json",cache=False)
        count = len(drc.errors(check))
        if count>=best or not thermal._improved(before,check):
            continue
        if lost_core(zones,pcbnew_io.zone_fills(path)["zones"]):
            row["reason"]="held fill loss"
            continue
        shutil.copy2(path,target)
        best = count
        result.update(kept=True,chosen=len(trials)-1,remaining=count)
        if not count:
            break
    return result
