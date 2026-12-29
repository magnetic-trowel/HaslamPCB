# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Runs under KiCad's Python, on its own:

    kicad_side.py export BOARD OUT.json        geometry of the parts, nets, rules and keepouts, in mm
    kicad_side.py finished BOARD OUT.json      the same with tracks, vias, fills and print (for `lint`)
    kicad_side.py write BOARD PLAN.json OUT    the board with the plan's placement and copper, zones filled
"""
import json
import os
import sys

import pcbnew

mm, iu = pcbnew.ToMM, pcbnew.FromMM
LAYERS = {"F": pcbnew.F_Cu, "B": pcbnew.B_Cu}
ARC_ERROR = 0.005
MIRROR = pcbnew.FLIP_DIRECTION_LEFT_RIGHT


def vec(x, y):
    return pcbnew.VECTOR2I(iu(float(x)), iu(float(y)))


def rings(polygons):
    def points(chain):
        return [[mm(chain.CPoint(k).x), mm(chain.CPoint(k).y)] for k in range(chain.PointCount())]
    return [[points(polygons.Outline(i)), *(points(polygons.Hole(i, j)) for j in range(polygons.HoleCount(i)))]
            for i in range(polygons.OutlineCount())]


def _pad(p):
    shape = {}
    for name, layer in LAYERS.items():
        if p.IsOnLayer(layer):
            polygons = pcbnew.SHAPE_POLY_SET()
            p.TransformShapeToPolygon(polygons, layer, 0, iu(ARC_ERROR), pcbnew.ERROR_OUTSIDE)
            shape[name] = rings(polygons)
    at, drill = p.GetPosition(), p.GetDrillSize()
    return dict(num=p.GetNumber(), net=p.GetNetname(), fn=p.GetPinFunction(), x=mm(at.x), y=mm(at.y), shape=shape,
                drill=max(mm(drill.x), mm(drill.y)) if p.HasHole() else 0, np=p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH,
                clr=mm(p.GetLocalClearance() or 0))


def named(board):
    """[(name, footprint)]: its reference, numbered from the second footprint that shares it (REF**, REF**#2, ..)."""
    out, seen = [], {}
    for f in board.GetFootprints():
        ref = f.GetReference()
        seen[ref] = seen.get(ref, 0) + 1
        out.append((ref if seen[ref] == 1 else f"{ref}#{seen[ref]}", f))
    return out


def _part(name, f):
    """In the part's own frame: moved to the origin, unrotated, on the front. The loaded board is only a copy in memory."""
    at, rot, back = f.GetPosition(), f.GetOrientationDegrees(), f.IsFlipped()
    pose = dict(x=mm(at.x), y=mm(at.y), rot=rot, side="B" if back else "F")
    f.SetOrientationDegrees(0)
    f.SetPosition(pcbnew.VECTOR2I(0, 0))
    if back:
        f.Flip(pcbnew.VECTOR2I(0, 0), MIRROR)
        f.SetOrientationDegrees(0)
    court = rings(f.GetCourtyard(pcbnew.F_CrtYd)) or rings(f.GetCourtyard(pcbnew.B_CrtYd))
    if not court:
        b = f.GetBoundingBox(False)
        x0, y0, x1, y1 = (mm(v) for v in (b.GetLeft(), b.GetTop(), b.GetRight(), b.GetBottom()))
        court = [[[[x0, y0], [x1, y0], [x1, y1], [x0, y1]]]]
    return dict(ref=name, value=f.GetValue(), lib=str(f.GetFPID().GetLibItemName()), locked=f.IsLocked(), **pose,
                pads=[_pad(p) for p in f.Pads()], court=court)


def _keepouts(zones, ref=""):
    return [dict(ref=ref, poly=rings(z.Outline()), layers=[k for k, layer in LAYERS.items() if z.IsOnLayer(layer)],
                 tracks=z.GetDoNotAllowTracks(), vias=z.GetDoNotAllowVias(),
                 pour=z.GetDoNotAllowZoneFills() if hasattr(z, "GetDoNotAllowZoneFills") else z.GetDoNotAllowCopperPour())
            for z in zones if z.GetIsRuleArea()]


def _text(t, ref, own):
    strokes = pcbnew.SHAPE_POLY_SET()
    t.TransformTextToPolySet(strokes, 0, iu(0.02), pcbnew.ERROR_INSIDE)
    at = t.GetPosition()
    return dict(text=t.GetShownText(True), ref=ref, own=own, side="B" if t.GetLayer() == pcbnew.B_SilkS else "F", x=mm(at.x), y=mm(at.y),
                height=mm(t.GetTextHeight()), angle=t.GetTextAngleDegrees() % 360, shape=rings(strokes))


def _body(f):
    """The outline drawn on the fabrication layer: where the fitted part hides the print."""
    out = pcbnew.SHAPE_POLY_SET()
    for d in f.GraphicalItems():
        if d.GetClass() == "PCB_SHAPE" and d.GetLayer() in (pcbnew.F_Fab, pcbnew.B_Fab):
            d.TransformShapeToPolygon(out, d.GetLayer(), 0, iu(0.05), pcbnew.ERROR_INSIDE)
    return rings(out)


def finished(board, path):
    """What `export` tells, and under "copper_" and "print" what has been drawn on the board."""
    zones = [z for z in board.Zones() if not z.GetIsRuleArea()]
    if zones and not any(z.IsFilled() for z in zones):
        pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    tracks, vias, fills = [], [], []
    for t in board.GetTracks():
        if t.GetClass() == "PCB_VIA":
            vias.append([t.GetNetname(), mm(t.GetPosition().x), mm(t.GetPosition().y), mm(t.GetWidth(pcbnew.F_Cu)), mm(t.GetDrillValue())])
            continue
        layer = next((k for k, v in LAYERS.items() if v == t.GetLayer()), None)
        mid = [t.GetMid()] if t.GetClass() == "PCB_ARC" else []
        if layer:
            tracks.append([t.GetNetname(), layer, mm(t.GetWidth()), [[mm(p.x), mm(p.y)] for p in (t.GetStart(), *mid, t.GetEnd())]])
    for z in zones:
        fills += [[z.GetNetname(), k, rings(z.GetFilledPolysList(v))] for k, v in LAYERS.items() if z.IsOnLayer(v)]
    silk = (pcbnew.F_SilkS, pcbnew.B_SilkS)
    texts, bodies, hidden = [_text(d, "", False) for d in board.GetDrawings() if d.GetClass() == "PCB_TEXT" and d.GetLayer() in silk], {}, []
    for name, f in named(board):
        bodies[name] = _body(f)
        r = f.Reference()
        if r.IsVisible() and r.GetLayer() in silk:
            texts.append(_text(r, name, True))
        else:
            hidden.append(name)
        texts += [_text(d, name, d.GetShownText(True) == f.GetReference()) for d in (f.Value(), *f.GraphicalItems())
                  if d.GetClass() in ("PCB_TEXT", "PCB_FIELD") and d.IsVisible() and d.GetLayer() in silk]
    export(board, path, dict(copper_=dict(tracks=tracks, vias=vias, fills=fills), print=dict(texts=texts, bodies=bodies, hidden=hidden)))


def export(board, path, more=None):
    outline = pcbnew.SHAPE_POLY_SET()
    board.GetBoardPolygonOutlines(outline, False)       # before _part moves the footprints: one may carry the outline
    outline = rings(outline)
    parts = [_part(name, f) for name, f in named(board)]
    keep = _keepouts(board.Zones())
    for name, f in named(board):                        # after _part: in the part's own frame too
        keep += _keepouts(f.Zones(), name)
    nets = {}
    for name, net in board.GetNetsByName().items():
        c = net.GetNetClassSlow() if hasattr(net, "GetNetClassSlow") else net.GetNetClass()
        nets[str(name)] = dict(width=mm(c.GetTrackWidth()), clr=mm(c.GetClearance()), via=mm(c.GetViaDiameter()), drill=mm(c.GetViaDrill()))
    s = board.GetDesignSettings()
    rules = dict(clr=s.m_MinClearance, width=s.m_TrackMinWidth, via=s.m_ViasMinSize, drill=s.m_MinThroughDrill, ring=s.m_ViasMinAnnularWidth,
                 edge=s.m_CopperEdgeClearance, hole=s.m_HoleClearance, h2h=s.m_HoleToHoleMin)
    texts = [dict(text=d.GetShownText(True), layer=board.GetLayerName(d.GetLayer()), x=mm(d.GetPosition().x), y=mm(d.GetPosition().y))
             for d in board.GetDrawings() if isinstance(d, pcbnew.PCB_TEXT)]
    part = f"{path}.{os.getpid()}"                         # two commands may read the same board at once
    with open(part, "w", encoding="utf-8") as f:
        json.dump(dict(parts=parts, texts=texts, outline=outline, nets=nets, keep=keep, copper=board.GetCopperLayerCount(),
                       rules={k: mm(v) for k, v in rules.items()}, **(more or {})), f)
    os.replace(part, path)


def _move(ref, f, plan):
    if ref in plan["place"] and not f.IsLocked():
        x, y, rot, side = plan["place"][ref]
        if (side == "B") != f.IsFlipped():
            f.Flip(f.GetPosition(), MIRROR)
        f.SetOrientationDegrees(rot)
        f.SetPosition(vec(x, y))
    if ref in plan["labels"]:
        x, y, angle, height = plan["labels"][ref]
        text = f.Reference()
        text.SetTextSize(vec(height, height))
        text.SetTextThickness(iu(max(0.1, height * 0.15)))
        text.SetPosition(vec(x, y))
        text.SetTextAngleDegrees(angle)
        text.SetKeepUpright(True)


def _zone(board, z, net):
    out = pcbnew.ZONE(board)
    out.SetLayer(LAYERS[z["layer"]])
    out.SetNet(net)
    outline = out.Outline()
    outline.NewOutline()
    for x, y in z["poly"]:
        outline.Append(vec(x, y))
    out.SetAssignedPriority(z["prio"])
    out.SetLocalClearance(iu(z["clr"]))
    out.SetMinThickness(iu(z["minw"]))
    out.SetPadConnection({"solid": pcbnew.ZONE_CONNECTION_FULL, "thermal": pcbnew.ZONE_CONNECTION_THERMAL, "mixed": pcbnew.ZONE_CONNECTION_THT_THERMAL}[z["pads"]])
    out.SetThermalReliefGap(iu(0.25))
    out.SetThermalReliefSpokeWidth(iu(max(0.4, z["minw"])))
    out.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
    board.Add(out)


def write(board, plan, path):
    with open(plan, encoding="utf-8") as f:
        plan = json.load(f)
    nets = board.GetNetsByName()
    for name, f in named(board):
        _move(name, f, plan)
    for net, layer, width, points in plan["tracks"]:
        for a, b in zip(points, points[1:]):
            t = pcbnew.PCB_TRACK(board)
            t.SetStart(vec(*a))
            t.SetEnd(vec(*b))
            t.SetWidth(iu(width))
            t.SetLayer(LAYERS[layer])
            t.SetNet(nets[net])
            board.Add(t)
    for net, x, y, size, drill in plan["vias"]:
        v = pcbnew.PCB_VIA(board)
        v.SetPosition(vec(x, y))
        v.SetWidth(iu(size))
        v.SetDrill(iu(drill))
        v.SetNet(nets[net])
        board.Add(v)
    for z in plan["pours"]:
        _zone(board, z, nets[z["net"]])
    for text, x, y, height, *angle in plan["texts"]:
        t = pcbnew.PCB_TEXT(board)
        t.SetText(text)
        t.SetPosition(vec(x, y))
        t.SetTextSize(vec(height, height))
        t.SetTextThickness(iu(height * 0.15))
        t.SetTextAngleDegrees(angle[0] if angle else 0)
        t.SetLayer(pcbnew.F_SilkS)
        board.Add(t)
    for ring in plan.get("moats", ()):                          # the pours end here: the copper inside meets the ground at one end only
        cut = pcbnew.SHAPE_POLY_SET()
        cut.NewOutline()
        for x, y in ring["poly"]:
            cut.Append(vec(x, y))
        for z in board.Zones():
            if not z.GetIsRuleArea() and z.IsOnLayer(LAYERS[ring["layer"]]):
                z.Outline().BooleanSubtract(cut)
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    pcbnew.SaveBoard(path, board)


def labels(board, spec, path):
    """Labels without a free place: set at a height where one is given, else hidden."""
    with open(spec, encoding="utf-8") as f:
        spec = json.load(f)
    for f in board.GetFootprints():
        for text, name in ((f.Reference(), "Reference"), (f.Value(), "Value")):
            if f"{f.GetReference()} {name}" not in spec["stuck"]:
                continue
            if spec["height"]:
                height = min(mm(text.GetTextHeight()), spec["height"])
                text.SetTextSize(vec(height, height))
                text.SetTextThickness(iu(max(spec["thickness"], height * 0.15)))
            else:
                text.SetVisible(False)
    pcbnew.SaveBoard(path, board)


if __name__ == "__main__":
    mode, source, *rest = sys.argv[1:]
    dict(export=export, finished=finished, write=write, labels=labels)[mode](pcbnew.LoadBoard(source), *rest)
