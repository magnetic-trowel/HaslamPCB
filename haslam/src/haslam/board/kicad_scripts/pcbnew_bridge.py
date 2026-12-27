# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""pcbnew side of haslam.board.pcbnew_io. Runs under KiCad's own Python (stdlib + pcbnew
only), in a separate process from haslam. Every operation writes its JSON result to OUT
and prints one status line ({"ok": ...}) on stdout.

    python pcbnew_bridge.py extract BOARD OUT [--no-courtyards] [--no-outline]
    python pcbnew_bridge.py write-poses BOARD POSES OUT_JSON DEST [--allow-locked] [--keep-upright]
    python pcbnew_bridge.py resave BOARD OUT_JSON DEST
    python pcbnew_bridge.py export-dsn BOARD DSN OUT_JSON [--no-probes]
    python pcbnew_bridge.py import-ses BOARD SES OUT_JSON DEST
    python pcbnew_bridge.py edit-routing BOARD EDITS OUT_JSON DEST
    python pcbnew_bridge.py zone-fills BOARD OUT_JSON
    python pcbnew_bridge.py text-shapes BOARD OUT_JSON
    python pcbnew_bridge.py copper-items BOARD OUT_JSON [--clusters]
    python pcbnew_bridge.py worker

export-dsn: KiCad's Specctra export of BOARD (loaded with its project, so net classes and
the .kicad_dru rules are active), plus what the DSN leaves out, as JSON (see route_info):
design settings, net classes, every pad with its DSN pin id, copper polygons, hole, local
clearances, mask expansion and zone connection; copper graphics and texts, solder-mask
openings drawn as graphics, Edge.Cuts and Margin shapes, zones and rule areas; and KiCad's own rule engine evaluated on probe tracks
and vias of every net on every copper layer (width, via diameter and drill as min/opt/max,
own clearance, annular ring).

import-ses: KiCad's Specctra session import into BOARD (unlocked routing is replaced,
locked routing kept), written to DEST with the plain writer. BOARD is read with the plain
reader. KiCad's import rebuilds connectivity, which can move copper that overlaps a pad
onto that pad's net. Every routing item that was on the board before the import gets its
own net back, and the result lists those items (`renetted`). Items the import created
keep whatever net the import gave them; haslam.board.pcbnew_io checks them against the session.

Every write (write-poses, resave, import-ses, edit-routing) re-reads DEST with the plain
reader and compares it with the board in memory: format stamp, footprints, pads, tracks,
vias, drawings, zones and nets, and the net of every pad and routing item. The result
carries this as `write_check`. pcbnew.LoadBoard/SaveBoard are never used as fallbacks
for the plain reader and writer: when those are missing, the operation fails.

edit-routing: EDITS is JSON {delete: [uuid], width: {uuid: mm}, add: [{net, layer, a, b,
width}], lock_all: bool, unlock_all: bool, keep_locked: [uuid]}; applied to BOARD's tracks
and vias (added tracks are locked with lock_all; unlock_all leaves keep_locked locked),
written to DEST with the plain writer. An added track whose net is not on the board (or is
empty) or whose layer is not an enabled copper layer fails the whole call before
anything is written, listing `unknown_nets` and `unknown_layers`: the alternative is
copper on net 0 or on no layer.

zone-fills: every zone of BOARD (loaded with its project) refilled as kicad-cli's DRC does
with --refill-zones, and its filled copper per copper layer as polygons with holes.

text-shapes: glyph outlines of every visible text on F/B.SilkS and F/B.Cu (footprint fields
and texts with their footprint's uuid, board texts), as KiCad's DRC collides them; footprint
texts also with their footprint turned by 90, 180 and 270 degrees ("turns").

extract: pcbnew's own footprint poses, pads (absolute and footprint-relative), courtyards
(F/B.CrtYd caches), the board outline (GetBoardPolygonOutlines), design rules, net classes
and layers. Lengths in mm, angles in degrees as pcbnew reports them.

write-poses: POSES is a JSON list of {uuid or ref, x, y, rot, side}; a reference must
name exactly one footprint, and unknown, ambiguous or locked footprints fail the whole
call (unless --allow-locked) before anything is written. A side change uses
FOOTPRINT::Flip (left-right, about the footprint's own position); then SetOrientation
(or, with --keep-upright, FOOTPRINT::Rotate by the change, which is SetOrientation plus
KiCad's KeepUpright on footprint texts, as KiCad's own rotate command and footprint
properties dialog do) and SetPosition. Nothing else is touched: the board is read and written with KiCad's
plain S-expression reader and writer (PCB_IO_MGR.Load/Save). pcbnew.LoadBoard and
SaveBoard build connectivity, which gives copper overlapping a pad that pad's net. The
file is written to a temporary directory and moved to DEST, so no project file is written.

worker: serve operations without paying KiCad's start-up (the container and `import pcbnew`,
about a second) per call. Prints {"haslam_worker": "ready"}, then reads requests from stdin,
one JSON line each: {"argv": [OP, ARGS...], "stderr": PATH}. Each request runs in a child
forked from this process as it is after `import pcbnew`, before any board is loaded, so an
operation sees the same pcbnew state as in a process of its own (no project, settings or
board carried over from an earlier request, and its memory is released when it exits); its
stdout and stderr go to PATH. The child prints its status line as above, then the worker
prints {"haslam_worker": "done", "rc": RC} (RC negative: killed by that signal). The worker
exits at the end of stdin, and children die with it.
"""
import ctypes
import json
import os
import shutil
import sys
import tempfile
import uuid as _uuid

# pcbnew prints wx asserts on import and SWIG prints leak warnings at exit, both on stdout.
# Keep a private handle to the real stdout and send fd 1 to stderr for the rest.
_STATUS = os.fdopen(os.dup(1), "w")
os.dup2(2, 1)
import pcbnew  # noqa: E402
import zone_ties  # noqa: E402  (beside this script)

NM = 1e6


def _mm(v):
    return v / NM


def _synth_uuid(fp, index):
    """Same key as haslam.board.kicad_file.synth_uuid (footprints without a usable uuid)."""
    p = fp.GetPosition()
    rm = int(round((fp.GetOrientationDegrees() % 360.0) * 1000)) % 360000
    side = "B" if fp.IsFlipped() else "F"
    return str(_uuid.uuid5(_uuid.NAMESPACE_URL,
                           f"haslam-footprint:{fp.GetFPIDAsString()}:{p.x}:{p.y}:{rm}:{side}:{index}"))


def _keys(board):
    """Each footprint's key: its uuid, or the synthesized key when the uuid repeats an
    earlier footprint's. Also every footprint's synthesized key, for files whose
    footprints had no uuid (pcbnew then invents random ones)."""
    keys, alias, seen = [], {}, set()
    for i, fp in enumerate(board.GetFootprints()):
        u = fp.m_Uuid.AsString()
        a = _synth_uuid(fp, i)
        alias[a] = fp
        keys.append(a if u in seen else u)
        seen.add(u)
    return keys, alias


def _status(obj):
    _STATUS.write(json.dumps(obj) + "\n")
    _STATUS.flush()


def _write(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(obj, f)
    os.replace(tmp, path)


def _load(path):
    board = pcbnew.LoadBoard(path)
    if board is None:
        raise RuntimeError(f"could not load {path}")
    return board


_WARM = []


def _warm_up():
    """pcbnew.LoadBoard sets up what KiCad's reader needs (wx image handlers for embedded
    images); without that, PCB_IO_MGR.Load aborts the whole process on a board with an
    image ("Failed to read image data"). Loading a minimal board once is enough (~5 ms)."""
    if _WARM:
        return
    d = tempfile.mkdtemp(prefix="haslam-warm-")
    try:
        p = os.path.join(d, "warm.kicad_pcb")
        with open(p, "w") as f:
            f.write('(kicad_pcb (version 20240108) (generator "pcbnew") (generator_version "8.0"))\n')
        pcbnew.LoadBoard(p)
    finally:
        shutil.rmtree(d, ignore_errors=True)
    _WARM.append(True)


def _plain_io():
    if not (hasattr(pcbnew, "PCB_IO_MGR") and hasattr(pcbnew.PCB_IO_MGR, "KICAD_SEXP")):
        raise RuntimeError("this pcbnew has no plain S-expression reader/writer (PCB_IO_MGR.KICAD_SEXP); "
                           "haslam does not fall back to LoadBoard/SaveBoard, which move copper onto "
                           "the nets of pads it overlaps")
    return pcbnew.PCB_IO_MGR


def _load_plain(path):
    """The board as KiCad's S-expression reader returns it, with no project and no
    connectivity. pcbnew.LoadBoard builds connectivity, which gives copper overlapping a
    pad that pad's net, and a writer must not carry that into its output. Fails when the
    plain reader is missing or returns nothing; it never falls back to LoadBoard."""
    io = _plain_io()
    _warm_up()
    board = io.Load(io.KICAD_SEXP, path)
    if board is None:
        raise RuntimeError(f"could not load {path} with the plain reader")
    return board


def _stamp(path):
    """The (version N) format stamp at the head of a board file, or None."""
    try:
        with open(path, "rb") as f:
            head = f.read(512).decode("utf-8", "replace")
    except OSError:
        return None
    i = head.find("(version")
    if i < 0:
        return None
    digits = "".join(ch for ch in head[i + 8:i + 30].strip().split(")")[0] if ch.isdigit())
    return int(digits) if digits else None


def _inventory(board):
    """Counts, and the nets of pads, routing items and zones, for the post-write check.
    Pads are compared per footprint as a multiset (pcbnew re-sorts them on save, and pads of
    one footprint may share a uuid); zones as a multiset too (teardrops have no uuid and get
    a new one on every load); routing items by uuid."""
    pads = {}
    n_pads = n_fp_zones = 0
    for fp in board.GetFootprints():
        ref = fp.GetReference()
        # keyed by footprint uuid; footprints that share one (seen in the corpus) pool their pads
        lst = pads.setdefault(fp.m_Uuid.AsString(), [])
        for p in fp.Pads():
            # no position: a pad of a turned part is placed again from its footprint-frame
            # offset on load, which can land 1 nm away from the position in memory
            lst.append((ref, p.GetNumber(), p.GetNetname()))
            n_pads += 1
        n_fp_zones += len(fp.Zones())
    kinds = {"PCB_TRACK": 0, "PCB_ARC": 0, "PCB_VIA": 0}
    tracks = {}
    for t in board.GetTracks():
        c = t.GetClass()
        kinds[c] = kinds.get(c, 0) + 1
        tracks[t.m_Uuid.AsString()] = t.GetNetname()
    zones = sorted((z.GetNetname(), bool(z.GetIsRuleArea()), z.GetAssignedPriority(), z.Outline().FullPointCount())
                   for z in board.Zones())

    def dkey(owner, d):
        bb = d.GetBoundingBox()
        return (owner, d.GetClass(), int(d.GetLayer()), bb.GetX(), bb.GetY(), bb.GetWidth(), bb.GetHeight())
    # board and footprint drawings, by geometry: KiCad's writer keeps them in std::sets whose
    # order ignores the uuid, so coincident duplicates are written once
    drawings = [dkey("", d) for d in board.GetDrawings()]
    for fp in board.GetFootprints():
        drawings += [dkey(fp.m_Uuid.AsString(), g) for g in fp.GraphicalItems()]
    counts = dict(footprints=len(board.GetFootprints()), pads=n_pads, tracks=kinds["PCB_TRACK"],
                  arcs=kinds["PCB_ARC"], vias=kinds["PCB_VIA"], drawings=len(board.GetDrawings()),
                  zones=len(zones), footprint_zones=n_fp_zones,
                  nets=sum(1 for n in board.GetNetsByName().keys() if str(n)))
    return counts, pads, tracks, zones, drawings


def _multiset_diff(a, b):
    """Entries of list a not matched in list b."""
    left = {}
    for x in b:
        left[x] = left.get(x, 0) + 1
    out = []
    for x in a:
        if left.get(x):
            left[x] -= 1
        else:
            out.append(x)
    return out


def _check_written(board, stamp_in, dest):
    """Re-read DEST plainly and compare it with the board in memory that was saved there:
    stamps, counts, and every pad's, routing item's and zone's net."""
    c0, p0, t0, z0, d0 = _inventory(board)
    c1, p1, t1, z1, d1 = _inventory(_load_plain(dest))
    out = dict(stamp_in=stamp_in, stamp_out=_stamp(dest), counts=c0,
               counts_changed={k: [c0[k], c1.get(k)] for k in c0 if c0[k] != c1.get(k)})
    ex = []
    pads_changed = 0
    for u, lst in p0.items():
        d = _multiset_diff(lst, p1.get(u, []))
        pads_changed += len(d)
        ex += [["pad", f"{x[0]}.{x[1]}", x[2]] for x in d[:3]]
    tracks_changed = sum(1 for u in t0 if t1.get(u) != t0[u])
    ex += [["track", u, t0[u], t1.get(u)] for u in t0 if t1.get(u) != t0[u]][:10]
    zd = _multiset_diff(z0, z1)
    ex += [["zone", z[0]] for z in zd[:5]]
    out.update(pads_changed=pads_changed, routing_changed=tracks_changed, zones_changed=len(zd))
    # drawings the writer did not write: merged duplicates (an identical one is still there)
    # or lost; copper ones separately (a lost copper drawing is lost copper)
    have = set(d1)
    dl = _multiset_diff(d0, d1)
    dup = [x for x in dl if x in have]
    gone = [x for x in dl if x not in have]
    out.update(drawings_merged=len(dup), drawings_lost=len(gone),
               copper_drawings_merged=sum(1 for x in dup if pcbnew.IsCopperLayer(x[2])),
               copper_drawings_lost=sum(1 for x in gone if pcbnew.IsCopperLayer(x[2])))
    if gone:
        ex += [["drawing", x[0], x[1], x[2]] for x in gone[:5]]
    if ex:
        out["examples"] = ex[:20]
    return out


