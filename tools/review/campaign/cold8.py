# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Cold R8 checks. Run in an isolated R7-style campaign directory with cad.py.

    python cold8.py NAME INPUT_PCB OUTPUT_DIR [--parent PARENT_PCB] [--dc-only]

Inputs under data/NAME: human.kicad_pcb, fixed.json, checks.json, loads.json.
Optional roles.json contains compact and preserve_nets arrays. Optional
reference.kicad_pro and .kicad_dru pin rules independently of the candidate.
--parent is for copper-only branches. A full reroute should omit it.
Use fresh output directories when any input changes. pair() compares two
completed stats.json objects, withholding unsupported physics per axis.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from copy import deepcopy
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import tempfile
from time import perf_counter

import numpy as np
import shapely as sh
from shapely import affinity

import verify as legacy
from haslam.board.kicad_file import load
from haslam.board.transform import flip_layer
from haslam.excite import evaluate
from haslam.physics import copper_sheet, coverage
from haslam.route.arcs import track_coords
from haslam.route.critical_recheck import fills_of


DC = (.5, .25)
FIELD = (.42, .32)
SCHEMA = "haslam.cold/8"


def read(path):
    def keys(rows):
        d = dict(rows)
        if len(d) != len(rows):
            raise ValueError("duplicate input key")
        return d
    return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=keys)


def _finite(x):
    return type(x) in (float, int) and math.isfinite(x)


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, allow_nan=False,
                                     separators=(",", ":")).encode()).hexdigest()


def validate(loads, drive, roles, board):
    if not isinstance(loads, dict) or not loads:
        raise ValueError("require at least one terminal probe")
    for net, inj in loads.items():
        if (not net or net not in board.nets or not isinstance(inj, dict)
                or not all(_finite(v) and v for v in inj.values())):
            raise ValueError(f"invalid declared load on {net}")
        pos = math.fsum(v for v in inj.values() if v > 0)
        neg = math.fsum(-v for v in inj.values() if v < 0)
        if not pos or not math.isclose(pos, neg, rel_tol=1e-10):
            raise ValueError(f"unbalanced load on {net}")
    for leg in drive or ():
        if (not isinstance(leg, list) or len(leg)!=3 or leg[0] not in board.nets
                or not all(isinstance(k, str) and k for k in leg) or leg[1]==leg[2]):
            raise ValueError("invalid drive leg")
    for key in ("compact", "preserve_nets"):
        rows = roles.get(key, [])
        if not isinstance(rows, list) or any(not n or n not in board.nets for n in rows):
            raise ValueError(f"invalid {key} role")


def shape(g):
    return sh.normalize(sh.set_precision(g, grid_size=1e-5)).wkb_hex


def _local(g, f):
    h = affinity.rotate(affinity.translate(g, -f.x, -f.y), f.rot, origin=(0,0))
    return affinity.scale(h,1,-1,origin=(0,0)) if f.side=="B" else h


def _pose(f):
    return round(f.x,5), round(f.y,5), round(f.rot % 360,5) % 360, f.side


def contract(board):
    """Work in the library frame so physically moving a part is permitted."""
    ids = {f.uuid:f for f in board.footprints}
    sides = len(board.stackup.copper)
    parts, keepouts, fixed_copper = [], [], []
    for f in board.footprints:
        pads = []
        for p in f.pads:
            d = p.to_dict()
            for k in ("uuid","x","y"):
                d.pop(k, None)
            d["lrot"] = round(d["lrot"] % 360,5) % 360 or 0
            for k in ("lx","ly"):
                d[k] = round(d[k],5) or 0
            if f.side=="B":
                d["layers"] = [flip_layer(l, sides) for l in d["layers"]]
                d["layer_shapes"] = {flip_layer(l,sides):v for l,v in d.get("layer_shapes",{}).items()}
            d["layers"].sort()
            pads.append(digest(d))
        outlines = [sorted(shape(g) for g in group) for group in
                    (f.courtyard,f.courtyard_back,f.body,f.edge_cuts)]
        art = {l:sorted(shape(g) for g in gs) for l,gs in f.graphics.items()}
        parts.append(digest([f.ref,f.value,f.lib_id, sorted(f.attrs), sorted(pads),
                             f.net_ties,f.jumpers,outlines,art, _pose(f) if not f.pads else None]))
    for area in board.keepouts:
        owner = ids[area.footprint] if area.footprint else None
        layers = sorted(flip_layer(l, sides) if owner and owner.side=="B" else l for l in area.layers)
        keepouts.append(digest([owner.ref if owner else None, layers,
                                shape(_local(area.outline,owner) if owner else area.outline),
                                area.tracks,area.vias,area.pads,area.copperpour,area.footprints,area.placement]))
    for l, geoms in board.netless.items():
        fixed_copper.extend((l, shape(g)) for g in geoms)
    classes = sorted((k,n.netclass) for k,n in board.nets.items() if n.pads)
    return dict(parts=sorted(parts), keepouts=sorted(keepouts), netless=sorted(fixed_copper),
                classes=classes, outline=shape(sh.union_all(board.outline)),
                thickness=board.thickness, stackup=board.stackup.to_dict())


