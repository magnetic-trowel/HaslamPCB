# SPDX-License-Identifier: GPL-3.0-or-later
"""Check saved and refilled support before comparing routed copper."""
from collections import Counter, defaultdict
from pathlib import Path
import os

import shapely as sh
from experiment9 import PCB, execute, files, native, read, save, sha
from haslam.review.dc import Snapshot
from haslam.review.summary import digest

SNAP = Path(__file__).resolve().parents[2]/"r10/referee/snapshot10.py"


def union(rows):
    material = {}
    for row in rows:
        key = row["uuid"],row["layer"],row["net"]
        if key in material or not key[0]:
            raise ValueError("ambiguous zone identity")
        shapes = []
        for rings in row["polygons_nm"]:
            outside,*holes = rings
            g=sh.Polygon(outside,holes)
            if not g.is_valid:
                raise ValueError("invalid native polygon")
            shapes.append(g)
        material[key]=sh.union_all(shapes)
    return material


def summarize(s, original, refill):
    if original["opens"] or refill["opens"]:
        raise ValueError("native pad disconnection")
    actual, saved = union(original["zones"]), union(refill["zones"])
    if saved.keys()!=actual.keys() or any(not saved[k].equals(v) for k,v in actual.items()):
        raise ValueError("native saved and refilled shapes differ")
    lookup = {(r.zone,r.layer,r.net):r for r in s.saved.layers}
    if lookup.keys()!=saved.keys() or len(lookup)!=len(s.saved.layers):
        raise ValueError("zone identities differ")
    missing, overlaps, absent = [], [], []
    assembled = defaultdict(list)
    for key, g in actual.items():
        uid, layer, net = key
        r = lookup[key]
        if r.status!="saved_unverified":
            missing.append(dict(net=net,layer=layer,status=r.status))
        if g.is_empty:
            if r.status!="absent" or r.polygons:
                raise ValueError("unexpected empty native zone")
            absent.append(dict(id=uid,net=net,layer=layer))
        elif not r.polygons:
            raise ValueError("unreadable nonempty saved copper")
        assembled[net,layer].append(g)
    for (net,layer),g in assembled.items():
        if len(g)<2:
            continue
        # Shared same-net metal, not a second heat path. An empty island is
        # physically different from a same-net island merged into its neighbour.
        area = sh.union_all(g).area
        overlaps.append(dict(net=net,layer=layer,zones=len(g),active=sum(not x.is_empty for x in g),
                             union_mm2=area/1e12,overlap_mm2=max(0.,sum(p.area for p in g)-area)/1e12))
    stamp = dict(board_sha256=s.saved.board_sha256,fill_inputs_sha256=digest(s.saved.inputs),
                 refilled=True,producer="KiCad readback and independent refill comparison")
    if absent:
        stamp["empty_zone_layers"]=absent
        s.with_refill(stamp)
    return dict(stamp=stamp,fast_warnings=missing,same_net=overlaps)


def readback(d, source, refilled):
    before = [files(p) for p in (source,refilled)]
    out=d/"images.json"
    r=execute(d,"readback",[os.environ["HASLAM_KICAD_PYTHON"],
        os.getenv("R12_SNAPSHOT",SNAP),out,source,refilled])
    if r["exit"] or before!=[files(p)for p in (source,refilled)]:
        raise ValueError("readback failed or changed files")
    proof=summarize(Snapshot(source), *read(out))
    proof.update(files=before,images_sha256=sha(out))
    save(d/"support.json",proof)
    return proof


def check_parent(d,source):
    import shutil
    d.mkdir(parents=True)
    p=d/PCB
    for ext in files(source):
        shutil.copyfile(source.with_suffix(ext),p.with_suffix(ext))
    command=[os.environ["HASLAM_KICAD_CLI"],"pcb","drc","--format","json",
             "--all-track-errors","-o","save.json",PCB]
    if execute(d,"initial",command)["exit"]:
        raise ValueError("parent DRC unavailable")
    raw=read(d/"save.json")
    counts=Counter(q["type"] for q in raw["violations"] if q["severity"]=="error")
    result=native(d,source)
    save(d/"native.json",result)
    if counts or raw["unconnected_items"] or not result["clear"]:
        raise ValueError("parent native check failed")
    return readback(d,source,p)
