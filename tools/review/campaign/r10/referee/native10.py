# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent native, preservation, mechanical and connectivity checks."""
from __future__ import annotations

from collections import Counter, defaultdict
from itertools import combinations
import os
import re
from pathlib import Path
import shutil
import subprocess
import tempfile
from time import perf_counter
from types import SimpleNamespace

import numpy as np
import shapely as sh
from shapely import affinity

import cold8
import gate9
import verify
from haslam.board import transform
from haslam.board.kicad_file import load
from haslam.place.legalize import pad_shape
from haslam.route.arcs import track_coords

from lock10 import PCB, SIDES, digest, fixture, read, sha


def drc(path, dest, refill=False):
    cmd = [os.environ["HASLAM_KICAD_CLI"], "pcb", "drc", "--format", "json",
           "--all-track-errors", "--severity-all", "--units", "mm", "--output", str(dest)]
    if refill:
        cmd += ["--refill-zones", "--save-board"]
    subprocess.run([*cmd, str(path)], check=True, capture_output=True, timeout=300)
    report = read(dest)
    violations = report["violations"]
    def count(level, excluded=False):
        return dict(Counter(v["type"] for v in violations
                            if v["severity"] == level and bool(v.get("excluded")) == excluded))
    return dict(errors=count("error"), excluded_errors=count("error", True),
                warnings=count("warning"), excluded_warnings=count("warning", True),
                opens=len(report["unconnected_items"]), version=report["kicad_version"],
                ignored=report.get("ignored_checks", []), report_sha256=sha(dest))


def saved_copper(snapshot):
    """Build exact layer sets in mm from KiCad's own saved, unfractured rings."""
    grouped = defaultdict(list)
    repairs, unidentified = [], []
    for z in snapshot["zones"]:
        if not z["net"] and z["polygons_nm"]:
            unidentified.append(z["uuid"])
        for rings in z["polygons_nm"]:
            if any(len(r) < 3 for r in rings):
                raise ValueError("invalid KiCad ring")
            outer, *holes = [np.array(r, dtype=float) / 1e6 for r in rings]
            g = sh.Polygon(outer, holes)
            if not g.is_valid:
                repairs.append(z["uuid"])
                g = sh.make_valid(g)
            parts = [p for p in sh.get_parts(g) if p.geom_type == "Polygon" and p.area > 0]
            if not parts:
                raise ValueError("unresolved zone island")
            grouped[z["net"], z["layer"]].extend(parts)
    # Preserve actual native rings. Grid-normalizing their union can close
    # a seam along two independently clipped same-net polygons. dc10 tests
    # that operation as a separate sensitivity, never as the measured board.
    out = {}
    for (n, l), polygons in grouped.items():
        out.setdefault(n, {})[l] = polygons
    return out, dict(opens=snapshot["opens"], repaired_zones=sorted(set(repairs)),
                     netless_zone_ids=sorted(set(unidentified)), zones=len(snapshot["zones"]),
                     saved_polygons=sum(len(g) for g in grouped.values()))


def fv_input(fills):
    """Only a translation of the native snapshot for the R8 Cartesian solver."""
    return SimpleNamespace(layers=[SimpleNamespace(net=n, layer=l, polygons=gs,
                                                   status="saved_unverified")
                                   for n, layers in fills.items() for l, gs in layers.items()])


def changed_fills(a, b):
    changes = {}
    for n in sorted(a.keys() | b.keys()):
        for l in sorted(a.get(n, {}).keys() | b.get(n, {}).keys()):
            def shape(f):
                return sh.union_all(f.get(n, {}).get(l, []))
            delta = sh.symmetric_difference(shape(a), shape(b)).area
            if delta:
                changes.setdefault(n, {})[l] = delta
    return changes