def process(project):
    """Ignore editor bookkeeping such as top-level sheet IDs. Retain exclusions."""
    raw = read(project)
    board = raw.get("board", {})
    return dict(design=board.get("design_settings"), nets=raw.get("net_settings"),
                variables=raw.get("text_variables"), component_classes=raw.get("component_class_settings"))


def _copper(board, nets=None, locked=False):
    signatures = []
    for items in (board.tracks,board.vias,board.zones):
        for x in items:
            if (nets is not None and x.net not in nets) or (locked and not x.locked):
                continue
            d = x.to_dict()
            d.pop("uuid", None)
            signatures.append(digest(d))
    return sorted(signatures)


def _fills(path, protected):
    return {(n,l):shape(sh.union_all(polys)) for n,by_layer in fills_of(path).items()
            if n in protected for l,polys in by_layer.items()}


def identity(source, board, anchors, *, parent=None, protected=()):
    ref, actual = contract(source), contract(board)
    issues = [k for k in ref if ref[k]!=actual[k]]
    if not all(f.ref in anchors or "@uuid:"+f.uuid in anchors for f in source.footprints
               if f.pads and f.locked):
        issues.append("incomplete fixed manifest")
    # A router may lock a newly added escape. Existing locks are immutable.
    locks = Counter(_copper(board,locked=True))
    if Counter(_copper(source,locked=True))-locks:
        issues.append("locked copper")
    if parent is not None:
        def places(b):
            return sorted((f.ref,f.lib_id,_pose(f)) for f in b.footprints)
        if places(parent)!=places(board):
            issues.append("copper edit changed poses")
        if Counter(_copper(parent,locked=True))-locks:
            issues.append("parent locked copper")
        if _copper(parent,protected)!=_copper(board,protected):
            issues.append("protected copper")
    return issues


def trusted_projects(src):
    base = src/"reference.kicad_pro"
    human = src/"human.kicad_pro"
    if any(base.with_suffix(s).exists() for s in (".kicad_pro",".kicad_dru")):
        human = base
    return {ext:human.with_suffix(ext) for ext in (".kicad_pro",".kicad_dru")
            if human.with_suffix(ext).exists()}


def native(src, inp, dst, source, parent, protected):
    path = dst/"board.kicad_pcb"
    projects = trusted_projects(src)
    # Keep even incidental KiCad writes out of the input directory. Only
    # trusted reference project settings may participate in the native check.
    for ext in (".kicad_pro",".kicad_dru"):
        if path.with_suffix(ext).exists():
            raise ValueError("uncheckpointed output project, use a fresh output directory")
    with tempfile.TemporaryDirectory(dir=dst) as folder:
        staged = Path(folder)/"input.kicad_pcb"
        shutil.copyfile(inp,staged)
        for ext, project in projects.items():
            shutil.copyfile(project,staged.with_suffix(ext))
        result = legacy.native(src,staged,dst,path)
    board = load(path)
    issues = identity(source,board,read(src/"fixed.json"),
                      parent=load(parent) if parent else None,protected=protected)
    if parent and protected and _fills(parent,protected)!=_fills(path,protected):
        issues.append("protected zone fill")
    for ext in (".kicad_pro",".kicad_dru"):
        requested, expected = inp.with_suffix(ext),path.with_suffix(ext)
        if requested.exists():
            test = process if ext==".kicad_pro" else legacy.sha
            if not expected.exists() or test(requested)!=test(expected):
                issues.append(f"different project {ext}")
        elif ext in projects:
            # A specified rule file must travel with the edited design.
            if inp.resolve()!=(src/"human.kicad_pcb").resolve():
                issues.append(f"missing project {ext}")
    result["project_sha256"] = {q.suffix:legacy.sha(q) for q in path.parent.glob("board.kicad_*")
                                if q.suffix in (".kicad_pro",".kicad_dru")}
    result["contract_issues"] = issues
    result["clean"] &= not issues
    return result

