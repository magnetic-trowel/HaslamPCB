# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Measure a withheld human reference without making it eligible.

Restricted to the exact human source, clean submitted and regenerated copper,
and the same physical supports as strict submissions. This never writes into
the primary ledger and never synthesizes eligibility or dominance.
"""
from __future__ import annotations

import argparse
from pathlib import Path
from time import perf_counter

import lock10 as lock
import run10
import score10


def allowed(rec, native):
    frozen = rec["lock"]
    if frozen["stage"] != "layout" or not rec["chosen"]:
        return "expected a selected layout reference"
    originals = {k:frozen["fixture"]["source"+k] for k in (lock.PCB,*lock.SIDES)
                 if "source"+k in frozen["fixture"]}
    if frozen["files"] != originals:
        return "different from the immutable fixture reference"
    if native["strict"]:
        return "already measured under primary eligibility"
    if not native["submitted_clean"] or not native["refill_clean"]:
        return "submitted or regenerated copper did not pass native rules"
    if set(native["issues"]) - {"submitted mechanical feasibility","refilled mechanical feasibility"}:
        return "additional identity, connectivity or rule issue"
    if native["geometry"]["changed_anchors"]:
        return "changed anchors"
    if any(x["open_groups"] for x in native["nets"].values()):
        return "unresolved pad connectivity"
    if any(x["netless_zone_ids"] for x in native["snapshots"].values()):
        return "unidentified floating copper"
    return None


def numerical_axes(dc, field):
    """Direct readout of DC, steady heat, magnetic paths and transfer only."""
    # The primary validates serialized solver receipts. Direct diagnostics
    # receive NumPy scalar types, convert them to those same Python scalars.
    from verify import plain
    dc, field = plain(dc), plain(field)
    cfg = field["inputs"]
    if cfg["drives"]:
        raise ValueError("conditional analysis does not support switching waveforms")
    grids = field["grids"]
    if len({g["mesh_sha256"] for g in grids}) < 2:
        raise ValueError("need two distinct field supports")
    rows = [g["terminal"] for g in grids]
    fv = score10.finite_volume(dc)
    axes = {k:dict(fv[k]) for k in ("dc_W","max_drop_V")}
    axes.update({"sense_V/"+name:dict(row) for name,row in fv["sense_V"].items()})

    def add(axis, values, model="peec"):
        axes.setdefault(axis,{})[model] = score10.interval(values)

    add("dc_W",[t["dc"]["loss_W"] for t in rows])
    add("max_drop_V",[max(t["dc"]["drop_V"].values()) for t in rows])
    add("concentration_A_mm2",[t["dc"]["concentration"]["loss_weighted_rms_A_mm2"]
                               for t in rows])
    if all("thermal" in t for t in rows):
        add("thermal_rise_K",[t["thermal"]["rise_K"] for t in rows],"steady")
    for name in cfg["sense"]:
        add("sense_V/"+name,[abs(t["dc"]["sense_V"][name]) for t in rows])
    for name, spec in cfg["loops"].items():
        loop = [t["loops"][name] for t in rows]
        add("loop_H/"+name,[q["drive"]["copper_H"] for q in loop])
        add("loop_area_mm2/"+name,[q["drive"]["moment"]["norm_mm2"] for q in loop])
        if "receiver" in spec:
            for k in ("copper_mutual_H","shared_ohm"):
                add(k+"/"+name,[abs(q["coupling"][k]) for q in loop])
    return axes


def experiment(path, board, fills, folder, pitches):
    import dc10
    import fields10
    import inputs10
    import native10

    graph = native10.graph(board,fills)
    if any(v["open_groups"] for v in graph.values()):
        raise ValueError("incomplete geometric connectivity")
    cfg = inputs10.inputs(folder,board)
    if cfg["drives"]:
        raise ValueError("conditional analysis does not support switching waveforms")
    if len(pitches) < 2:
        raise ValueError("primary field support unavailable")
    dc = dc10.dc_study(board,fills,cfg)
    field = fields10.study(path,board,fills,cfg,pitches=pitches)
    failures = [g.get("topology_error") or g.get("terminal_error")
                for g in field["grids"] if "terminal" not in g]
    if failures:
        return dict(unsupported=failures,dc=dc,field=field)
    try:
        axes = numerical_axes(dc,field)
    except (ValueError,KeyError) as exc:
        return dict(unsupported=str(exc),dc=dc,field=field)
    support = dict(grids=[[g["pitch_mm"],g["nsub"]] for g in field["grids"]],
                   harmonics=field["harmonics"],stackup_sha256=lock.digest(field["stackup"]))
    missing = {}
    if "thermal_rise_K" not in axes:
        missing["thermal"] = [g["terminal"].get("thermal_error") for g in field["grids"]]
    return dict(dc=dc,field=field,axes=axes,missing=missing,
                fv_pitches_mm=dc["pitches_mm"],field_support=support)


def human(root, out, rec, item, pitches, codes):
    import native10
    from verify import plain

    key = rec["job"]
    where = root/key
    native = run10.read_cached(where,codes["native"],key,"native")
    reason = allowed(rec,native)
    row = dict(job=key, board=rec["board"], strict=native["strict"], conditional=False,
               primary_credit=False, issues=native["issues"], changes=native["changed_fill_mm2"])
    if reason:
        return dict(row, reason=reason)
    path, board, fills = run10.native_sources(where,native)
    variants = {"refilled":(path,board,fills)}
    if native["changed_fill_mm2"]:
        submitted = path.with_name("candidate"+lock.PCB)
        if lock.sha(submitted) != rec["lock"]["files"][lock.PCB]:
            raise ValueError("changed archived submission")
        image = lock.read(path.parent/"islands.json")[0]
        variants["submitted"] = (submitted,native10.load(submitted),native10.saved_copper(image)[0])
    samples = {}
    for kind,(pcb,b,g) in variants.items():
        destination = out/(key+"-"+kind+".json")
        source = dict(job=key,kind=kind,programs=codes,pitch_mm=pitches,
                      metric_sha256=lock.sha(score10.__file__),
                      diagnostic_sha256=lock.sha(__file__),native_sha256=lock.sha(where/"native.json"))
        if destination.exists():
            packet = lock.read(destination)
            stamp = packet.pop("sha256")
            if packet["source"] != source or stamp != lock.digest(packet):
                raise ValueError("changed diagnostic source or receipt")
        else:
            start = perf_counter()
            try:
                result = plain(experiment(pcb,b,g,item["data"],pitches))
            except (ArithmeticError,ValueError,KeyError,RuntimeError) as exc:
                result = dict(unsupported=str(exc))
            packet = dict(source=source,primary_credit=False,result=result,seconds=perf_counter()-start)
            lock.write(destination,dict(packet,sha256=lock.digest(packet)))
        data = packet["result"]
        samples[kind] = {k:data[k] for k in ("axes","unsupported","missing","field_support","fv_pitches_mm")
                         if k in data}
    return dict(row, conditional=True,samples=samples)


def run(root, out, source, baseline):
    run10.independent()
    if root.resolve() == out.resolve() or root.resolve() in out.resolve().parents:
        raise ValueError("diagnostics must be outside the grade directory")
    source_sha = lock.sha(source)
    raw = lock.read(source)
    manifest = lock.read(root/"manifest.json")
    if lock.seal(raw) != manifest:
        raise ValueError("mismatched submissions")
    timing = lock.read(root/"field-timing.json")
    if timing["manifest_sha256"] != manifest["manifest_sha256"]:
        raise ValueError("wrong field support")
    programs = {k:run10.fingerprint(k) for k in ("native","dc","field")}
    if programs != timing["programs"]:
        raise ValueError("run against immutable solver")
    out.mkdir(exist_ok=True,parents=True)
    records = {}
    for rec,item in zip(manifest["rows"],raw,strict=True):
        key = rec["job"]
        if rec["arm"] != baseline or not rec["chosen"] or key in records:
            continue
        pitches = timing["phases"]["plans"][rec["case"]]["pitches_mm"]
        records[key] = human(root,out,rec,item,pitches,programs)
        print(rec["board"],records[key]["conditional"],flush=True)
    if not records or lock.sha(source) != source_sha or lock.seal(raw) != manifest:
        raise ValueError("absent baseline or changed source")
    lock.write(out/"conditional.json",dict(manifest_sha256=manifest["manifest_sha256"],
                source_sha256=lock.sha(source),baseline=baseline,primary_credit=False,records=records))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("primary",type=Path)
    ap.add_argument("source",type=Path)
    ap.add_argument("output",type=Path)
    ap.add_argument("--baseline",default="human")
    options = ap.parse_args()
    run(options.primary,options.output,options.source,options.baseline)