def graph(b, fills):
    """Independent per-net copper islands. Repeated pin numbers stay separate."""
    layers = list(b.stackup.copper)
    shapes = defaultdict(list)
    probes = defaultdict(dict)
    parent = {}
    def find(k):
        while k != parent.setdefault(k, k):
            parent[k] = parent[parent[k]]
            k = parent[k]
        return k
    def add(net, layer, shape, key):
        if net and layer in layers and shape is not None and not shape.is_empty:
            find(key)
            shapes[net, layer].append((key, shape))

    for j, fp in enumerate(b.footprints):
        for i, p in enumerate(fp.pads):
            if not p.net or p.kind == "np_thru_hole":
                continue
            key = ("pad", j, i)
            probes[p.net][key] = f"{fp.ref}.{p.number}"
            for layer in layers:
                if layer in p.layers:
                    g = transform.place_geom(pad_shape(p, layer), fp.x, fp.y, fp.rot, fp.side)
                    add(p.net, layer, g, key)
    for i, via in enumerate(b.vias):
        span = [layers.index(l) for l in via.layers if l in layers]
        if len(span) < 2:
            raise ValueError("unsupported via span")
        p = sh.Point(via.x, via.y).buffer(via.size/2, quad_segs=32)
        for layer in layers[min(span):max(span)+1]:
            add(via.net, layer, p, ("via", i))
    for i, track in enumerate(b.tracks):
        p = sh.LineString(track_coords(track)).buffer(track.width/2, quad_segs=32)
        add(track.net, track.layer, p, ("track", i))
    for kind, source in (("zone", fills), ("graphic", b.copper)):
        for net, by_layer in source.items():
            for layer, parts in by_layer.items():
                for i, p in enumerate(parts):
                    add(net, layer, p, (kind, net, layer, i))

    area, islands, via_count = defaultdict(float), defaultdict(set), Counter()
    for (net, layer), pairs in shapes.items():
        keys, parts = zip(*pairs)
        a, z = sh.STRtree(parts).query(parts, predicate="intersects")
        for j, i in zip(a, z):
            if j < i:
                parent[find(keys[i])] = find(keys[j])
        area[net] += float(sh.union_all(parts).area)
    for (net, layer), pairs in shapes.items():
        islands[net].update(find(k) for k, _ in pairs)
    for v in b.vias:
        if v.net:
            via_count[v.net] += 1
    out = {}
    for net in sorted(islands.keys() | probes.keys()):
        pins = probes[net]
        clusters = defaultdict(list)
        for key, token in pins.items():
            clusters[find(key)].append(token)
        out[net] = dict(pads=len(pins), pad_groups=sorted(sorted(p) for p in clusters.values()),
                        open_groups=max(0, len(clusters)-1), islands=len(islands[net]),
                        floating_islands=len(islands[net] - clusters.keys()),
                        via=via_count[net], plan_area_mm2=area[net])
    return out


def _normalize(board):
    # KiCad 10 serializes an omitted disabled placement flag on older rule
    # areas as an explicit false plus empty sheet name. All active values,
    # layers, outlines, permissions and nonempty selectors remain significant.
    for k in board.keepouts:
        if isinstance(k.placement, dict) and k.placement.get("enabled") is False:
            if not any(k.placement.values()):
                k.placement = None
    return board


def _geometry(source, board, anchors):
    """Exhaustive, independent same-face assembly test at KiCad's nm grid."""
    def parts(b):
        count = Counter(f.ref for f in b.footprints if f.pads)
        out = {}
        for f in b.footprints:
            if not f.pads:
                continue
            key = f.ref
            if count[key] != 1:
                if any(p.net or not p.drill for p in f.pads):
                    raise ValueError("ambiguous populated reference")
                key = "@uuid:"+f.uuid
                if key in out:
                    raise ValueError("ambiguous drill")
            out[key] = f
        return out
    def pose(f):
        return (round(f.x*1e6), round(f.y*1e6), round((f.rot % 360)*1e6) % 360000000, f.side)
    expected, actual = parts(source), parts(board)
    changed = [k for k in anchors if k not in expected or k not in actual
               or pose(expected[k]) != pose(actual[k])]
    outline = sh.union_all(board.outline, grid_size=1e-6)
    if not outline.area or not outline.is_valid:
        raise ValueError("missing or invalid board outline")
    outside, missing, overlaps, access = [], [], [], []
    regions = []
    for k, f in actual.items():
        if "fiducial" in f.lib_id.lower():
            continue
        if not (f.body or f.courtyard):
            missing.append(k)
        both = ((f.side, f.courtyard or f.body),
                ("B" if f.side == "F" else "F", f.courtyard_back))
        for side, local in both:
            if not local:
                continue
            g = sh.union_all(local)
            if f.side == "B":
                g = affinity.scale(g, 1, -1, origin=(0, 0))
            g = affinity.translate(affinity.rotate(g, -f.rot, origin=(0, 0)), f.x, f.y)
            g = sh.set_precision(g, 1e-6)
            if k not in anchors and g.difference(outline).area:
                outside.append(k)
            regions.append((side, k, "body", g))
            # Reserve the nearest straight path only for identified side-entry
            # anchors. No claim is made about vertical access or cable bends.
            name = (f.lib_id+" "+f.value).lower()
            if (k not in anchors or side != f.side or re.search("vertical|top.entry", name)
                    or not re.search("horizontal|right.angle|side.entry|terminalblock|fpc|ffc", name)):
                continue
            x0, y0, x1, y1 = outline.bounds
            x, y, u, v = g.bounds
            gap, rect = min((x-x0, (x0, y, x, v)), (y-y0, (x, y0, u, y)),
                            (x1-u, (u, y, x1, v)), (y1-v, (x, v, u, y1)))
            if gap > 0:
                regions.append((side, k, "approach", sh.box(*rect)))
    for (a, u, i, g), (b, v, j, h) in combinations(regions, 2):
        if a == b and u != v:
            delta = sh.intersection(g, h, grid_size=1e-6).area
            if delta:
                bucket = access if "approach" in (i, j) else overlaps
                bucket.append(dict(pair=[u, v], side=a, types=[i, j], mm2=delta))
    return dict(changed_anchors=changed, outside=outside, missing_bodies=missing,
                overlaps=overlaps, inferred_access=access,
                feasible_2d=not (changed or outside or missing or overlaps or access))