class Probes(legacy.Probes):
    """Independent DSN contacts, with mesh and energy receipts on each rail."""

    def __init__(self, path):
        super().__init__(path)
        # Native fills_of covers zones only. Net-bearing copper artwork is
        # also conductive and already part of the standalone DC extraction.
        self.all_fills = {n:{l:list(p) for l,p in layers.items()} for n,layers in self.pc.fills.items()}
        for n,layers in self.pc.board.copper.items():
            for l,geoms in layers.items():
                self.all_fills.setdefault(n,{}).setdefault(l,[]).extend(geoms)

    def solve(self, net, inj, pitch, closed=False):
        amps = math.fsum(v for v in inj.values() if v>0)
        b = self.pc.board
        counts = Counter(k for k,_,_ in self.pads[net])
        if any(counts[k]!=1 for k in inj):
            raise ValueError("missing or ambiguous driven contact")
        pads = [(k if counts[k]==1 else f"{k}#{i}",g,ll)
                for i,(k,g,ll) in enumerate(self.pads[net])]
        mode = "closed" if closed else "review_triangles"
        r = copper_sheet.evaluate(net,b.tracks,b.vias,pads,self.all_fills.get(net,{}),
                                  {k:v/amps for k,v in inj.items()},dict(self.pc.sp.tcu),
                                  b.stackup.thickness,dict.fromkeys(self.layers,0.),
                                  pitch=pitch,z=self.z,electrical_only=True,loss_map=mode)
        mesh = hashlib.sha256()
        if closed:
            layers = [(l,xy,w) for l,xy,w in r["loss_map"]]
        else:
            layers = [(l,xy,w) for l,xy,_,w in r["density"]]
        for l,xy,_ in layers:
            mesh.update(l.encode())
            mesh.update(np.asarray(xy,dtype="<f8").tobytes())
        power, drop = r["power"]*amps**2, r["drop"]*amps
        if not math.isfinite(power) or power<=0 or not math.isfinite(drop) or drop<0 or not layers:
            raise ValueError("invalid DC measurements")
        row = dict(injection_A=inj,nodes=r["nodes"],loss_W=power,drop_V=drop,worst_sink=r["load"],
                   unit_power_W=r["power"],unit_drop_V=r["drop"],mesh_sha256=mesh.hexdigest())
        if not closed:
            watts = {l:float(w.sum())*amps**2 for l,_,w in layers}
            vias = [(x,y,l,i*amps,p*amps**2) for x,y,l,i,p in r["via_dc"]]
            via_W = math.fsum(v[-1] for v in vias)
            dissipated = math.fsum(watts.values())+via_W
            ports = {k:r["pad_V"][k].real*amps for k in inj}
            supplied = math.fsum(v*ports[k] for k,v in inj.items())
            if not all(math.isclose(w,power,rel_tol=1e-5) for w in (supplied,dissipated)):
                raise ValueError("terminal or volume power mismatch")
            row.update(sheet_loss_W=watts,via_loss_W=via_W,via_sections=vias,
                       source_power_W=supplied,dissipated_W=dissipated,pad_V=ports,
                       triangles=sum(len(xy) for _,xy,_ in layers))
        return row,r.get("moments")