def _chain(lc):
    return [[_mm(lc.CPoint(i).x), _mm(lc.CPoint(i).y)] for i in range(lc.PointCount())]


def _polyset(ps):
    out = []
    for i in range(ps.OutlineCount()):
        rings = [_chain(ps.Outline(i))]
        for h in range(ps.HoleCount(i)):
            rings.append(_chain(ps.Hole(i, h)))
        out.append(rings)
    return out


def _layer_names(board, lset, enabled):
    # canonical names (GetLayerName returns user names such as "GND" for In1.Cu)
    return [board.GetStandardLayerName(l) for l in lset.Seq() if l in enabled]


_PAD_ATTR = {pcbnew.PAD_ATTRIB_PTH: "thru_hole", pcbnew.PAD_ATTRIB_SMD: "smd",
             pcbnew.PAD_ATTRIB_CONN: "connect", pcbnew.PAD_ATTRIB_NPTH: "np_thru_hole"}


def extract(path, out, courtyards=True, outline=True):
    board = _load(path)
    enabled = set(board.GetEnabledLayers().Seq())
    fps = []
    keys, _ = _keys(board)
    for fp, key in zip(board.GetFootprints(), keys):
        p = fp.GetPosition()
        rec = dict(uuid=key, kicad_uuid=fp.m_Uuid.AsString(), ref=fp.GetReference(), value=fp.GetValue(),
                   lib_id=fp.GetFPIDAsString(), x=_mm(p.x), y=_mm(p.y),
                   rot=fp.GetOrientationDegrees(), side="B" if fp.IsFlipped() else "F",
                   locked=bool(fp.IsLocked()), attrs=int(fp.GetAttributes()),
                   dnp=bool(fp.IsDNP()), board_only=bool(fp.IsBoardOnly()),
                   fields={f.GetName(): f.GetText() for f in fp.GetFields()}, pads=[])
        for pad in fp.Pads():
            c = pad.GetPosition()
            r = pad.GetFPRelativePosition()
            sz = pad.GetSize(pcbnew.F_Cu)
            rec["pads"].append(dict(
                number=pad.GetNumber(), uuid=pad.m_Uuid.AsString(), x=_mm(c.x), y=_mm(c.y),
                rot=pad.GetOrientationDegrees(), rx=_mm(r.x), ry=_mm(r.y),
                rrot=pad.GetFPRelativeOrientation().AsDegrees(), net=pad.GetNetname(),
                kind=_PAD_ATTR.get(pad.GetAttribute(), str(pad.GetAttribute())),
                size=[_mm(sz.x), _mm(sz.y)], drill=[_mm(pad.GetDrillSizeX()), _mm(pad.GetDrillSizeY())],
                layers=_layer_names(board, pad.GetLayerSet(), enabled)))
        if courtyards:
            rec["courtyard"] = {"F.CrtYd": _polyset(fp.GetCourtyard(pcbnew.F_CrtYd)),
                                "B.CrtYd": _polyset(fp.GetCourtyard(pcbnew.B_CrtYd))}
        fps.append(rec)
    res = dict(ok=True, kicad_version=pcbnew.Version(), path=path, footprints=fps)
    if outline:
        ps = pcbnew.SHAPE_POLY_SET()
        ok = board.GetBoardPolygonOutlines(ps, False)
        res["outline_ok"] = bool(ok)
        res["outline"] = _polyset(ps)
    ds = board.GetDesignSettings()
    res["rules"] = dict(clearance=_mm(ds.m_MinClearance), track_min=_mm(ds.m_TrackMinWidth),
                        via_min=_mm(ds.m_ViasMinSize), edge_clearance=_mm(ds.m_CopperEdgeClearance),
                        hole_clearance=_mm(ds.m_HoleClearance), via_drill_min=_mm(ds.m_MinThroughDrill),
                        hole_to_hole=_mm(ds.m_HoleToHoleMin), annular_min=_mm(ds.m_ViasMinAnnularWidth),
                        microvia_min=_mm(ds.m_MicroViasMinSize), microvia_drill_min=_mm(ds.m_MicroViasMinDrill),
                        max_error=_mm(ds.m_MaxError))
    res["thickness"] = _mm(ds.GetBoardThickness())
    res["copper"] = [board.GetStandardLayerName(l) for l in board.GetEnabledLayers().CuStack()]
    nets = {}
    for code, item in board.GetNetInfo().NetsByNetcode().items():
        name = item.GetNetname()
        if name:
            nets[name] = item.GetNetClassName()
    res["netclass"] = nets
    _write(out, res)
    _status(dict(ok=True, footprints=len(fps)))