def _rules(b):
    return {k:v for k, v in vars(b.rules).items() if k != "source"}


def _outline_topology(board):
    """Keep islands, component-owned cutouts and holes independently protected."""
    if any(f.edge_cuts for f in board.footprints):
        return None
    area = sh.union_all(board.outline)
    if area.is_empty or not area.is_valid or area.geom_type not in ("Polygon", "MultiPolygon"):
        return None
    return sorted(len(g.interiors) for g in sh.get_parts(area))


def _analytic_outline(source_path, submitted_path):
    with tempfile.TemporaryDirectory() as scratch:
        result = Path(scratch)/"outlines.json"
        command = [os.environ["HASLAM_KICAD_PYTHON"], str(Path(__file__).with_name("snapshot10.py")),
                   "--compare-outlines", str(result), str(source_path), str(submitted_path)]
        subprocess.run(command, check=True, capture_output=True, timeout=120)
        return read(result)


def identity(source, board, anchors, source_path, submitted_path, *, before=None, preserve=()):
    """Keep every original failure unless the outline alone has an exact proof."""
    errors = cold8.identity(_normalize(source), _normalize(board), anchors,
                            parent=before, protected=preserve)
    witness = None
    if "outline" in errors and source_path and submitted_path:
        # A different drawing order or sub-nm serialization can move vertices
        # of sampled arcs even when KiCad sees identical analytic controls.
        u, v = _outline_topology(source), _outline_topology(board)
        witness = dict(source_holes=u, submitted_holes=v, accepted=False)
        if u and u == v:
            proof = _analytic_outline(source_path, submitted_path)
            witness["native"] = proof
            if proof["equal"] and proof["source"] and proof["source"] == proof["submitted"]:
                errors.remove("outline")
                witness["accepted"] = True
    return errors, witness


def check_identity(source, board, anchors, issues, label, *, before=None, preserve=(),
                   source_path=None, submitted_path=None, outline_checks=None):
    errors, witness = identity(source, board, anchors, source_path, submitted_path,
                               before=before, preserve=preserve)
    if witness and outline_checks is not None:
        outline_checks[label] = witness
    geometry = _geometry(source, board, anchors)
    if not geometry["feasible_2d"]:
        errors.append("mechanical feasibility")
    if _rules(source) != _rules(board):
        errors.append("effective design rules")
    source_locks = {f.ref for f in source.footprints if f.locked and f.pads}
    if source_locks - {f.ref for f in board.footprints if f.locked}:
        errors.append("removed component locks")
    issues.extend(label+" "+x for x in errors)
    return geometry