def switch_geometry(probes, nets, protected=()):
    """Adjacent-layer broadside exposure proxy. No claim of EMC compliance."""
    b = probes.pc.board
    st = b.stackup
    shapes = defaultdict(list)
    for net, by_layer in probes.all_fills.items():
        for layer, fills in by_layer.items():
            shapes[layer,net].extend(fills)
    for net,pads in probes.pads.items():
        for _,g,layers in pads:
            for layer in layers:
                shapes[layer,net].append(g)
    for t in b.tracks:
        shapes[t.layer,t.net].append(sh.LineString(track_coords(t)).buffer(t.width/2))
    for v in b.vias:
        land = sh.Point(v.x,v.y).buffer(v.size/2)
        for layer in v.layers:
            shapes[layer,v.net].append(land)
    shapes = {k:sh.union_all(gs) for k,gs in shapes.items() if gs}
    out = {}
    for net in sorted(nets):
        area, opposing = {}, []
        for i,l in enumerate(st.copper):
            g = shapes.get((l,net))
            if g is None:
                continue
            area[l] = g.area
            for j in (i-1,i+1):
                if not 0<=j<len(st.copper):
                    continue
                gap = min(i,j)
                er,h = st.er[gap],st.gaps[gap]
                for (other,n),dest in sorted(shapes.items()):
                    if n==net or other!=st.copper[j] or not g.intersects(dest):
                        continue
                    a = g.intersection(dest).area
                    if a:
                        c = .0088541878128*er*a/h if er>0 and h>0 else None
                        opposing.append(dict(layer=l,to_layer=other,to_net=n,area_mm2=a,plate_pF=c,
                                             protected=n in protected))
        out[net] = dict(area_mm2=math.fsum(area.values()) if area else None,by_layer_mm2=area,
                        overlap_mm2=math.fsum(x["area_mm2"] for x in opposing) if area else None,
                        plate_pF=(math.fsum(x["plate_pF"] for x in opposing)
                                  if area and all(x["plate_pF"] is not None for x in opposing) else None),
                        opposing=opposing)
    return dict(compact=out,stackup=st.source,
                model="land envelopes including drills and copper on directly adjacent layers, "
                      "dielectric parallel plate estimate only, no fringing or shielding adjustment")


def excitation(path, b, fills, pitch):
    ev = evaluate.evaluate(str(path),pitch=pitch,cell_pitch=pitch/2,nsub=2,
                           n_corners=2,b=deepcopy(b),fills=fills,log=lambda *_:None)
    result = {k:ev[k] for k in ("cells","observations","total","ledger","open_cells","dc_open_rails",
            "mesh","notes","capabilities","corners","bands","seed","stackup","capacitive","observers",
            "pitch","window","solver_stats","hazards") if k in ev}
    result["verified_capabilities"] = coverage.verified(ev)
    return legacy.plain(result)


def _positive(x):
    return _finite(x) and x>0


def field_issues(ev):
    errors = []
    if not ev.get("verified_capabilities") or not ev.get("total",{}).get("complete"):
        errors.append("missing physics evidence")
    if ev.get("open_cells") or ev.get("dc_open_rails"):
        errors.append("open operating loops")
    mesh = ev.get("mesh",{})
    if not _positive(mesh.get("pitch_mm")):
        errors.append("unknown grid")
    topology = mesh.get("topology")
    if topology is None or any(topology.get(k) for k in ("joins","unresolved","not_bridged")):
        errors.append("unresolved field connectivity")
    for c in ev.get("cells",[]):
        if c.get("state")!="ok" or not _positive(c.get("L_loop_nH")):
            errors.append("invalid loop "+c["cell"])
        w = c.get("window") or {}
        if w.get("dropped_injection"):
            errors.append("incomplete loop drive "+c["cell"])
    return errors


def identity_of_field(ev):
    # Numeric samples of the measurements never belong in the test identity.
    return digest(dict(
        ledger=sorted(digest([x.get(k) for k in ("subject","name","typ","lo","hi","unit")])
                      for x in ev.get("ledger",[])),
        plan=ev.get("capabilities",{}).get("plan"),
        cells=sorted((x["cell"],x.get("source")) for x in ev.get("cells",[])),
        stackup=ev.get("stackup"), bands=ev.get("bands"), seed=ev.get("seed"), corners=ev.get("corners")))


def field_status(samples):
    errors = []
    ids, grids = set(), []
    for h in FIELD:
        ev = samples.get(str(h),{})
        errors.extend(field_issues(ev))
        ids.add(identity_of_field(ev))
        grids.append(ev.get("mesh",{}).get("pitch_mm"))
    if len(ids)!=1:
        errors.append("changed excitation across pitches")
    if grids[0]==grids[1]:
        errors.append("repeated field grid")
    loops = []
    for h in FIELD:
        loops.append({c["cell"]:(c.get("window") or {}).get("pitch")
                      for c in samples.get(str(h),{}).get("cells",[])})
    resolved = bool(loops[0] and loops[0].keys()==loops[1].keys() and
                    all(_positive(p) and _positive(loops[1][k]) and p!=loops[1][k] for k,p in loops[0].items()))
    return dict(issues=sorted(set(errors)),actual_pitch_mm=grids,
                cell_pitch_mm=loops,distinct_loop_mesh=resolved,
                excitation_sha256=next(iter(ids)) if len(ids)==1 and not errors else None)


