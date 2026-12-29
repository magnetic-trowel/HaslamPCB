# SPDX-License-Identifier: GPL-3.0-or-later
"""Sensitivity to declared terminal footprints, with all land copper intact."""
from copy import copy
import math

import shapely as sh
from shapely import affinity

from haslam.board.transform import place_geom
from haslam.place.legalize import hole_shape, pad_shape

MODEL = ("DC screen only. The supplied patch is equipotential. The rest of the original land "
         "conducts as sheet copper. No solder, spreading inside the component, contact resistivity, "
         "AC or temperature feedback is included. Cases are independent assumptions.")
METRICS = ("loss_W","drop_V","j_eff_A_mm2")


def _pair(x):
    return (isinstance(x, list) and len(x)==2 and
            all(type(t) in (float,int) and math.isfinite(t) for t in x))


def _params(spec):
    if not isinstance(spec,dict) or set(spec)-{"scale","offset_mm"}:
        raise ValueError("a contact needs scale and optionally offset_mm")
    size = spec.get("scale")
    if type(size) in (float,int):
        size = [size,size]
    shift = spec.get("offset_mm",[0.,0.])
    if not _pair(size) or not _pair(shift) or not all(0<v<=1 for v in size):
        raise ValueError("use positive contact scale up to one and finite footprint offset_mm")
    return size,shift


def validate(studies):
    if not isinstance(studies,dict) or not studies:
        raise ValueError("contacts needs named assumptions")
    for case,row in studies.items():
        if (not isinstance(case,str) or not case.strip() or "/" in case or
                not isinstance(row,dict) or set(row)!={"source","pads"} or
                not isinstance(row["source"],str) or not row["source"].strip() or
                not isinstance(row["pads"],dict) or not row["pads"]):
            raise ValueError("each contact case needs a source and named pads")
        for key,spec in row["pads"].items():
            if not isinstance(key,str) or not key.strip():
                raise ValueError("use nonempty contact pad names")
            _params(spec)


def _window(fp,pad,layer,spec,land):
    # Aperture coordinates follow part rotation and mirroring in every
    # competing layout. Scaling from the land centroid handles offset pads.
    if pad.kind!="smd" or hole_shape(pad) is not None:
        raise ValueError("contact requires an undrilled SMD land")
    local = pad_shape(pad, layer)
    scale,shift = _params(spec)
    if (local.geom_type!="Polygon" or not local.is_valid or not local.area or
            len(local.interiors)):
        raise ValueError("contact land must be one unperforated polygon")
    patch = affinity.scale(local,*scale,origin="centroid")
    patch = affinity.translate(patch,*shift)
    if not local.covers(patch) or not patch.is_valid or not patch.area:
        raise ValueError("contact lies outside the actual metal or is degenerate")
    if local.equals(patch):
        return land
    placed = place_geom(patch,fp.x,fp.y,fp.rot,fp.side)
    if not placed.is_valid or not placed.area or not land.covers(placed):
        raise ValueError("contact must be contained in the placed land")
    return placed


def prepare(snapshot, entries):
    """Only change the electrical boundary. No modification to board or DRC."""
    parts = {}
    for fp in snapshot.board.footprints:
        for p in fp.pads:
            key = f"{fp.ref}.{p.number}"
            if key in entries:
                parts.setdefault(key,[]).append((fp,p))
    alt = copy(snapshot)
    alt.pads = dict(snapshot.pads)
    alt.fills = dict(snapshot.fills)
    alt.grid_variants = dict(getattr(snapshot,"grid_variants",{}))
    details = {}
    nets = set()
    for key,spec in entries.items():
        if len(parts.get(key,()))!=1:
            raise ValueError("unknown or ambiguous contact "+key)
        fp,pad = parts[key][0]
        net = pad.net
        matches = [(i,g,ll) for i,(k,g,ll) in enumerate(snapshot.pads.get(net,())) if k==key]
        if not net or len(matches)!=1 or len(matches[0][2])!=1:
            raise ValueError("contact needs one copper layer and unique connected pad "+key)
        i,land,layers = matches[0]
        layer = layers[0]
        if net not in nets:
            nets.add(net)
            alt.pads[net] = list(snapshot.pads[net])
            alt.fills[net] = dict(snapshot.fills.get(net,{}))
            if net in alt.grid_variants:
                alt.grid_variants[net] = dict(alt.grid_variants[net])
        window = _window(fp,pad,layer,spec,land)
        details[key] = dict(net=net,layer=layer,land_mm2=land.area,contact_mm2=window.area,
                            center_mm=list(window.centroid.coords[0]))
        if window is land:
            continue
        alt.pads[net][i] = (key,window,layers)
        # The copper solver removes each ideal electrode from its sheet.
        # Add the entire original pad to the union before cutting the window.
        for layers in (alt.fills[net],alt.grid_variants.get(net)):
            if layers is not None:
                layers[layer] = [*layers.get(layer,()),land]
    return alt,details,sorted(nets)