_COPPER = ("footprints", "pads", "tracks", "arcs", "vias", "zones", "footprint_zones", "nets")


def _save(board, dest, src=None):
    """Write the board with KiCad's plain S-expression writer. pcbnew.SaveBoard first
    rebuilds connectivity, which gives copper under a moved pad that pad's net (a GND
    track became Net-(U1B-K) in a test); PCB_IO_MGR.Save writes the board as it is.
    The file goes to a temporary directory first, so no project file is written. With
    SRC (the file the board was read from), the written file is re-read and checked
    against the board in memory before it replaces DEST: a file whose copper items or nets
    differ is never moved into place (RuntimeError). Returns the check, or None."""
    io = _plain_io()
    stamp_in = _stamp(src) if src else None    # before DEST is written: they may be one file
    d = tempfile.mkdtemp(prefix="haslam-save-")
    try:
        tmp = os.path.join(d, os.path.basename(dest))
        io.Save(io.KICAD_SEXP, tmp, board)
        if not os.path.exists(tmp) or os.path.getsize(tmp) == 0:
            raise RuntimeError(f"the plain writer wrote nothing for {dest}")
        check = None
        if src:
            check = _check_written(board, stamp_in, tmp)
            copper = {k: v for k, v in check["counts_changed"].items() if k in _COPPER}
            if (copper or check["pads_changed"] or check["routing_changed"] or check["zones_changed"]
                    or check["copper_drawings_lost"]):
                raise RuntimeError(f"KiCad's writer changed copper or nets (nothing written to {dest}): "
                                   + json.dumps(dict(counts=copper, pads=check["pads_changed"],
                                                     routing=check["routing_changed"],
                                                     zones=check["zones_changed"],
                                                     copper_drawings=check["copper_drawings_lost"],
                                                     examples=check.get("examples", [])[:5])))
        shutil.move(tmp, dest)
        return check
    finally:
        shutil.rmtree(d, ignore_errors=True)


def _save_checked(board, src, dest):
    """_save with the post-write check (see the module docstring)."""
    return _save(board, dest, src)