def _scope(ob):
    s = ob.get("scope",{})
    identity = {k:s[k] for k in ("kind","observer","source","source_kind","from_struct","from_parts",
                "from_nets","to_parts","to_nets","external_port","load","rail","parts","nets",
                "connectors","part","net","cell") if k in s}
    if "by_net" in s:
        identity["by_net"] = sorted(s["by_net"])
    for k,v in identity.items():
        if isinstance(v,list):
            identity[k] = sorted(v,key=str)
    return digest([identity,ob.get("unit"),len(ob.get("values",[]))])


def observe(ev, key):
    obs = [o for o in ev.get("observations",[]) if o["id"]==key]
    if not obs or any(o.get("open") or o.get("invalid_why") for o in obs):
        return None
    count = ev.get("capabilities",{}).get("plan",{}).get("corners")
    if not count or any(len(o["values"])!=count or not all(_finite(x) for x in o["values"]) for o in obs):
        return None
    return sorted(_scope(o) for o in obs),max(abs(x) for o in obs for x in o["values"])


def _compare(a,b):
    if not a or not b or not all(_finite(x) for x in a+b):
        return "unavailable"
    if max(a)<min(b):
        return "lower"
    if min(a)>max(b):
        return "higher"
    return "same samples" if a==b else "overlap"


def pair(a,b):
    """Return disjoint-sample directions for candidate a vs reference b."""
    out = {}
    if not all(r.get("status") in ("dc","done") and r.get("clean") and r.get("distinct_mesh")
               and all(r["distinct_mesh"].values()) for r in (a,b)):
        return {"unavailable":"infeasible or missing DC evidence"}
    if (not a.get("contract_sha256") or a["contract_sha256"]!=b.get("contract_sha256")
            or not a.get("sources") or a["sources"]!=b.get("sources")):
        return {"unavailable":"changed circuit, rules, requests or verifier"}
    groups = [[r["dc"][str(h)] for h in DC] for r in (a,b)]
    out["probe_W"] = _compare(*[[s.get("sum_probe_loss_W") for s in group] for group in groups])
    out["drop_V"] = _compare(*[[max(n["drop_V"] for n in s["nets"].values()) for s in group] for group in groups])
    out["per_net"] = {net:{key:_compare(*[[s["nets"][net].get(key) for s in group] for group in groups])
                           for key in ("loss_W","drop_V")} for net in a["distinct_mesh"]}
    if not all(r.get("status")=="done" for r in (a,b)):
        return out
    fa,fb = (field_status(r["excitation"]) for r in (a,b))
    if not fa["excitation_sha256"] or fa["excitation_sha256"]!=fb["excitation_sha256"]:
        out["field_unavailable"] = "incomplete or mismatched field excitation"
        return out
    groups = [[r["excitation"][str(h)] for h in FIELD] for r in (a,b)]
    if fa["distinct_loop_mesh"] and fb["distinct_loop_mesh"]:
        out["max_L_loop_nH"] = _compare(*[[max(c["L_loop_nH"] for c in ev["cells"]) for ev in group]
                                        for group in groups])
    for key in ("loss.copper","loss.copper_ac","loss.swnode","pickup.peak","overshoot.peak","temp.junction"):
        vals = [observe(ev,key) for group in groups for ev in group]
        out["worst_"+key] = "unavailable"
        if all(vals) and all(row[0]==vals[0][0] for row in vals):
            out["worst_"+key] = _compare([v[1] for v in vals[:2]],[v[1] for v in vals[2:]])
    return out

def _write(path,data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(legacy.plain(data),allow_nan=False),encoding="utf-8")
    tmp.replace(path)


