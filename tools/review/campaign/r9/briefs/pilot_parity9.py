# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent read-only geometry diagnostics for a frozen review campaign.

Run against saved boards and trusted native project rules. HaslamPCB's ranking
and cached loss estimates never enter these measurements. No geometry is edited.
"""
import argparse
from collections import Counter
from hashlib import sha256
import json
import math
import os
from pathlib import Path
from shutil import copyfile, which
import subprocess
import tempfile

from contracts import read, save


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def boards(campaign, case, config, arms=()):
    """Inspect every saved trial separately from the declared choice."""
    folder = Path(config["data"])
    start = campaign/"starts"/case/"board.kicad_pcb"
    if digest(start) != config["files"][".kicad_pcb"]:
        raise ValueError("campaign start hash changed")
    yield "start","start",True,start
    human = folder/"human.kicad_pcb"
    if human.is_file():
        yield "human","human",True,human
    ordinary = campaign/"ordinary"/case/"board.kicad_pcb"
    if ordinary.is_file():
        yield "ordinary","ordinary",True,ordinary
    available = sorted((p for p in campaign.iterdir() if (p/case/"trials").is_dir()),
                       key=lambda p:p.name)
    for arm in available:
        if arms and arm.name not in arms:
            continue
        trials = arm/case/"trials"
        if not (trials/"result.json").is_file():
            continue
        result = read(trials/"result.json")
        if result["parent_sha256"] != digest(start):
            raise ValueError(f"{arm.name} has a different starting layout")
        for label,path in result["boards"].items():
            board = (trials/path).resolve()
            if not board.is_relative_to(trials.resolve()):
                raise ValueError("unexpected trial location")
            if board.is_file():
                yield arm.name, label, label==result["selected"], board


def native(folder, pcb, cache):
    """Refill and native DRC in isolation, with rules independent of each candidate."""
    rules = {p.suffix:p for ext in (".kicad_pro",".kicad_dru")
             if (p:=folder/("reference"+ext)).is_file()}
    inputs = {".kicad_pcb":digest(pcb),**{k:digest(v) for k,v in rules.items()}}
    cli = which(os.environ["HASLAM_KICAD_CLI"])
    if not cli:
        raise ValueError("HASLAM_KICAD_CLI must resolve to an executable")
    options = ["pcb","drc","--refill-zones","--all-track-errors","--format","json"]
    key = sha256(json.dumps([inputs,digest(Path(cli)),options],sort_keys=True).encode()).hexdigest()
    memo = cache/(key+".json")
    if memo.exists():
        return read(memo)
    with tempfile.TemporaryDirectory(dir=cache) as d:
        p = Path(d)/"board.kicad_pcb"
        copyfile(pcb,p)
        for ext,ref in rules.items():
            copyfile(ref,p.with_suffix(ext))
        files = Path(d)/"drc.json"
        subprocess.run([cli,*options,"-o",files,p],
                       check=True,capture_output=True,timeout=150)
        report = read(files)
    issues = report["violations"]
    item = dict(files=inputs, opens=len(report["unconnected_items"]),
                errors=dict(Counter(i["type"] for i in issues if i["severity"]=="error")),
                warnings=dict(Counter(i["type"] for i in issues if i["severity"]!="error")))
    save(memo,item)
    return item


def refilled(folder, pcb, cache, native_result):
    """KiCad computes exact pour rings, including holes, on a private duplicate."""
    from haslam.board.pcbnew_io import zone_fills
    key=sha256(json.dumps(native_result["files"],sort_keys=True).encode()).hexdigest()
    memo=cache/(key+".fills.json")
    if not memo.is_file():
        with tempfile.TemporaryDirectory(dir=cache) as tmp:
            clone=Path(tmp)/"board.kicad_pcb"
            for ext, expected in native_result["files"].items():
                src = pcb if ext==".kicad_pcb" else folder/("reference"+ext)
                copyfile(src,clone.with_suffix(ext))
                if digest(clone.with_suffix(ext))!=expected:
                    raise ValueError("input changed during refill")
            save(memo,zone_fills(clone))
    return read(memo)["zones"]


def mechanics(board, reference, fixed):
    """Check a board against its own pinned terminal map and physical interfaces."""
    from shapely.ops import unary_union
    from haslam.board.transform import courtyard

    def devices(b):
        return {f.ref:(f.value,f.lib_id,sorted((p.number,p.net,p.shape,p.size,p.drill) for p in f.pads))
                for f in b.footprints}

    def anchors(b):
        return {f.ref:(f.x,f.y,f.rot%360,f.side) for f in b.footprints if f.ref in fixed}

    outline = unary_union(board.outline)
    before = anchors(reference)
    now = anchors(board)
    bodies, missing, overlaps, outside = [],[],[],[]
    for f in board.footprints:
        for side,kind in ((f.side,"own"), ("B" if f.side=="F" else "F","opposite")):
            polygons = courtyard(f,which=kind,deflate=0.005)
            if not polygons and kind=="own":
                missing.append(f.ref)
            if polygons:
                body = unary_union(polygons)
                if not outline.covers(body):
                    outside.append(f.ref)
                for label,face,region in bodies:
                    if side == face and body.intersection(region).area > 0:
                        overlaps.append([f.ref,label])
                bodies.append((f.ref,side,body))
    return dict(terminal_parity=devices(reference)==devices(board),
                outline_parity=outline.equals(unary_union(reference.outline)),
                anchors_changed=sorted(r for r in fixed if r not in now or now[r]!=before.get(r)),
                missing_courtyards=sorted(set(missing)),courtyards_exceeding_outline=sorted(set(outside)),
                overlaps=overlaps)


def metal(board, net, pours):
    """Plan view of pads, tracks, vias and the refilled metal on each face."""
    from shapely import affinity, Point, Polygon
    from shapely.ops import unary_union
    from haslam.board.geom import track_line
    from haslam.board.transform import affine
    from haslam.place.legalize import pad_shape, hole_shape

    layers=board.stackup.copper
    artwork=getattr(board,"copper",{}).get(net,{})
    pieces={k:list(artwork.get(k,[])) for k in layers}
    drills={k:[] for k in layers}
    segments=[]
    for zone in pours:
        if zone["net"] == net:
            for layer,rings in zone["layers"].items():
                for ring,*holes in rings:
                    parts = Polygon(ring,holes)
                    if not parts.is_valid:
                        raise ValueError("invalid refill polygon")
                    pieces[layer].append(parts)
    for f in board.footprints:
        transform = affine(f.x,f.y,f.rot,f.side)
        for p in f.pads:
            if p.net != net:
                continue
            hole=hole_shape(p) if getattr(p,"drill",None) else None
            for layer in set(layers).intersection(p.layers):
                pieces[layer].append(affinity.affine_transform(pad_shape(p,layer),transform))
                if hole is not None:
                    drills[layer].append(affinity.affine_transform(hole,transform))
    for v in board.vias:
        if v.net == net:
            lo,hi=sorted(layers.index(layer) for layer in (v.layers[0],v.layers[-1]))
            for layer in layers[lo:hi+1]:
                pieces[layer].append(Point(v.x,v.y).buffer(v.size/2,quad_segs=32))
                drills[layer].append(Point(v.x,v.y).buffer(v.drill/2,quad_segs=32))
    for t in board.tracks:
        if t.net != net:
            continue
        line = track_line(t,tol=0.00025)
        pieces[t.layer].append(line.buffer(t.width/2,quad_segs=32))
        segments.append((t.layer,line,t.width/2,getattr(t,"uuid",None)))
    return {k:unary_union(v).difference(unary_union(drills[k])) for k,v in pieces.items()},segments


def pickup(board, folder, pcb, cache, native_result):
    """First-order geometric proximity. This is neither capacitance nor noise voltage."""
    from shapely.ops import nearest_points, unary_union
    op = read(folder/"operating.json")
    switches = read(folder/"roles.json")["compact"]
    if len(switches) != 1:
        return {"unsupported":"requires a single declared switch node"}
    switch = switches[0]
    controller = next((f for f in board.footprints if f.ref == op["controller"]), None)
    if controller is None:
        return {"unsupported":"controller missing from snapshot"}
    pins = op.get("pins",{})
    tap = pins.get("feedback",pins.get("FB"))
    if not tap:
        return {"unsupported":"no declared feedback contact"}
    taps = {p.net for p in controller.pads if controller.ref+"."+p.number == tap and p.net}
    if len(taps) != 1:
        return {"unsupported":"feedback contact missing or ambiguous"}
    feedback = next(iter(taps))
    if feedback==op["vout"]:
        return {"unsupported":"feedback on power output, no separate divider"}
    if len(board.stackup.copper) != 2:
        return {"unsupported":"only two-layer geometries"}
    aggressors = {switch}
    for p in controller.pads:
        if p.pinfunction.upper() in {"BST","BOOT","BS","CB","VBST","VBOOT"} and p.net:
            aggressors.add(p.net)
    if (folder/"observations.json").is_file():
        declared = read(folder/"observations.json")
        if feedback not in declared["victims"]:
            return {"unsupported":"controller feedback differs from declared victim"}
        controller_nets={p.net for p in controller.pads}
        for follower in declared["followers"]:
            if follower not in controller_nets or not any(
                f.ref.startswith("C") and {p.net for p in f.pads if p.net}=={switch,follower}
                for f in board.footprints
            ):
                return {"unsupported":"declared follower lacks a bootstrap capacitor"}
            aggressors.add(follower)
    pours=(refilled(folder,pcb,cache,native_result)
           if any(z.net in aggressors|{feedback} for z in board.zones) else [])
    tap_area, traces = metal(board,feedback,pours)
    active = {n:metal(board,n,pours)[0] for n in aggressors}
    front,back = board.stackup.copper

    def measure(nets):
        hot = {k:unary_union([active[n][k] for n in nets]) for k in (front,back)}
        def exposure(step):
            value = 0.
            highest = None
            for layer,line,radius,uuid in traces:
                if hot[layer].is_empty:
                    continue
                count = max(1,math.ceil(line.length/step))
                local = 0.
                for i in range(count):
                    gap = line.interpolate((i+0.5)/count,normalized=True).distance(hot[layer])-radius
                    if gap <= 0:
                        return None,None
                    local += line.length/count/gap
                value += local
                if highest is None or highest[0] < local:
                    highest = local,layer,line,radius,uuid
            return value,highest
        coarse,_ = exposure(0.05)
        fine,peak = exposure(0.025)
        location = None
        if peak and fine:
            contribution,layer,line,radius,uid=peak
            dist,name=min((line.distance(active[n][layer]),n) for n in nets
                          if not active[n][layer].is_empty)
            a,b=nearest_points(line,active[name][layer])
            location=dict(net=feedback,layer=layer,stroke_uuid=uid,width_mm=2*radius,
                          start_mm=line.coords[0],end_mm=line.coords[-1],length_mm=line.length,
                          closest_centerline_mm=a.coords[0],aggressor=name,
                          aggressor_edge_mm=b.coords[0],trace_gap_mm=dist-radius,
                          share_of_proximity=contribution/fine)
        gaps=[t.distance(hot[layer])-radius for layer,t,radius,_ in traces if not hot[layer].is_empty]
        return dict(nets=sorted(nets),area_mm2=sum(p.area for p in hot.values()),
                    broadside_overlap_mm2=tap_area[front].intersection(hot[back]).area+
                    tap_area[back].intersection(hot[front]).area,
                    trace_gap_mm=min(gaps,default=None),proximity=fine,most_exposed_stroke=location,
                    quadrature_delta=abs(fine-coarse) if fine is not None and coarse is not None else None)

    return dict(feedback=feedback, trace_mm=sum(line.length for _,line,_,_ in traces),
                feedback_vias=sum(v.net==feedback for v in board.vias),
                sw=measure({switch}), all=measure(aggressors))


def geometry_key(b):
    """Detect repeated layout geometry even when the host regenerated IDs and fills."""
    features = dict(
        footprints=sorted((f.ref,f.x,f.y,f.side,f.rot%360) for f in b.footprints),
        tracks=sorted((t.net,t.layer,t.width,sorted((t.start,t.end)),t.mid or ()) for t in b.tracks),
        vias=sorted((v.net,v.x,v.y,v.size,v.drill,v.layers,v.type) for v in b.vias),
        zones=sorted((z.net,z.layers,z.outline.normalize().wkb_hex,z.priority,z.clearance,
                      z.min_thickness,z.connect) for z in b.zones))
    return sha256(json.dumps(features,sort_keys=True).encode()).hexdigest()


def analyze(campaign, cache, arms=()):
    from haslam.board.kicad_file import load
    cache.mkdir(parents=True,exist_ok=True)
    records=[]
    for key,info in read(campaign/"inputs.json").items():
        d=Path(info["data"])
        reference = load(d/"start.kicad_pcb")
        fixed = read(d/"fixed.json")
        for arm,tag,chosen,path in boards(campaign,key,info,arms):
            b=load(path)
            result = native(d,path,cache)
            record = dict(case=key,arm=arm,tag=tag,chosen=chosen,native=result,geometry=geometry_key(b),
                          mechanical=mechanics(b,reference,fixed), pickup=pickup(b,d,path,cache,result))
            if arm=="ordinary":
                outcome=read(path.parent/"outcome.json")
                record.update(host_status=outcome["status"],host_choice=outcome["selected"],
                              chosen=outcome["selected"]=="candidate")
            records.append(record)
    return records


def selected(campaign, folder, cache):
    """Check the frozen scoring catalog, including unaided retries.

    Compare all poses to the shared machine start, whose tracks may have been
    unlocked separately. The project and fixed roles still come from the owner.
    """
    from haslam.board.kicad_file import load

    def poses(board):
        return sorted((f.ref, f.x, f.y, f.rot % 360, f.side, f.locked) for f in board.footprints)

    def locks(board):
        return sorted((obj.net, obj.uuid) for items in (board.tracks, board.vias, board.zones)
                      for obj in items if obj.locked)

    def require_files(path, pins):
        if not path.resolve().is_relative_to(campaign.resolve()):
            raise ValueError("unexpected path outside campaign")
        for extension, pin in pins.items():
            if digest(path.with_suffix(extension)) != pin:
                raise ValueError("input changed after freeze")

    cache.mkdir(parents=True, exist_ok=True)
    inputs = read(campaign/"inputs.json")
    if digest(folder/"audit.json") != read(folder/"frozen.json")["audit.json"]:
        raise ValueError("scoring catalog changed after freeze")
    seen, records = {}, []
    for item in read(folder/"audit.json"):
        key = item["board"] + "-" + str(item["seed"])
        cfg = inputs[key]
        data, path = Path(cfg["data"]), Path(item["file"])
        start = campaign/"starts"/key/"board.kicad_pcb"
        require_files(start, cfg["files"])
        require_files(path, item["files"])
        for ext in (".kicad_pro", ".kicad_dru"):
            rule = data/("reference" + ext)
            if (rule.is_file() and digest(rule) != cfg["files"].get(ext)
                    or cfg["files"].get(ext) != item["files"].get(ext)
                    or rule.is_file() != (ext in cfg["files"])):
                raise ValueError("project rules differ")
        ident = key, item["files"][".kicad_pcb"]
        if ident not in seen:
            base, board = load(start), load(path)
            mech = mechanics(board, base, read(data/"fixed.json"))
            mech.update(pose_equal=poses(board) == poses(base), locked_equal=locks(board) == locks(base),
                        stack_equal=board.stackup == base.stackup)
            drc = native(data, path, cache)
            if drc["files"] != item["files"]:
                raise ValueError("trusted native inputs differ")
            assessment = ({"unsupported":"native errors or opens"} if drc["errors"] or drc["opens"]
                          else pickup(board, data, path, cache, drc))
            seen[ident] = dict(case=key, native=drc, mechanical=mech,
                               geometry=geometry_key(board), pickup=assessment)
        records.append(dict(**seen[ident], arm=item["arm"].split("-")[0], tag=item["id"],
                            chosen=item["chosen"], automatic=item["automatic"]))
    return records


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folders",type=Path,nargs="+")
    mode=p.add_mutually_exclusive_group()
    mode.add_argument("--arm",action="append")
    mode.add_argument("--select",help="Check only frozen selector options under this subdirectory")
    p.add_argument("--cache",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    args=p.parse_args()
    records=[r for f in args.folders for r in (selected(f,f/args.select,args.cache)
                                               if args.select else analyze(f,args.cache,args.arm))]
    save(args.output,records)
    for rec in records:
        if not rec["chosen"] and rec["arm"]!="ordinary":
            continue
        m=rec["mechanical"]
        n=rec["native"]
        pickup=rec["pickup"]
        print(rec["case"],rec["arm"],rec["tag"],rec.get("host_choice","chosen"),
              rec["geometry"][:10],n["opens"],n["errors"],
              m["terminal_parity"],m["outline_parity"],m["anchors_changed"],m["overlaps"],
              "fb",round(pickup.get("trace_mm",0),3),
              *[round(pickup["all"][k],4) if pickup.get("all",{}).get(k) is not None else "n/a"
                for k in ("trace_gap_mm","proximity","broadside_overlap_mm2","area_mm2")])


if __name__ == "__main__":
    main()