def _measurement(board,net,injection,pitch,specs):
    from .checks import offset
    row = board.solve(net,injection,pitch=pitch)
    if "error" in row:
        raise ValueError(f"contact solve on {net} — {row['error']}")
    out = {k:row[k] for k in (*METRICS,"mesh_sha256","sample_count","pitch_mm")}
    out["taps"] = {k:offset(row,spec) for k,spec in specs.items() if spec["net"]==net}
    if row.get("dc_one_ports"):
        out["dc_one_ports"] = row["dc_one_ports"]
    return out


def _sample(board,net,injection,pitch,specs):
    sample = _measurement(board,net,injection,pitch,specs)
    if net in board.grid_variants:
        alternate = copy(board)
        alternate.fills = {**board.fills,net:board.grid_variants[net]}
        sample["grid_check"] = _measurement(alternate,net,injection,pitch,specs)
    return sample


def analyze(snapshot,requests,results,pitch,refine):
    studies = requests["contacts"]
    validate(studies)
    rows = {}
    for name,spec in studies.items():
        case = rows[name] = dict(source=spec["source"],model=MODEL,assumed_pads=spec["pads"])
        try:
            alt,details,nets = prepare(snapshot,spec["pads"])
            readings = {}
            for net in nets:
                if not (results or {}).get(net,{}).get("injection_A"):
                    raise ValueError("contact case needs a successful nominal load on "+net)
                flow = results[net]["injection_A"]
                readings[net] = [_sample(alt,net,flow,h,requests.get("sense",{}))
                                 for h in ((pitch,pitch/2) if refine else (pitch,))]
            case.update(pads=details,nets=readings)
        except (ValueError,ArithmeticError,sh.errors.GEOSException) as exc:
            case["error"] = str(exc)
    return rows


def _collect(result,name,net,samples, *,extra=False):
    """Keep each perturbation as a new objective. Never add it to nominal watts."""
    issues = result["issues"]
    tag = name+"/"+net
    old,new = samples
    for source in (None,"grid_check"):
        if source and source not in old and source not in new:
            continue
        a,b = (r[source] if source else r for r in samples)
        if a["mesh_sha256"]==b["mesh_sha256"]:
            if extra and not source:
                result["confirmation"].setdefault("repeated_contacts",[]).append(tag)
                return
            issues.append("repeated contact grid on "+tag)
        elif b["sample_count"]<=a["sample_count"] or b["pitch_mm"]!=a["pitch_mm"]/2:
            issues.append("contact refinement did not resolve more elements on "+tag)
        records = [b] if extra else [a,b]
        target = result.setdefault("grid_samples",{}) if source else result["samples"]
        for m in METRICS:
            target.setdefault("contact_"+m+"/"+tag,[]).extend(r[m] for r in records)
        for k in b["taps"]:
            key = "contact_sense_V/"+name+"/"+k
            volts = [r["taps"][k] for r in records]
            signed = result["signed"].setdefault(key,[])
            signed.extend(volts)
            target.setdefault(key,[]).extend(abs(v) for v in volts)
            problem = "contact polarity reversed on "+key
            if min(signed)<0<max(signed) and problem not in issues:
                issues.append(problem)


def attach(report,result):
    for name,case in report["checks"]["contacts"].items():
        if "error" in case:
            continue
        result.setdefault("contacts",{})[name] = dict(source=case["source"],pads=case["pads"])
        for net,samples in case["nets"].items():
            if len(samples)!=2:
                result["issues"].append("contact case requires two meshes on "+net)
            else:
                _collect(result,name,net,samples)


def confirm(snapshot,report,result,checks,h):
    for name,spec in checks["contacts"].items():
        try:
            alt,_,nets = prepare(snapshot,spec["pads"])
            for net in nets:
                prior = report["checks"]["contacts"][name]["nets"][net][-1]
                latest = _sample(alt,net,report["results"][net]["injection_A"],h,checks.get("sense",{}))
                _collect(result,name,net,[prior,latest],extra=True)
        except (ValueError,ArithmeticError,sh.errors.GEOSException) as exc:
            result["issues"].append(f"finer contact solve failed on {name} — {exc}")