def verify(name, inp, dst, *, dc_only=False, parent=None):
    begin = perf_counter()
    src = Path("data")/name
    dst.mkdir(parents=True,exist_ok=True)
    path, stats, side = (dst/k for k in ("board.kicad_pcb","stats.json","audit.json"))
    if inp.resolve()==path.resolve() or (parent and parent.resolve()==path.resolve()):
        raise ValueError("refusing to overwrite input")
    reference = src/"human.kicad_pcb"
    source = load(reference)
    files = [reference,src/"fixed.json",src/"loads.json",src/"checks.json",*trusted_projects(src).values()]
    files += [Path(f) for f in ("cad.py",__file__,legacy.__file__,copper_sheet.__file__,evaluate.__file__,
                               coverage.__file__)]
    roles = {}
    if (src/"roles.json").exists():
        roles = read(src/"roles.json")
        files.append(src/"roles.json")
    checks = read(src/"checks.json")
    protected = set(roles.get("preserve_nets",[])) | set(checks.get("preserve_nets",[]))
    loads = read(src/"loads.json")
    drive = checks.get("loops",{}).get("bypass",{}).get("drive")
    validate(loads,drive,roles,source)
    def inputs(p):
        return {q.suffix:legacy.sha(q) for q in (p,p.with_suffix(".kicad_pro"),p.with_suffix(".kicad_dru"))
                if q.exists()}
    key = dict(schema=SCHEMA,board=name,input_sha256=legacy.sha(inp),input_files=inputs(inp),
               parent_files=inputs(parent) if parent else None,contract_sha256=digest(contract(source)),
               sources={p.name:legacy.sha(p) for p in files})
    row = read(stats) if stats.exists() else dict(**key,dc={},excitation={})
    if any(row.get(k)!=v for k,v in key.items()):
        raise ValueError("different input, parent, project or verifier, use a new output directory")
    previous = row.get("elapsed",0.)
    audit = read(side) if side.exists() else {}
    if row.get("audit_sha256") and legacy.sha(side)!=row["audit_sha256"]:
        raise ValueError("changed audit sidecar")
    if "clean" in row and (legacy.sha(path)!=row["refilled_sha256"]
                          or legacy.sha(dst/"drc.json")!=row["drc_sha256"]
                          or {k:v for k,v in inputs(path).items() if k!=".kicad_pcb"}!=row["project_sha256"]):
        raise ValueError("native checkpoint changed")
    if row.get("status")=="done":
        return row

    def save(status):
        row.update(status=status,elapsed=previous+perf_counter()-begin)
        _write(side,audit)
        row["audit_sha256"] = legacy.sha(side)
        _write(stats,row)
        print(name,dst,status,round(row["elapsed"],2),flush=True)

    try:
        row.pop("error",None)
        if "clean" not in row:
            row.update(native(src,inp,dst,source,parent,protected))
            audit = dict(contract_issues=row["contract_issues"], protected=sorted(protected),
                         project="reference" if trusted_projects(src) else "KiCad defaults",
                         copper_parent=bool(parent), via_columns=["x_mm","y_mm","layer","A","loss_W"])
            save("native")
        probes = None
        for pitch in DC:
            if str(pitch) not in row["dc"]:
                probes = probes or Probes(path)
                if "switch" not in audit:
                    audit["switch"] = switch_geometry(probes,roles.get("compact",[]),protected)
                row["dc"][str(pitch)] = probes.sample(loads,drive,pitch)
                save("native")
        row["distinct_mesh"] = {}
        for net in loads:
            a,b = (row["dc"][str(p)]["nets"][net].get("mesh_sha256") for p in DC)
            row["distinct_mesh"][net] = a!=b if a and b else None
        audit["distinct_mesh"] = row["distinct_mesh"]
        save("dc")
        if dc_only:
            return row
        if row["clean"]:
            b = probes.pc.board if probes is not None else load(path)
            fills = probes.pc.fills if probes is not None else fills_of(path)
            for pitch in FIELD:
                if str(pitch) not in row["excitation"]:
                    try:
                        sample = excitation(path,b,fills,pitch)
                    except Exception as exc:
                        sample = dict(error=repr(exc))
                    row["excitation"][str(pitch)] = dict(pitch_mm=pitch,cell_pitch_mm=pitch/2,**sample)
                    save("dc")
            audit["field"] = field_status(row["excitation"])
        else:
            row["excitation_skipped"] = "failed native, mechanical or design checks"
        save("done")
        return row
    except Exception as exc:
        row["error"] = repr(exc)
        save("error")
        raise


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name")
    parser.add_argument("input_path",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("--dc-only",action="store_true")
    parser.add_argument("--parent",type=Path)
    args = parser.parse_args()
    verify(args.name,args.input_path,args.output,dc_only=args.dc_only,parent=args.parent)
