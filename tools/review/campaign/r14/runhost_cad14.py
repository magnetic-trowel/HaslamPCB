# SPDX-License-Identifier: GPL-3.0-or-later
"""Native geometry checks on private diagnostic copies, never write to inputs."""
from pathlib import Path
import hashlib
import json
import sys
import time

import pcbnew as k


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def read(p):
    return json.loads(p.read_bytes())


def save(p,x):
    with p.open("x") as stream:
        json.dump(x,stream,sort_keys=True,allow_nan=False)


def pose(f):
    return [f.GetPosition().x,f.GetPosition().y,round(f.GetOrientationDegrees()%360,9)]


def footprints(board):
    return {f.m_Uuid.AsString():[f.GetReference(),f.GetLayer(),pose(f),
            sorted((p.GetNumber(),p.GetNetname(),pose(p)) for p in f.Pads())]
            for f in board.GetFootprints()}


def copper(board):
    return [z for z in board.Zones() if not z.GetIsRuleArea()]


def zones(board):
    return sorted((z.GetNetname(),list(z.GetLayerSet().Seq()),bool(z.GetIsRuleArea()),
                   round(z.Outline().Area()/1e12,6)) for z in board.Zones())


def verify_poses(a,b):
    if footprints(a)!=footprints(b):
        raise ValueError("unaligned human footprint pose or pad geometry")


def prepare(data,dest):
    src = data/"human.kicad_pcb"
    blank = data/"start.kicad_pcb"
    reset = read(data/"reset.json")
    if digest(src)!=reset["original"] or digest(blank)!=reset["start"]:
        raise ValueError("stale inputs")
    original,control = k.LoadBoard(str(src)),k.LoadBoard(str(blank))
    a,b = footprints(original),footprints(control)
    free = set(reset["free"])
    if a.keys()!=b.keys() or len(a)!=len(original.GetFootprints()):
        raise ValueError("different footprints")
    poses = {}
    for uid,(ref,layer,(x,y,theta),pads) in a.items():
        if ([ref,layer]!=b[uid][:2] or [p[:2] for p in pads]!=[p[:2] for p in b[uid][3]] or
                (ref not in free and a[uid]!=b[uid])):
            raise ValueError("changed references, terminal identities or fixed anchors")
        if ref in free:
            poses[ref] = [x/1e6,y/1e6,theta]
    if poses.keys()!=free or control.GetTracks():
        raise ValueError("incomplete protocol")
    save(dest/"poses.json",dict(requested=poses))
    save(dest/"evidence.json",dict(human=digest(src),blank=digest(blank),free=len(free),
         footprints=len(a),initial_zones=zones(original),blank_zones=zones(control)))


def pour(data,dest):
    t=time.perf_counter()
    original = k.LoadBoard(str(data/"human.kicad_pcb"))
    control = k.LoadBoard(str(data/"start.kicad_pcb"))
    if copper(original):
        raise ValueError("existing human copper zone")
    zone, = copper(control)
    if zone.GetNetname()!="GND" or list(zone.GetLayerSet().Seq())!=[k.B_Cu]:
        raise ValueError("unexpected blank zone")
    # Normalize the old file format with the same writer and same project
    # first. Removing just the added zone must reproduce every object, independent of item ordering.
    baseline=dest/"normalized.kicad_pcb"
    k.SaveBoard(str(baseline),original,True)
    clone = k.Cast_to_ZONE(zone.Duplicate(False))
    clone.UnFill()
    clone.SetParent(original)
    clone.SetNet(original.FindNet("GND"))
    original.Add(clone)
    if not k.ZONE_FILLER(original).Fill(original.Zones()):
        raise ValueError("zone fill failed")
    pcb=dest/"board.kicad_pcb"
    k.SaveBoard(str(pcb),original,True)
    after=k.LoadBoard(str(pcb))
    verify_poses(original,after)
    only, = copper(after)
    if zones(after)!=zones(control) or not only.HasFilledPolysForLayer(k.B_Cu):
        raise ValueError("incorrect zone geometry")
    after.Remove(only)
    check=dest/"restored.kicad_pcb"
    k.SaveBoard(str(check),after,True)
    def canonical(path):
        wire = path.read_bytes()
        if not wire.rstrip().endswith(b"\n)"):
            raise ValueError("unknown native format")
        head,*items = wire.rstrip()[:-2].split(b"\n\t(")
        if not items:
            raise ValueError("no serialized native records")
        return hashlib.sha256(b"\n\t(".join([head]+sorted(items))).hexdigest()
    if canonical(baseline)!=canonical(check):
        raise ValueError("unexpected serialization or geometry change")
    save(dest/"audit.json",dict(normalized=canonical(baseline),restored=canonical(check),
                                 board=digest(pcb),seconds=time.perf_counter()-t))


if __name__=="__main__":
    mode,data,dest = sys.argv[1:]
    src,d = Path(data),Path(dest)
    if mode=="prepare":
        prepare(src,d)
    elif mode=="pour":
        pour(src,d)
    elif mode=="check":
        human=k.LoadBoard(str(src/"human.kicad_pcb"))
        staged=k.LoadBoard(str(d/"placed.kicad_pcb"))
        verify_poses(human,staged)
        result={"staged":digest(d/"placed.kicad_pcb")}
        if (d/"board.kicad_pcb").exists():
            board=k.LoadBoard(str(d/"board.kicad_pcb"))
            verify_poses(human,board)
            result.update(board=digest(d/"board.kicad_pcb"),zones=zones(board))
        save(d/"audit.json",result)
    else:
        raise ValueError("unknown diagnostic")
