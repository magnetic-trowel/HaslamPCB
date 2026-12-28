# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Render an index of saved boards at a common scale per comparison.

Run with the full Haslam environment and Pillow. Paths in the JSON are
relative to the working directory unless absolute. No native editor required.
"""
import argparse
from functools import lru_cache
import json
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
import shapely as sh

from haslam.board.transform import flip_layer, place_geom
from haslam.place.legalize import hole_shape, pad_shape
from haslam.review.fills import read_saved_copper
from haslam.route.arcs import track_coords

BG, INK = "#f4f5f1", "#122434"
FRONT, BACK, INNER, GOLD = "#ff7948", "#40bbfc", "#bd9cf9", "#ffe39a"
WIDTH = 1440


@lru_cache(None)
def font(size, bold=True):
    return ImageFont.truetype("DejaVuSans" + ("-Bold" if bold else "") + ".ttf", size)


def text(draw, pos, line, size, bold=True, color=INK):
    line = " ".join(line.split())
    while size > 12 and font(size, bold).getlength(line) > WIDTH-80:
        size -= 1
    draw.text(pos, line, font=font(size, bold), fill=color, anchor="lm")


def geometry(path):
    saved, b = read_saved_copper(path, with_board=True)
    layers = b.stackup.copper
    pours = {layer: [] for layer in layers}
    tracks = {layer: [] for layer in layers}
    for row in saved.layers:
        pours[row.layer].extend(row.polygons)
    for by_layer in [saved.artwork, *b.copper.values()]:
        for layer, shapes in by_layer.items():
            if layer in pours:
                pours[layer].extend(shapes)
    for t in b.tracks:
        tracks[t.layer].append(sh.LineString(track_coords(t)).buffer(t.width/2))
    lands, holes, labels = [], [], []
    for f in b.footprints:
        def place(g):
            return place_geom(g, f.x, f.y, f.rot, f.side)
        for name, shapes in f.graphics.items():
            layer = flip_layer(name, len(layers)) if f.side == "B" else name
            if layer in pours:
                pours[layer].extend(place(shape) for shape in shapes)
        centers = []
        for pad in f.pads:
            hole = hole_shape(pad)
            if hole is not None:
                holes.append(place(hole))
            if pad.kind != "np_thru_hole":
                for layer in pad.layers:
                    if layer in pours:
                        lands.append(place(pad_shape(pad, layer)))
                        if not pad.layer_shapes:
                            break
            centers.append((pad.x, pad.y))
        if centers and f.ref:
            center = sh.MultiPoint(centers).centroid
            labels.append((f.ref, (center.x, center.y)))
    for v in b.vias:
        p = sh.Point(v.x, v.y)
        lands.append(p.buffer(v.size/2))
        holes.append(p.buffer(v.drill/2))
    groups = [(INK, b.outline)]
    for items, colors in [(pours, ("#633e36", "#1a4766", "#403759")),
                          (tracks, (FRONT, BACK, INNER))]:
        for layer in reversed(layers):
            color = colors[0 if layer == "F.Cu" else 1 if layer == "B.Cu" else 2]
            groups.append((color, items[layer]))
    groups.extend([(GOLD, lands), (BG, holes)])
    bounds = sh.total_bounds([g for _, shapes in groups for g in shapes])
    if not all(map(math.isfinite, bounds)):
        raise ValueError(f"No renderable geometry in {path}")
    return groups, labels, bounds, len(layers)


def drawboard(scene, height, scale):
    groups, labels, (x,y,X,Y), _ = scene
    image = Image.new("RGB", (WIDTH, height), BG)
    draw = ImageDraw.Draw(image)

    def pixel(p):
        return round((p[0]-(x+X)/2)*scale+WIDTH/2), round((p[1]-(y+Y)/2)*scale+height/2)

    def polygon(g, color):
        if g.is_empty:
            return
        if g.geom_type == "Polygon":
            points = list(map(pixel, g.exterior.coords))
            if not g.interiors:
                draw.polygon(points, fill=color)
                return
            # A void reveals whichever copper or substrate was already drawn.
            mask = Image.new("1", image.size)
            pen = ImageDraw.Draw(mask)
            pen.polygon(points, fill=1)
            for ring in g.interiors:
                pen.polygon(list(map(pixel, ring.coords)), fill=0)
            image.paste(color, (0,0,*image.size), mask)
        elif hasattr(g, "geoms"):
            for part in g.geoms:
                polygon(part, color)

    for color, shapes in groups:
        for g in shapes:
            polygon(g, color)
    taken, placed = [], []
    for ref, pos in sorted(labels, key=lambda p: (p[0].startswith("TP"), p[0])):
        x0, y0 = pixel(pos)
        ff = font(33 if len(labels) < 35 else 26)
        half = ff.getlength(ref)/2+6
        if half > WIDTH/2:
            continue
        candidates = [(x0+dx*(2*half+2), y0+dy*42) for dx in range(-3,4) for dy in range(-6,7)]
        for cx, cy in sorted(candidates, key=lambda p: math.dist((x0,y0),p)):
            if cx < half or cx > WIDTH-half or cy < 22 or cy > height-22:
                continue
            if any(abs(cx-a) < half+hw and abs(cy-b) < 42 for a,b,hw in taken):
                continue
            taken.append((cx,cy,half))
            placed.append((cx,cy,ref,ff))
            if math.dist((cx,cy),(x0,y0)) > 12:
                draw.line([(x0,y0),(cx,cy)], fill="white", width=2)
            break
    for cx, cy, ref, ff in placed:
        draw.text((cx,cy), ref, font=ff, fill="white", stroke_width=4, stroke_fill=INK, anchor="mm")
    return image


def render(entry, dest):
    name = entry["board"]
    if not name or Path(name).name != name or name in (".", ".."):
        raise ValueError("expected a board filename stem")
    items = entry["items"]
    scenes = [geometry(item["path"]) if item["path"] is not None else None for item in items]
    valid = [s for s in scenes if s]
    width = max((s[2][2]-s[2][0] for s in valid), default=2)
    height = max((s[2][3]-s[2][1] for s in valid), default=1)
    columns = 2 if width > 1.55*height else 3
    rows = math.ceil((len(items)+1)/columns)
    scale = min((WIDTH-72)/width, 1450/height)
    panel = max(480, math.ceil(height*scale)+72)
    stride = panel+170
    image = Image.new("RGB", (columns*WIDTH, rows*stride), BG)
    draw = ImageDraw.Draw(image)
    text(draw, (48,88), entry["title"], 74)
    text(draw, (48,184), "Saved copper   /   top view   /   common scale", 42, False)
    legend = [(FRONT, "Front copper"), (BACK, "Back copper"), (GOLD, "Pads and vias")]
    if any(s[3] > 2 for s in valid):
        legend.append((INNER, "Inner layers"))
    for i, (color, label) in enumerate(legend):
        y = 282 + 68*i
        draw.rounded_rectangle((48,y-19,110,y+19), radius=7, fill=color, outline=INK, width=2)
        text(draw, (136,y), label, 40)
    if valid:
        unit = 10**math.floor(math.log10(600/scale))
        bar = max(m*unit for m in (1,2,5) if m*unit*scale <= 600.001)
        y = stride-86
        draw.line((48,y,48+bar*scale,y), fill=INK, width=8)
        text(draw, (86+bar*scale,y), f"{bar:g} mm", 40)
    for i, (item, scene) in enumerate(zip(items, scenes), 1):
        x, y = WIDTH*(i%columns), stride*(i//columns)
        text(draw, (x+36,y+53), item["label"], 52)
        if scene:
            image.paste(drawboard(scene, panel, scale), (x,y+91))
        else:
            draw.rectangle((x+36,y+118,x+WIDTH-36,y+panel+64), fill="#e5e9e7")
            text(draw, (x+72,y+panel/2+91), "No saved layout", 47, False, "#516372")
        text(draw, (x+36,y+panel+124), item["caption"], 42, False)
    for target, suffix in [(columns*1200,""), (columns*520,"-small")]:
        size = target, round(image.height*target/image.width)
        image.resize(size, Image.Resampling.LANCZOS).save(dest/(name+suffix+".png"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("index", type=Path)
    parser.add_argument("outputdir", type=Path)
    args = parser.parse_args()
    args.outputdir.mkdir(parents=True, exist_ok=True)
    for entry in json.loads(args.index.read_text(encoding="utf-8-sig")):
        render(entry, args.outputdir)


if __name__ == "__main__":
    main()