def check(row, record, dest):
    start = perf_counter()
    dest.mkdir(exist_ok=False, parents=True)
    inputs = fixture(row["data"])
    issues = []
    paths = {}
    for key, path in (("source", inputs["source"+PCB]), ("candidate", row["file"]),
                      ("before", row.get("before")), ("refill", row["file"])):
        if not path:
            continue
        target = dest/(key+PCB)
        paths[key] = target
        shutil.copyfile(path, target)
        for ext in SIDES:
            expected = inputs.get("source"+ext)
            existing = Path(path).with_suffix(ext)
            if key in ("before", "candidate"):
                if existing.is_file() != bool(expected):
                    issues.append(key+" unmatched project "+ext)
                elif expected:
                    compare = cold8.process if ext == ".kicad_pro" else sha
                    if compare(existing) != compare(expected):
                        issues.append(key+" different project "+ext)
            if expected:
                shutil.copyfile(expected, target.with_suffix(ext))
    path = paths["refill"]
    source = load(paths["source"])
    anchors = read(inputs["fixed.json"])
    roles = read(inputs["roles.json"])
    loads = read(inputs["loads.json"])
    cold8.validate(loads, [], roles, source)
    preserve = set(roles.get("preserve_nets", []))
    edit = parent = None
    outline = {}
    identity_settings = dict(source_path=paths["source"], outline_checks=outline)
    if "before" in paths:
        lock = record["lock"]
        request = read(row["edit"]) if row.get("edit") else {}
        edit = gate9.gate(row["before"], row["file"], request,
                          editable=roles.get("editable_nets", sorted(loads)),
                          preserve=preserve, assisted=lock["assisted"],
                          source_sha256=lock["before"][PCB], saved_sha256=lock["files"][PCB])
        if not edit["eligible"]:
            issues.append("edit fidelity")
        parent = load(paths["before"])
        check_identity(source, parent, anchors, issues, "before",
                       submitted_path=paths["before"], **identity_settings)
    original = drc(paths["candidate"], dest/"submitted.json")
    refill = drc(path, dest/"refill.json", True)
    # A forward KiCad migration can rewrite the project. Pin the source
    # rules again before reloading the regenerated file.
    for ext in SIDES:
        if "source"+ext in inputs:
            shutil.copyfile(inputs["source"+ext], path.with_suffix(ext))
        elif path.with_suffix(ext).exists():
            raise ValueError("unexpected project sidecar")
    saved = drc(path, dest/"saved.json")
    for k in ("errors", "excluded_errors", "opens", "version"):
        if saved[k] != refill[k]:
            issues.append("refill disagreement "+k)
    check_identity(source, load(paths["candidate"]), anchors, issues, "submitted",
                   before=parent, preserve=preserve, submitted_path=paths["candidate"],
                   **identity_settings)
    board = load(path)
    geometry = check_identity(source, board, anchors, issues, "refilled",
                              before=parent, preserve=preserve, submitted_path=path,
                              **identity_settings)
    opts = ["candidate", "refill"] + (["before"] if parent else [])
    images = dest/"islands.json"
    subprocess.run([os.environ["HASLAM_KICAD_PYTHON"], str(Path(__file__).with_name("snapshot10.py")),
                    str(images), *[str(paths[k]) for k in opts]],
                   check=True, capture_output=True, timeout=300)
    files, snapshots = {}, {}
    for k, snapshot in zip(opts, read(images), strict=True):
        files[k], snapshots[k] = saved_copper(snapshot)
    changed = changed_fills(files["candidate"], files["refill"])
    if parent and preserve.intersection(changed_fills(files["before"], files["refill"])):
        issues.append("protected fill")
    groups = graph(board, files["refill"])
    for n, status in groups.items():
        status["loaded"] = n in loads
        status["protected"] = n in preserve
    unresolved = [n for n, x in groups.items() if x["open_groups"]]
    if unresolved:
        issues.append("geometric pad disconnection")
    def clean(report, k):
        return not any((report["errors"], report["excluded_errors"], report["opens"],
                        snapshots[k]["opens"]))
    submitted_ok = clean(original, "candidate")
    refill_ok = clean(saved, "refill")
    return dict(original=original, refill=refill, saved=saved, edit=edit, geometry=geometry,
                outline_checks=outline,
                submitted_clean=submitted_ok, refill_clean=refill_ok, issues=issues,
                snapshots=snapshots, changed_fill_mm2=changed, nets=groups,
                saved_sha256=sha(path), snapshot_sha256=sha(images),
                rules={ext:sha(p) for ext in SIDES if (p:=path.with_suffix(ext)).is_file()},
                strict=not issues and submitted_ok and refill_ok and not changed,
                seconds=perf_counter()-start), board, files["refill"]