def write_poses(path, poses_path, out, dest, allow_locked=False, keep_upright=False):
    with open(poses_path) as f:
        poses = json.load(f)
    board = _load_plain(path)
    keys, alias = _keys(board)
    by_uuid, by_ref = dict(alias), {}
    for fp, key in zip(board.GetFootprints(), keys):
        by_uuid.setdefault(key, fp)
        by_ref.setdefault(fp.GetReference(), []).append(fp)
    missing, ambiguous, locked, seen = [], [], [], set()
    todo = []
    for p in poses:
        key = p.get("uuid") or p.get("ref")
        fp = by_uuid.get(key)
        if fp is None:
            cands = by_ref.get(key, [])
            if len(cands) > 1:
                ambiguous.append(key)
                continue
            fp = cands[0] if cands else None
        if fp is None:
            missing.append(key)
            continue
        if id(fp) in seen:
            ambiguous.append(key)
            continue
        seen.add(id(fp))
        if fp.IsLocked() and not allow_locked:
            locked.append(fp.GetReference())
            continue
        todo.append((fp, p))
    if missing or ambiguous or locked:
        res = dict(ok=False, error=f"{len(missing)} unknown footprints, {len(ambiguous)} ambiguous or repeated "
                                   f"references, {len(locked)} locked footprints",
                   missing=missing[:50], ambiguous=ambiguous[:50], locked=locked[:50])
        _write(out, res)
        _status(dict(ok=False, error=res["error"]))
        return
    moved = flipped = 0
    for fp, p in todo:
        back = p["side"] == "B"
        if bool(fp.IsFlipped()) != back:
            fp.Flip(fp.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
            flipped += 1
        if keep_upright:
            turn = float(p["rot"]) - fp.GetOrientationDegrees()
            if abs(turn) > 1e-9:
                fp.Rotate(fp.GetPosition(), pcbnew.EDA_ANGLE(turn, pcbnew.DEGREES_T))
        else:
            fp.SetOrientation(pcbnew.EDA_ANGLE(float(p["rot"]), pcbnew.DEGREES_T))
        fp.SetPosition(pcbnew.VECTOR2I(int(round(float(p["x"]) * NM)), int(round(float(p["y"]) * NM))))
        moved += 1
    check = _save_checked(board, path, dest)
    _write(out, dict(ok=True, moved=moved, flipped=flipped, path=dest, write_check=check))
    _status(dict(ok=True, moved=moved, flipped=flipped))


def resave(path, out, dest):
    check = _save_checked(_load_plain(path), path, dest)
    _write(out, dict(ok=True, path=dest, write_check=check))
    _status(dict(ok=True))


# ----------------------------------------------------------------------------- routing
# Used by haslam.route: the Specctra round trip and what the DSN cannot carry. Lengths in mm,
# board coordinates (y down), polygons as lists of rings.

class _MinOptMax(ctypes.Structure):
    """KiCad's MINOPTMAX<int> (libs/core/include/core/minoptmax.h): SWIG returns it as an
    unwrapped pointer, so its fields are read in place."""
    _fields_ = [("is_null", ctypes.c_bool), ("min", ctypes.c_int), ("opt", ctypes.c_int),
                ("max", ctypes.c_int), ("has_min", ctypes.c_bool), ("has_opt", ctypes.c_bool),
                ("has_max", ctypes.c_bool)]


def _mom(obj):
    """[min, opt, max] in mm (None where unset) of a MINOPTMAX<int> returned by SWIG."""
    try:
        m = _MinOptMax.from_address(int(obj))
    except (TypeError, ValueError):
        return None
    if m.is_null:
        return [None, None, None]
    return [_mm(m.min) if m.has_min else None, _mm(m.opt) if m.has_opt else None,
            _mm(m.max) if m.has_max else None]


def _xy(p):
    return [_mm(p.x), _mm(p.y)]


def _item_poly(item, layer, max_error, clearance=0, inside=False):
    ps = pcbnew.SHAPE_POLY_SET()
    item.TransformShapeToPolygon(ps, layer, int(clearance), int(max_error),
                                 pcbnew.ERROR_INSIDE if inside else pcbnew.ERROR_OUTSIDE)
    ps.Simplify()
    return _polyset(ps)


def _component_ids(board):
    """KiCad's DSN component ids (specctra_export.cpp FromBOARD): the reference, REF** when
    empty, uniquified case-insensitively with _1, _2 ... in footprint order."""
    used, out = set(), []
    for fp in board.GetFootprints():
        ref = fp.GetReference() or "REF**"
        unique, k = ref, 0
        while unique.lower() in used:
            k += 1
            unique = f"{ref}_{k}"
        used.add(unique.lower())
        out.append(unique)
    return out


def _is_round_keepout(pad):
    """specctra_export.cpp isRoundKeepout: a circular pad whose drill fills it, or without
    copper, is exported as a round keepout instead of a pin."""
    al = pcbnew.PADSTACK.ALL_LAYERS
    if pad.GetShape(al) == pcbnew.PAD_SHAPE_CIRCLE:
        if pad.GetDrillSize().x >= pad.GetSize(al).x:
            return True
        if not _has_copper(pad):
            return True
    return False


def _has_copper(pad):
    return any(pcbnew.IsCopperLayer(l) for l in pad.GetLayerSet().Seq())


def _pin_ids(fp):
    """DSN pin id per pad (None for pads that are not pins), as makeIMAGE names them:
    the pad number, with @1, @2 ... appended to repeats within the footprint."""
    pinmap, out = {}, []
    for pad in fp.Pads():
        if _is_round_keepout(pad) or not _has_copper(pad):
            out.append(None)
            continue
        num = pad.GetNumber()
        if num != "" and num not in pinmap:
            pinmap[num] = 0
            out.append(num)
        else:
            pinmap[num] = pinmap.get(num, 0) + 1
            out.append(f"{num}@{pinmap[num]}")
    return out


_ZC = {-1: "inherited", 0: "none", 1: "thermal", 2: "full"}


def _design_settings(board):
    ds = board.GetDesignSettings()
    out = {}
    for key, attr in (("min_clearance", "m_MinClearance"), ("min_track", "m_TrackMinWidth"),
                      ("min_conn", "m_MinConn"), ("min_via", "m_ViasMinSize"),
                      ("min_annular", "m_ViasMinAnnularWidth"), ("min_drill", "m_MinThroughDrill"),
                      ("min_uvia", "m_MicroViasMinSize"), ("min_uvia_drill", "m_MicroViasMinDrill"),
                      ("hole_clearance", "m_HoleClearance"), ("hole_to_hole", "m_HoleToHoleMin"),
                      ("edge_clearance", "m_CopperEdgeClearance"), ("mask_expansion", "m_SolderMaskExpansion"),
                      ("mask_min_web", "m_SolderMaskMinWidth"), ("mask_to_copper", "m_SolderMaskToCopperClearance"),
                      ("max_error", "m_MaxError"), ("zone_clearance", "m_ZoneClearance"),
                      ("zone_min_thickness", "m_ZoneMinThickness"), ("thermal_spoke", "m_ThermalReliefSpokeWidth")):
        if hasattr(ds, attr):
            out[key] = _mm(getattr(ds, attr))
    for key, attr in (("min_resolved_spokes", "m_MinResolvedSpokes"),
                      ("allow_mask_bridges_in_fps", "m_AllowSoldermaskBridgesInFPs"),
                      ("tent_vias_front", "m_TentViasFront"), ("tent_vias_back", "m_TentViasBack")):
        if hasattr(ds, attr):
            v = getattr(ds, attr)
            out[key] = bool(v) if isinstance(v, bool) else int(v)
    return out


def _netclasses(board):
    """Effective net classes by name (composites such as 'HS,Default' included); a net's
    NETINFO_ITEM.GetNetClass() comes back unwrapped from SWIG, NET_SETTINGS' does not."""
    out = {}
    ns = board.GetDesignSettings().m_NetSettings
    for code, net in board.GetNetInfo().NetsByNetcode().items():
        name = net.GetNetClassName()
        if name in out:
            continue
        nc = ns.GetEffectiveNetClass(net.GetNetname()) if net.GetNetname() else ns.GetDefaultNetclass()
        # GetConstituentNetclasses() comes back unwrapped from SWIG; a composite class is
        # named by joining its constituents with ',' (see transform-math-pitfalls.md)
        rec = dict(constituents=[c for c in name.split(",") if c])
        for key, has, get in (("clearance", "HasClearance", "GetClearance"),
                              ("track_width", "HasTrackWidth", "GetTrackWidth"),
                              ("via_diameter", "HasViaDiameter", "GetViaDiameter"),
                              ("via_drill", "HasViaDrill", "GetViaDrill"),
                              ("uvia_diameter", "HasuViaDiameter", "GetuViaDiameter"),
                              ("uvia_drill", "HasuViaDrill", "GetuViaDrill"),
                              ("dp_width", "HasDiffPairWidth", "GetDiffPairWidth"),
                              ("dp_gap", "HasDiffPairGap", "GetDiffPairGap")):
            try:
                rec[key] = _mm(getattr(nc, get)()) if getattr(nc, has)() else None
            except AttributeError:
                rec[key] = None
        out[name] = rec
    return out


_PAD_PROPS = None


def _pad_prop(pad):
    """The pad's fabrication property as the rule language names it (ENUM_MAP<PAD_PROP>)."""
    global _PAD_PROPS
    if _PAD_PROPS is None:
        names = (("NONE", "None"), ("BGA", "BGA pad"), ("FIDUCIAL_GLBL", "Fiducial, global to board"),
                 ("FIDUCIAL_LOCAL", "Fiducial, local to footprint"), ("TESTPOINT", "Test point pad"),
                 ("HEATSINK", "Heatsink pad"), ("CASTELLATED", "Castellated pad"),
                 ("MECHANICAL", "Mechanical pad"), ("PRESSFIT", "Press-fit pad"))
        _PAD_PROPS = {getattr(pcbnew, "PAD_PROP_" + k): v for k, v in names if hasattr(pcbnew, "PAD_PROP_" + k)}
    try:
        return _PAD_PROPS.get(int(pad.GetProperty()), "None")
    except Exception:
        return "None"


def _hole(pad):
    if not pad.HasHole():
        return None
    hs = pad.GetEffectiveHoleShape()
    seg = hs.GetSeg()
    return dict(a=_xy(seg.A), b=_xy(seg.B), width=_mm(hs.GetWidth()),
                plated=pad.GetAttribute() != pcbnew.PAD_ATTRIB_NPTH)


def _pads(board, cu, max_error, comp_ids):
    out = []
    ds = board.GetDesignSettings()
    for fi, fp in enumerate(board.GetFootprints()):
        pins = _pin_ids(fp)
        fp_rec = dict(ref=fp.GetReference(), comp=comp_ids[fi], fp_index=fi, lib=fp.GetFPIDAsString(),
                      fp_clearance=None, allow_bridges=False, net_tie=False)
        lc = fp.GetLocalClearance()
        fp_rec["fp_clearance"] = None if lc is None else _mm(lc)
        if hasattr(fp, "AllowSolderMaskBridges"):
            fp_rec["allow_bridges"] = bool(fp.AllowSolderMaskBridges())
        if hasattr(fp, "IsNetTie"):
            fp_rec["net_tie"] = bool(fp.IsNetTie())
        for pad, pin in zip(fp.Pads(), pins):
            flash = [l for l in cu if pad.IsOnLayer(l) and pad.FlashLayer(l)]
            mode = None
            if not flash and pad.HasHole() and pad.GetAttribute() == pcbnew.PAD_ATTRIB_PTH \
                    and hasattr(pad, "GetUnconnectedLayerMode"):
                # a plated pad whose copper KiCad removes on every layer nothing connects on
                # (remove_unused_layers, keep_end_layers no), with nothing connected yet: it has no
                # copper now, but a track of its net that meets it on a layer joins it there and its
                # ring comes back (KiCad's ratsnest counts it as a pad to reach). Exported as it is
                # once connected, on every copper layer it may flash on (gugray magic eye: J2's
                # pogo pins, fantomsam nixie clock: TR1's pins dropped, their nets seen whole)
                flash = [l for l in cu if pad.IsOnLayer(l) and pad.ConditionallyFlashed(l)]
                if flash:
                    mode = pad.GetUnconnectedLayerMode()
                    pad.SetUnconnectedLayerMode(pcbnew.UNCONNECTED_LAYER_MODE_KEEP_ALL)
            layers = [board.GetStandardLayerName(l) for l in flash]
            polys = {}
            shapes = set()
            conn = {}
            try:
                for l in flash:
                    rings = _item_poly(pad, l, max_error)
                    key = json.dumps(rings)
                    polys[board.GetStandardLayerName(l)] = rings
                    shapes.add(key)
                    # the copper KiCad's connectivity tests: its arcs are not grown by the
                    # outside error (a round pad tangent to a square one of its net is apart in
                    # KiCad: bitwiseajeet esp32's U5 ground vias at its pads' edges)
                    inner = _item_poly(pad, l, max_error, inside=True)
                    if json.dumps(inner) != key:
                        conn[board.GetStandardLayerName(l)] = inner
            finally:
                if mode is not None:
                    pad.SetUnconnectedLayerMode(mode)
            rec = dict(fp_rec, number=pad.GetNumber(), pin=pin, net=pad.GetNetname(), uuid=pad.m_Uuid.AsString(),
                       attr={pcbnew.PAD_ATTRIB_PTH: "pth", pcbnew.PAD_ATTRIB_SMD: "smd",
                             pcbnew.PAD_ATTRIB_CONN: "conn", pcbnew.PAD_ATTRIB_NPTH: "npth"}.get(pad.GetAttribute(), "?"),
                       pos=_xy(pad.GetPosition()), layers=layers, hole=_hole(pad),
                       local_clearance=None if pad.GetLocalClearance() is None else _mm(pad.GetLocalClearance()),
                       override=None if pad.GetClearanceOverrides(None) is None else _mm(pad.GetClearanceOverrides(None)),
                       own_clearance={board.GetStandardLayerName(l): _mm(pad.GetOwnClearance(l)) for l in cu
                                      if pad.IsOnLayer(l)},
                       mask={}, zone_connection=_ZC.get(int(pad.GetZoneConnectionOverrides(None)), "inherited"),
                       thermal_gap=None, spoke_width=None, spoke_angle=pad.GetThermalSpokeAngleDegrees(),
                       orient=pad.GetOrientationDegrees(),
                       round_keepout=_is_round_keepout(pad), fab=_pad_prop(pad),
                       drilled=bool(pad.HasHole() and pad.GetDrillSizeX() == pad.GetDrillSizeY()),
                       flash_on_connect=mode is not None)
            if conn:
                rec["conn_by_layer"] = conn
            if len(shapes) == 1 and polys:
                rec["poly"] = next(iter(polys.values()))
            else:
                rec["poly_by_layer"] = polys
            for side, ml in (("F", pcbnew.F_Mask), ("B", pcbnew.B_Mask)):
                if pad.IsOnLayer(ml):
                    rec["mask"][side] = _mm(pad.GetSolderMaskExpansion(ml))
            g = pad.GetLocalThermalGapOverride(None) if hasattr(pad, "GetLocalThermalGapOverride") else None
            rec["thermal_gap"] = _mm(g) if g else None
            s = pad.GetLocalSpokeWidthOverride(None) if hasattr(pad, "GetLocalSpokeWidthOverride") else None
            rec["spoke_width"] = _mm(s) if s else None
            out.append(rec)
    return out


def _graphic_rec(board, item, owner, cu, max_error):
    """A copper graphic or text: its polygon on each copper layer it is on, and its net."""
    rec = dict(cls=item.GetClass(), owner=owner, net=item.GetNetname() if hasattr(item, "GetNetname") else "",
               layers={})
    for l in cu:
        if item.IsOnLayer(l):
            try:
                rec["layers"][board.GetStandardLayerName(l)] = _item_poly(item, l, max_error)
            except Exception as e:  # odd items (images, tables) are reported, not fatal
                rec.setdefault("errors", []).append(f"{type(e).__name__}: {e}")
    return rec if rec["layers"] else None


def _edge_rec(board, shape, owner):
    """An Edge.Cuts or Margin shape as primitives (the DRC tests edges at zero width on
    Edge.Cuts and at their stroke width on Margin)."""
    t = shape.GetShape()
    rec = dict(owner=owner, layer=board.GetStandardLayerName(shape.GetLayer()), width=_mm(shape.GetWidth()))
    if t == pcbnew.SHAPE_T_SEGMENT:
        rec.update(kind="segment", pts=[_xy(shape.GetStart()), _xy(shape.GetEnd())])
    elif t == pcbnew.SHAPE_T_ARC:
        rec.update(kind="arc", pts=[_xy(shape.GetStart()), _xy(shape.GetArcMid()), _xy(shape.GetEnd())])
    elif t == pcbnew.SHAPE_T_CIRCLE:
        rec.update(kind="circle", center=_xy(shape.GetCenter()), radius=_mm(shape.GetRadius()))
    elif t == pcbnew.SHAPE_T_RECTANGLE:
        r = shape.GetCornerRadius() if hasattr(shape, "GetCornerRadius") else 0
        rec.update(kind="rect", pts=[_xy(shape.GetStart()), _xy(shape.GetEnd())], radius=_mm(r))
    elif t == pcbnew.SHAPE_T_POLY:
        rec.update(kind="poly", rings=_polyset(shape.GetPolyShape()))
    elif t == pcbnew.SHAPE_T_BEZIER:
        shape.RebuildBezierToSegmentsPointsList(int(board.GetDesignSettings().m_MaxError))
        rec.update(kind="polyline", pts=[_xy(p) for p in shape.GetBezierPoints()])
    else:
        return None
    rec["filled"] = bool(shape.IsSolidFill()) if hasattr(shape, "IsSolidFill") else False
    return rec


def _zone_rec(board, z, owner, cu, max_error):
    layers = [board.GetStandardLayerName(l) for l in cu if z.IsOnLayer(l)]
    rec = dict(owner=owner, name=z.GetZoneName(), layers=layers, rings=_polyset(z.Outline()),
               rule_area=bool(z.GetIsRuleArea()))
    if z.GetIsRuleArea():
        rec.update(no_tracks=bool(z.GetDoNotAllowTracks()), no_vias=bool(z.GetDoNotAllowVias()),
                   no_pads=bool(z.GetDoNotAllowPads()), no_fills=bool(z.GetDoNotAllowZoneFills()),
                   no_footprints=bool(z.GetDoNotAllowFootprints()))
    else:
        lc = z.GetLocalClearance()
        rec.update(net=z.GetNetname(), priority=z.GetAssignedPriority(),
                   clearance=None if lc is None else _mm(lc), min_thickness=_mm(z.GetMinThickness()),
                   pad_connection=_ZC.get(int(z.GetPadConnection()), "thermal"),
                   thermal_gap=_mm(z.GetThermalReliefGap()), spoke_width=_mm(z.GetThermalReliefSpokeWidth()),
                   teardrop=bool(z.IsTeardropArea()) if hasattr(z, "IsTeardropArea") else False)
    return rec


def _probes(board, cu):
    """KiCad's rule engine on a probe track (each net, each copper layer) and a probe through
    via (each net): what the DRC will require of routing that has no partner item."""
    out = {}
    lnames = [board.GetStandardLayerName(l) for l in cu]
    # Probes stay alive until the end: BOARD::m_ItemNetclassCache (hasExactNetclass) is keyed
    # by item address, so a freed probe's address reused by the next one would inherit its
    # net class. Probes are also placed far off the board so area conditions do not match.
    keep = []
    flag = getattr(pcbnew, "ROUTER_TRANSIENT", 0)
    far = board.GetBoardEdgesBoundingBox()
    x0, y0 = far.GetRight() + int(1000 * NM), far.GetBottom() + int(1000 * NM)
    for code, net in board.GetNetInfo().NetsByNetcode().items():
        name = net.GetNetname()
        if code <= 0 or not name:
            continue
        rec = dict(netclass=net.GetNetClassName(), track={}, via={})
        for l, ln in zip(cu, lnames):
            t = pcbnew.PCB_TRACK(board)
            keep.append(t)
            if flag:
                t.SetFlags(flag)
            t.SetLayer(l)
            t.SetNet(net)
            t.SetWidth(100000)
            t.SetStart(pcbnew.VECTOR2I(x0, y0))
            t.SetEnd(pcbnew.VECTOR2I(x0 + 100000, y0))
            rec["track"][ln] = dict(width=_mom(t.GetWidthConstraint()), clearance=_mm(t.GetOwnClearance(l)))
        v = pcbnew.PCB_VIA(board)
        keep.append(v)
        if flag:
            v.SetFlags(flag)
        v.SetPosition(pcbnew.VECTOR2I(x0, y0))
        v.SetNet(net)
        v.SetLayerPair(cu[0], cu[-1])
        v.SetWidth(400000)
        v.SetDrill(200000)
        rec["via"] = dict(diameter=_mom(v.GetWidthConstraint()), drill=_mom(v.GetDrillConstraint()),
                          clearance={ln: _mm(v.GetOwnClearance(l)) for l, ln in zip(cu, lnames)},
                          annulus={ln: _mm(v.GetMinAnnulus(l, None)) for l, ln in zip(cu, lnames)})
        out[name] = rec
    return out


def route_info(board, probes=True):
    cu = list(board.GetEnabledLayers().CuStack())
    max_error = board.GetDesignSettings().m_MaxError
    comp_ids = _component_ids(board)
    info = dict(kicad_version=pcbnew.Version(), copper=[board.GetStandardLayerName(l) for l in cu],
                layer_types={board.GetStandardLayerName(l): int(board.GetLayerType(l)) for l in cu},
                settings=_design_settings(board), netclasses=_netclasses(board))
    nets = {}
    for code, net in board.GetNetInfo().NetsByNetcode().items():
        if code > 0 and net.GetNetname():
            nets[net.GetNetname()] = dict(code=code, netclass=net.GetNetClassName())
    info["nets"] = nets
    info["pads"] = _pads(board, cu, max_error, comp_ids)
    graphics, edges, masks = [], [], []
    edge_layers = (pcbnew.Edge_Cuts, pcbnew.Margin)
    mask_layers = {pcbnew.F_Mask: "F.Mask", pcbnew.B_Mask: "B.Mask"}

    def mask_recs(item, owner):  # solder-mask openings drawn as graphics
        for l, name in mask_layers.items():
            if item.IsOnLayer(l):
                try:
                    if isinstance(item, pcbnew.PCB_TEXT) and not (hasattr(item, "IsKnockout") and item.IsKnockout()):
                        # a text opens the mask along its glyphs (its DRC shape), not its box
                        # (lenaschimmel bestelampe: 'Lampe' on F.Mask, 27 x 7 mm as a box)
                        ps = pcbnew.SHAPE_POLY_SET()
                        item.TransformTextToPolySet(ps, 0, max_error, pcbnew.ERROR_OUTSIDE)
                        ps.Simplify()
                        polys = _polyset(ps)
                    else:
                        polys = _item_poly(item, l, max_error)
                except Exception:  # odd items (images, tables)
                    continue
                if polys:
                    masks.append(dict(layer=name, owner=owner, cls=item.GetClass(), polys=polys))

    for d in board.GetDrawings():
        mask_recs(d, "")
        if d.GetClass() == "PCB_SHAPE" and d.GetLayer() in edge_layers:
            r = _edge_rec(board, d, "")
            if r:
                edges.append(r)
        elif d.IsOnCopperLayer() if hasattr(d, "IsOnCopperLayer") else False:
            r = _graphic_rec(board, d, "", cu, max_error)
            if r:
                graphics.append(r)
    zones = [_zone_rec(board, z, "", cu, max_error) for z in board.Zones()]
    for fi, fp in enumerate(board.GetFootprints()):
        owner = comp_ids[fi]
        items = list(fp.GraphicalItems())
        if hasattr(fp, "GetFields"):
            items += [f for f in fp.GetFields() if f.IsVisible() and any(f.IsOnLayer(l) for l in cu)]
        for g in fp.GraphicalItems():
            mask_recs(g, owner)
        # visible fields (reference, value, ...) placed on a mask layer open the mask as well
        # (gcy bpm: references on F.Mask/B.Mask under other nets' tracks)
        for f in (fp.GetFields() if hasattr(fp, "GetFields") else []):
            if f.IsVisible():
                mask_recs(f, owner)
        for g in items:
            if g.GetClass() == "PCB_SHAPE" and g.GetLayer() in edge_layers:
                r = _edge_rec(board, g, owner)
                if r:
                    edges.append(r)
            elif any(g.IsOnLayer(l) for l in cu):
                r = _graphic_rec(board, g, owner, cu, max_error)
                if r:
                    graphics.append(r)
        for z in fp.Zones():
            zones.append(_zone_rec(board, z, owner, cu, max_error))
    info["graphics"], info["edges"], info["zones"], info["mask_openings"] = graphics, edges, zones, masks
    ps = pcbnew.SHAPE_POLY_SET()
    info["outline_ok"] = bool(board.GetBoardPolygonOutlines(ps, True))
    info["outline"] = _polyset(ps)
    info["tracks"] = sum(1 for t in board.GetTracks())
    info["probes"] = _probes(board, cu) if probes else {}
    return info


def export_dsn(path, dsn, out, probes=True):
    board = _load(path)
    # KiCad exports an arc as its endpoint chord. It can also join a fixed
    # arc to an unlocked segment in one wire with a single lock state.
    # Supply the original tracks for just those nets, before export.
    curved = {t.GetNetname() for t in board.GetTracks() if t.GetClass() == "PCB_ARC"}
    wiring = []
    if curved:
        for t in board.GetTracks():
            if t.GetClass() == "PCB_VIA" or t.GetNetname() not in curved:
                continue
            wiring.append(dict(net=t.GetNetname(), layer=board.GetStandardLayerName(t.GetLayer()),
                               width=_mm(t.GetWidth()), locked=bool(t.IsLocked()),
                               start=_xy(t.GetStart()), end=_xy(t.GetEnd()),
                               mid=_xy(t.GetMid()) if t.GetClass() == "PCB_ARC" else None))
        # GetTracks() is in file order; the router's result depends on the order of its wires
        wiring.sort(key=lambda t: (t["net"], t["layer"], t["start"], t["end"], t["mid"] or [], t["width"], t["locked"]))
    ok = pcbnew.ExportSpecctraDSN(board, dsn)
    if ok is not True:
        raise RuntimeError("ExportSpecctraDSN failed")
    info = route_info(board, probes=probes)
    if wiring:
        info["arc_wiring"] = wiring
    _write(out, dict(ok=True, path=path, dsn=dsn, **info))
    _status(dict(ok=True, pads=len(info["pads"])))


def _content_key(board, t):
    """A routing item's content: kind, net, layer(s), geometry and size in internal units (nm)."""
    cls = t.GetClass()
    if cls == "PCB_VIA":
        p = t.GetPosition()
        return (f"via:{t.GetNetname()}:{int(t.TopLayer())}:{int(t.BottomLayer())}:{p.x}:{p.y}:"
                f"{t.GetWidth(pcbnew.F_Cu)}:{t.GetDrillValue()}")
    a, b = t.GetStart(), t.GetEnd()
    key = f"{cls}:{t.GetNetname()}:{board.GetStandardLayerName(t.GetLayer())}:{a.x}:{a.y}:{b.x}:{b.y}:{t.GetWidth()}"
    if cls == "PCB_ARC":
        m = t.GetMid()
        key += f":{m.x}:{m.y}"
    return key


def _content_uuids(board, items):
    """Give `items` (tracks, arcs and vias new to the board) uuids that are a function of their content, not random
    ones: KiCad saves a board's items in uuid order and haslam reads them back in file order, so random uuids for the
    same copper made later stages see the items in a different order from run to run (and choose differently on
    ties). Equal items are numbered in their content order; a number whose uuid another item of the board already
    has (an equal item an earlier import named) is skipped."""
    mine = {t.m_Uuid.AsString() for t in items}
    taken = {t.m_Uuid.AsString() for t in board.GetTracks()} - mine
    taken |= {z.m_Uuid.AsString() for z in board.Zones()}
    seen = {}
    for key, t in sorted(((_content_key(board, t), t) for t in items), key=lambda kt: kt[0]):
        n = seen.get(key, 0)
        while True:
            u = str(_uuid.uuid5(_uuid.NAMESPACE_URL, f"haslam-routing:{key}:{n}"))
            n += 1
            if u not in taken:
                break
        seen[key] = n
        taken.add(u)
        t.SetUuid(pcbnew.KIID(u))


def _routing(board):
    """Every track, arc and via: uuid, kind, net, layer(s), width or size, lock state."""
    out = []
    for t in board.GetTracks():
        cls = t.GetClass()
        rec = dict(uuid=t.m_Uuid.AsString(), net=t.GetNetname(), locked=bool(t.IsLocked()))
        if cls == "PCB_VIA":
            rec.update(kind="via", pos=_xy(t.GetPosition()), size=_mm(t.GetWidth(pcbnew.F_Cu)),
                       drill=_mm(t.GetDrillValue()))
        else:
            rec.update(kind="arc" if cls == "PCB_ARC" else "track", layer=board.GetStandardLayerName(t.GetLayer()),
                       width=_mm(t.GetWidth()), a=_xy(t.GetStart()), b=_xy(t.GetEnd()))
        out.append(rec)
    return out


def import_ses(path, ses, out, dest):
    board = _load_plain(path)
    before = {t.m_Uuid.AsString(): t.GetNetname() for t in board.GetTracks()}
    ok = pcbnew.ImportSpecctraSES(board, ses)
    if ok is not True:
        raise RuntimeError("ImportSpecctraSES failed")
    # ImportSpecctraSession ends with BOARD::BuildConnectivity, which moves copper that
    # overlaps a pad onto the pad's net; the items that were there before (the locked ones
    # the import keeps) get their own nets back
    renetted = []
    for t in board.GetTracks():
        u = t.m_Uuid.AsString()
        if u in before and t.GetNetname() != before[u]:
            renetted.append(dict(uuid=u, net=before[u], import_net=t.GetNetname()))
            if not before[u]:
                t.SetNetCode(0)
                continue
            net = board.FindNet(before[u])
            if net is None:
                raise RuntimeError(f"net {before[u]!r} of item {u} vanished in the import")
            t.SetNet(net)
    _content_uuids(board, [t for t in board.GetTracks() if t.m_Uuid.AsString() not in before])
    routing = _routing(board)
    kept = [r["uuid"] for r in routing if r["uuid"] in before]
    check = _save_checked(board, path, dest)
    _write(out, dict(ok=True, path=dest, routing=routing, kept=kept, renetted=renetted, write_check=check))
    _status(dict(ok=True, routing=len(routing), renetted=len(renetted)))


def edit_routing(path, edits_path, out, dest):
    with open(edits_path) as f:
        edits = json.load(f)
    board = _load_plain(path)
    delete = set(edits.get("delete") or [])
    widths = edits.get("width") or {}
    keep_locked = set(edits.get("keep_locked") or [])
    removed = widened = 0
    keep = []
    for t in list(board.GetTracks()):
        u = t.m_Uuid.AsString()
        if u in delete:
            keep.append(t)
            continue
        if u in widths and t.GetClass() != "PCB_VIA":
            t.SetWidth(int(round(float(widths[u]) * NM)))
            widened += 1
        if edits.get("lock_all"):
            t.SetLocked(True)
        elif edits.get("unlock_all") and u not in keep_locked:
            t.SetLocked(False)
    for t in keep:  # remove after iterating: Remove() untypes SWIG objects
        board.Remove(t)
        removed += 1
    adds = edits.get("add") or []
    unknown_nets = sorted({str(a.get("net")) for a in adds if not a.get("net") or board.FindNet(a["net"]) is None})
    unknown_layers = []
    for a in adds:
        lid = board.GetLayerID(str(a.get("layer") or ""))
        if lid < 0 or lid == pcbnew.UNDEFINED_LAYER or not pcbnew.IsCopperLayer(lid) or not board.IsLayerEnabled(lid):
            unknown_layers.append(str(a.get("layer")))
    if unknown_nets or unknown_layers:
        err = (f"{len(unknown_nets)} unknown nets, {len(sorted(set(unknown_layers)))} unknown or non-copper "
               f"layers in added tracks: nothing written")
        _write(out, dict(ok=False, error=err, unknown_nets=unknown_nets[:50],
                         unknown_layers=sorted(set(unknown_layers))[:50]))
        _status(dict(ok=False, error=err))
        return
    added = 0
    new_items = []
    for a in adds:
        t = pcbnew.PCB_TRACK(board)
        t.SetStart(pcbnew.VECTOR2I(int(round(a["a"][0] * NM)), int(round(a["a"][1] * NM))))
        t.SetEnd(pcbnew.VECTOR2I(int(round(a["b"][0] * NM)), int(round(a["b"][1] * NM))))
        t.SetWidth(int(round(float(a["width"]) * NM)))
        t.SetLayer(board.GetLayerID(a["layer"]))
        t.SetNet(board.FindNet(a["net"]))
        if edits.get("lock_all"):
            t.SetLocked(True)
        board.Add(t)
        new_items.append(t)
        added += 1
    _content_uuids(board, new_items)
    routing = _routing(board)
    check = _save_checked(board, path, dest)
    _write(out, dict(ok=True, path=dest, removed=removed, widened=widened, added=added, routing=routing,
                     write_check=check))
    _status(dict(ok=True, removed=removed, widened=widened, added=added))


def zone_fills(path, out):
    board = _load(path)
    zone_ties.fill(board, board.Zones())
    cu = list(board.GetEnabledLayers().CuStack())
    zones = []
    for z in board.Zones():
        if z.GetIsRuleArea():
            continue
        layers = {}
        for l in cu:
            if not z.IsOnLayer(l):
                continue
            ps = pcbnew.SHAPE_POLY_SET(z.GetFilledPolysList(l))  # a copy: unfracture it
            ps.Unfracture()
            layers[board.GetStandardLayerName(l)] = _polyset(ps)
        lc = z.GetLocalClearance()
        zones.append(dict(uuid=z.m_Uuid.AsString(), net=z.GetNetname(), name=z.GetZoneName(),
                          priority=z.GetAssignedPriority(), layers=layers,
                          clearance=None if lc is None else _mm(lc),
                          teardrop=bool(z.IsTeardropArea()) if hasattr(z, "IsTeardropArea") else False))
    _write(out, dict(ok=True, zones=zones))
    _status(dict(ok=True, zones=len(zones)))


def text_shapes(path, out):
    """Glyph outlines of the visible texts on silkscreen and copper layers (TransformTextToPolySet,
    KiCad's own shapes for DRC): footprint fields and texts with their footprint's uuid, and
    board texts (owner ''). Board frame, mm."""
    board = _load_plain(path)
    want = {pcbnew.F_SilkS, pcbnew.B_SilkS, *board.GetEnabledLayers().CuStack()}
    max_error = board.GetDesignSettings().m_MaxError

    def outlines(t):
        # a knockout text on copper is the copper round its glyphs
        if pcbnew.IsCopperLayer(t.GetLayer()) and t.IsKnockout():
            return _item_poly(t, t.GetLayer(), max_error, inside=True)
        ps = pcbnew.SHAPE_POLY_SET()
        t.TransformTextToPolySet(ps, 0, max_error, pcbnew.ERROR_INSIDE)
        ps.Simplify()
        return _polyset(ps)

    def rec(t, owner):
        if not t.IsVisible() or t.GetLayer() not in want:
            return None
        return dict(owner=owner, uuid=t.m_Uuid.AsString(), layer=board.GetStandardLayerName(t.GetLayer()),
                    text=t.GetShownText(True), polys=outlines(t))
    texts = []
    quarter = pcbnew.EDA_ANGLE(90.0, pcbnew.DEGREES_T)
    for fp in board.GetFootprints():
        u = fp.m_Uuid.AsString()
        items = [f for f in fp.GetFields()] + [g for g in fp.GraphicalItems() if isinstance(g, pcbnew.PCB_TEXT)]
        recs = [(t, rec(t, u)) for t in items]
        recs = [(t, r) for t, r in recs if r is not None]
        if recs:
            # the same texts with the footprint turned by 90, 180 and 270 degrees: KiCad keeps
            # texts readable, so a turned part's glyphs are not its unturned glyphs turned
            # (a field upside down is drawn the right way up, about its own anchor)
            for d in (90, 180, 270):
                fp.Rotate(fp.GetPosition(), quarter)
                for t, r in recs:
                    r.setdefault("turns", {})[str(d)] = outlines(t)
            fp.Rotate(fp.GetPosition(), quarter)
            texts += [r for _, r in recs]
    for d in board.GetDrawings():
        if isinstance(d, pcbnew.PCB_TEXT):
            r = rec(d, "")
            if r is not None:
                texts.append(r)
    _write(out, dict(ok=True, texts=texts))
    _status(dict(ok=True, texts=len(texts)))


ZONE_ANCHORS_MAX = 256    # an island's outline vertices kept as its anchors (evenly spaced), at most
PAD_REACH_NM = 500_000    # beyond a pad's half size, where its thermal relief's fill may begin (gap + spoke)


def _zone_islands(board, up, nm, objs, touches, find, parent):
    """The filled islands of BOARD's zones on a net (after the refill), one item each, as KiCad's DRC names a
    zone: uuid (the zone's: one for all its islands), key (zone uuid/layer/index: the island), kind "zone",
    net, description, pos (the outline's first vertex), anchors (up to ZONE_ANCHORS_MAX of its outline's
    vertices, evenly spaced) and ring (the outline, nm). Each item of `objs` KiCad's connectivity joins to a
    zone (`touches`: uuid -> zone uuids) is joined (`find`/`parent`, union by uuid or key) to each island of
    that zone, on a layer they share, that one of its anchors reaches (within half its width; a pad,
    which sits in its thermal relief's hole, within half its size plus PAD_REACH_NM; an island's outer
    outline holds its holes). Without them an island no pad or track touches was in no cluster, and
    canonical_unconnected left every pair of its net as KiCad named it."""
    out, isl = [], {}
    for i in range(board.GetAreaCount()):
        z = board.GetArea(i)
        if z.GetIsRuleArea() or z.GetNetCode() <= 0:
            continue
        zu = z.m_Uuid.AsString()
        desc = z.GetItemDescription(up, True)
        for layer in z.GetLayerSet().CuStack():
            polys = z.GetFilledPolysList(layer)
            if polys is None:
                continue
            for k in range(polys.OutlineCount()):
                ol = polys.COutline(k)
                ring = [nm(ol.CPoint(j)) for j in range(ol.PointCount())]
                if not ring:
                    continue
                step = max(1, -(-len(ring) // ZONE_ANCHORS_MAX))
                key = f"{zu}/{board.GetLayerName(layer)}/{k}"
                out.append(dict(uuid=zu, key=key, kind="zone", net=z.GetNetname(), description=desc, pos=ring[0],
                                anchors=ring[::step], ring=ring, layer=board.GetLayerName(layer)))
                parent.setdefault(key, key)
                isl.setdefault((zu, layer), []).append((k, key, ol, ring))
    for o in objs:
        zs = touches.get(o.m_Uuid.AsString())
        if not zs:
            continue
        cls = o.GetClass()
        if cls in ("PCB_TRACK", "PCB_ARC"):
            pts, reach = [o.GetStart(), o.GetEnd()], o.GetWidth() // 2
        elif cls == "PCB_VIA":
            pts, reach = [o.GetPosition()], o.GetWidth() // 2 if hasattr(o, "GetWidth") else 0
        elif cls == "PAD":
            bb = o.GetBoundingBox()
            # a pad sits in its thermal relief's hole: its fill is within its size and the relief gap
            pts, reach = [o.GetPosition()], max(bb.GetWidth(), bb.GetHeight()) // 2 + PAD_REACH_NM
        else:
            pts, reach = (list(o.GetConnectionPoints()) if hasattr(o, "GetConnectionPoints") else []), 0
        for (zu, layer), cands in sorted(isl.items(), key=lambda kv: (kv[0][0], int(kv[0][1]))):
            if zu not in zs or not o.IsOnLayer(layer):
                continue
            for k, key, ol, ring in cands:       # GetConnectedItems is the whole cluster: only an island it reaches
                if any(ol.PointInside(p, int(reach)) for p in pts):
                    a, b = find(key), find(o.m_Uuid.AsString())
                    if a != b:
                        parent[b] = a
    return out


def copper_items(path, out, clusters=False):
    """Every pad with copper, track, arc, via and copper graphic on a net of BOARD (loaded as kicad-cli's
    DRC loads it) as KiCad's DRC report names it: uuid, kind, net, description (GetItemDescription, the
    report's text), pos (GetPosition, the report's position) and its connectivity anchors (pad: the
    shape position on each of its copper layers; track and arc: both ends; via: its centre; graphic: its
    connection points), all in nm.
    With `clusters`, the zones are refilled (as the DRC's --refill-zones) and each item gets
    `cluster`, a number shared by the items KiCad's connectivity joins (through copper or one zone
    island; numbers mean nothing else), and the result `unconnected`, the board's unconnected count (as
    haslam.route.drc.UNCONNECTED_PY counts it)."""
    board = _load(path)
    up = pcbnew.UNITS_PROVIDER(pcbnew.pcbIUScale, pcbnew.EDA_UNITS_MM)
    if clusters:
        zs = pcbnew.ZONES()
        for i in range(board.GetAreaCount()):
            zs.append(pcbnew.Cast_to_ZONE(board.GetArea(i)))
        if len(zs):
            zone_ties.fill(board, zs)
        board.BuildConnectivity()

    def nm(p):
        return [int(p.x), int(p.y)]
    items = []
    for fp in board.GetFootprints():
        for pad in fp.Pads():
            cu = [l for l in pad.GetLayerSet().CuStack()]
            if not cu:
                continue
            anchors = []
            for l in cu:
                try:
                    a = nm(pad.ShapePos(l))
                except TypeError:            # a KiCad without padstacks: one shape position
                    a = nm(pad.ShapePos())
                if a not in anchors:
                    anchors.append(a)
            items.append(dict(uuid=pad.m_Uuid.AsString(), kind="pad", net=pad.GetNetname(),
                              description=pad.GetItemDescription(up, True), pos=nm(pad.GetPosition()),
                              anchors=anchors))
    for t in board.GetTracks():
        cls = t.GetClass()
        if cls == "PCB_VIA":
            kind, anchors = "via", [nm(t.GetPosition())]
        else:
            kind, anchors = ("arc" if cls == "PCB_ARC" else "track"), [nm(t.GetStart()), nm(t.GetEnd())]
        items.append(dict(uuid=t.m_Uuid.AsString(), kind=kind, net=t.GetNetname(),
                          description=t.GetItemDescription(up, True), pos=nm(t.GetPosition()), anchors=anchors))
    shapes = [d for d in board.GetDrawings()] + [g for fp in board.GetFootprints() for g in fp.GraphicalItems()]
    shapes = [d for d in shapes if isinstance(d, pcbnew.PCB_SHAPE) and pcbnew.IsCopperLayer(d.GetLayer())
              and d.GetNetCode() > 0 and hasattr(d, "GetConnectionPoints")]
    for d in shapes:                 # copper graphics on a net are connectivity items too (their anchors as KiCad's)
        items.append(dict(uuid=d.m_Uuid.AsString(), kind="shape", net=d.GetNetname(),
                          description=d.GetItemDescription(up, True), pos=nm(d.GetPosition()),
                          anchors=[nm(p) for p in d.GetConnectionPoints()]))
    if clusters:
        conn = board.GetConnectivity()
        objs = [p for fp in board.GetFootprints() for p in fp.Pads() if p.GetLayerSet().CuStack()]
        objs += list(board.GetTracks()) + shapes
        parent = {}

        def find(u):
            while parent.setdefault(u, u) != u:
                parent[u] = parent[parent[u]]
                u = parent[u]
            return u
        seen, touches = set(), {}
        for o in objs:
            u = o.m_Uuid.AsString()
            for x in conn.GetConnectedItems(o):
                if x.GetClass() == "ZONE":           # a zone's islands are clusters of their own: never a link
                    touches.setdefault(u, set()).add(x.m_Uuid.AsString())
            if u in seen:
                continue
            seen.add(u)
            for x in conn.GetConnectedItems(o):
                if x.GetClass() == "ZONE":
                    continue
                v = x.m_Uuid.AsString()
                seen.add(v)
                a, b = find(u), find(v)
                if a != b:
                    parent[b] = a
        items += _zone_islands(board, up, nm, objs, touches, find, parent)
        roots = {}
        for it in items:
            it["cluster"] = roots.setdefault(find(it.get("key", it["uuid"])), len(roots))
        _write(out, dict(ok=True, items=items, unconnected=conn.GetUnconnectedCount(False)))
        _status(dict(ok=True, items=len(items)))
        return
    _write(out, dict(ok=True, items=items))
    _status(dict(ok=True, items=len(items)))


def _serve_one(req):
    """Run one request in a forked child; returns its exit status (negative: signal)."""
    parent = os.getpid()
    sys.stdout.flush()
    sys.stderr.flush()
    pid = os.fork()
    if pid == 0:
        rc = 1
        try:
            try:  # die with the worker (it is killed on a timeout)
                ctypes.CDLL(None, use_errno=True).prctl(1, 9)  # PR_SET_PDEATHSIG, SIGKILL
            except (OSError, AttributeError):
                pass
            if os.getppid() != parent:
                os._exit(1)
            fd = os.open(req["stderr"], os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o644)
            os.dup2(fd, 1)
            os.dup2(fd, 2)
            os.close(fd)
            nul = os.open(os.devnull, os.O_RDONLY)
            os.dup2(nul, 0)
            os.close(nul)
            rc = main(["pcbnew_bridge.py", *req["argv"]])
        except BaseException as e:  # noqa: BLE001 - reported like main's failures
            _status(dict(ok=False, op=(req.get("argv") or ["?"])[0], error=f"{type(e).__name__}: {e}"))
        finally:
            for f in (sys.stdout, sys.stderr, _STATUS):
                try:
                    f.flush()
                except Exception:  # noqa: BLE001
                    pass
            os._exit(rc if isinstance(rc, int) else 1)
    _, st = os.waitpid(pid, 0)
    return -os.WTERMSIG(st) if os.WIFSIGNALED(st) else os.WEXITSTATUS(st)


def worker():
    _status(dict(haslam_worker="ready"))
    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            rc = _serve_one(json.loads(line))
        except Exception as e:  # noqa: BLE001 - a bad request; the worker goes on
            _status(dict(ok=False, error=f"worker: {type(e).__name__}: {e}"))
            rc = 1
        _status(dict(haslam_worker="done", rc=rc))
    return 0


def main(argv):
    if len(argv) < 2:
        raise SystemExit(__doc__)
    op, args = argv[1], [a for a in argv[2:] if not a.startswith("--")]
    flags = {a for a in argv[2:] if a.startswith("--")}
    try:
        if op == "extract":
            extract(args[0], args[1], courtyards="--no-courtyards" not in flags,
                    outline="--no-outline" not in flags)
        elif op == "write-poses":
            write_poses(args[0], args[1], args[2], args[3], allow_locked="--allow-locked" in flags,
                        keep_upright="--keep-upright" in flags)
        elif op == "resave":
            resave(args[0], args[1], args[2])
        elif op == "export-dsn":
            export_dsn(args[0], args[1], args[2], probes="--no-probes" not in flags)
        elif op == "import-ses":
            import_ses(args[0], args[1], args[2], args[3])
        elif op == "edit-routing":
            edit_routing(args[0], args[1], args[2], args[3])
        elif op == "zone-fills":
            zone_fills(args[0], args[1])
        elif op == "text-shapes":
            text_shapes(args[0], args[1])
        elif op == "copper-items":
            copper_items(args[0], args[1], clusters="--clusters" in flags)
        else:
            raise SystemExit(f"unknown op {op}")
    except Exception as e:  # report failures as JSON
        _status(dict(ok=False, op=op, error=f"{type(e).__name__}: {e}"))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(worker() if sys.argv[1:] == ["worker"] else main(sys.argv))
