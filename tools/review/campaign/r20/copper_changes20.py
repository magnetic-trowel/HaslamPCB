# SPDX-License-Identifier: GPL-3.0-or-later
"""Show saved metal changes on every layer for every qualified combined/guarded pair."""

from argparse import ArgumentParser
from collections import defaultdict
from math import isclose
from pathlib import Path

import shapely as sh

from copper_results20 import (BOARDS, HERE, PARENTS, SEEDS, bundle, check, digest, ledger,
                              read, stamp, verify_plan, write)
from copper_visual20 import (AXES, BRIGHT, COLORS, DEEP, GREEN, INK, MUTED, TITLE, canvas, csv_rows,
                             display_name, edit_counts, interval_text, label, paint, quantity,
                             range_of, range_precision, rect, subset)


FOIL = "#79899a"
SOURCE = "#ffba41"
RECEIVER = "#f59ecb"
ADD = "#31efbe"
ADD_SOURCE = "#fff36a"
REMOVE = "#ff6059"
SUBSTRATE = "#0e2235"


def surface(snapshot):
    """Count overlapping same-net pads, tracks and zone fill only once on each layer."""
    shapes = defaultdict(list)
    for layer, parts in snapshot._shapes.items():
        for net, geometry, _ in parts:
            shapes[net, layer].append(geometry)
    return {k: sh.union_all(v) for k, v in shapes.items()}


def changes(old, new, layers, source, receiver, references):
    """Keep source and receiver zero-change rows as controls, even on unoccupied layers."""
    keys = {*old, *new, *((n, layer) for layer in layers for n in (source, receiver))}
    check(all(layer in layers for _, layer in keys), "layer mismatch")
    for key in sorted(keys, key=lambda x: (layers.index(x[1]), x[0])):
        net, layer = key
        original = old.get(key, sh.Polygon())
        edited = new.get(key, sh.Polygon())
        added, removed = edited.difference(original), original.difference(edited)
        check(isclose(original.area + added.area, edited.area + removed.area,
                      rel_tol=1e-10, abs_tol=1e-10), "invalid area balance")
        kind = ("source" if net == source else "receiver" if net == receiver
                else "reference" if net in references else "other")
        item = dict(layer=layer, net=net, function=kind, before_mm2=original.area,
                    after_mm2=edited.area, added_mm2=added.area, removed_mm2=removed.area)
        yield item, added, removed


def path(geometry, color, left, top, scale):
    """Use physical coordinates with one isotropic scale for every view. Keep holes open."""
    if geometry.is_empty or geometry.area == 0:
        return ""
    if geometry.geom_type != "Polygon":
        return "".join(path(g, color, left, top, scale) for g in geometry.geoms)
    rings = []
    for ring in (geometry.exterior, *geometry.interiors):
        points = (f"{left + x*scale:.3f},{top + y*scale:.3f}" for x, y in ring.coords)
        rings.append("M" + " ".join(points) + "Z")
    return f'<path fill="{color}" fill-rule="evenodd" d="{"".join(rings)}"/>'


def maps(x, y, width, outline, layers, shapes, details, source, victim):
    x0, y0, x1, y1 = outline.bounds
    across = 2 if x1 - x0 < y1 - y0 else 1
    col = width // across
    scale = (col - 30) / (x1 - x0)
    height = round((y1 - y0) * scale) + 51
    body = []
    for i, layer in enumerate(layers):
        a, b = x + (i % across) * col, y + (i // across) * height
        coords = a + 15 - x0 * scale, b + 36 - y0 * scale, scale
        body += [label(a + 15, b + 26, layer, 20, INK, True), path(outline, SUBSTRATE, *coords)]
        for (net, face), shape in shapes.items():
            if face != layer:
                continue
            color = SOURCE if net == source else RECEIVER if net == victim else FOIL
            body.append(path(shape, color, *coords))
        added = 0.
        for item, gain, loss in details:
            if item["layer"] == layer:
                added += item["added_mm2"]
                body.append(path(gain, ADD_SOURCE if item["net"] == source else ADD, *coords))
                body.append(path(loss, REMOVE, *coords))
        if details:
            body.append(label(a + col - 15, b + 26, f"{added:.3f} mm² added", 18, MUTED, False, True))
    return body, y + ((len(layers) + across - 1) // across) * height


def metrics(body, y, pairs):
    body.append(label(34, y, "Independent field results", 31, INK, True))
    y += 20
    edges = [32, 448, 864, 1280, 1696, 2030, 2368]
    columns = ("Measurement", "Original route", "Combined", "Guarded", "Guarded vs route", "Guarded vs combined")
    for i, col in enumerate(columns):
        body += [rect(edges[i], y, edges[i+1] - edges[i] - 4, 46, DEEP),
                 label(edges[i] + 12 if not i else edges[i+1] - 20, y + 31, col, 21, "white", True, bool(i))]
    y += 50
    axes = [*AXES[:7], ("source_F", "Source C"), *AXES[7:]]
    palette = {"lower": (BRIGHT, GREEN), "higher": ("#ffe8d9", "#893904"),
               "mixed": ("#fbf0c8", "#70470c"), "missing": ("#e8edf3", "#496178")}
    for axis, desc in axes:
        c, g, cg = [p[axis] for p in pairs]
        bounds = (range_of(c, "shown_before"), range_of(c, "shown_after"), range_of(g, "shown_after"))
        check(bounds == (range_of(g, "shown_before"), range_of(cg, "shown_before"),
                         range_of(cg, "shown_after")), "unequal ranges for one design")
        factor, units = (1., "pF") if axis == "source_F" else quantity(axis, bounds)
        digits = min(6, range_precision(bounds, factor))
        body += [rect(32, y, 412, 43, "white"), label(44, y + 29, desc, 21, INK, True)]
        for i, span in enumerate(bounds, 1):
            shown = interval_text(span, factor, units, digits)
            body += [rect(edges[i], y, edges[i+1] - edges[i] - 4, 43, "white"),
                     label(edges[i+1] - 20, y + 29, shown, 22, INK, False, True)]
        for i, study in enumerate((g, cg), 4):
            sign = study["independent"]
            bg, fg = palette.get(sign, ("white", MUTED))
            text = "Held" if sign == "missing" else sign.capitalize()
            body += [rect(edges[i], y, edges[i+1] - edges[i] - 4, 43, bg),
                     label(edges[i+1] - 20, y + 29, text, 21, fg, sign in ("lower", "higher"), True)]
        y += 47
    return y

def plate(board, seed, family, trials, fields, archive, inputs):
    from haslam_review.review.dc import Snapshot

    names = (family, family + "combined", family + "guarded")
    roster = {row["arm"]: row for row in trials
              if row["board"] == board and int(row["seed"]) == seed and row["arm"] in names}
    snapshots = []
    for arm in names:
        row = roster[arm]
        item = archive[seed, arm]
        pcb = Path(item["file"])
        check(row["strict"] == row["usable"] == "True" and row["saved"] == stamp(pcb) == item["sha256"]
              and row["artifact"] == digest(bundle(pcb)) and inputs[seed, arm]["job"] == row["job"],
              "changed route or checks")
        snapshots.append(Snapshot(pcb))
    pairs = []
    for old, new in ((names[0], names[1]), (names[0], names[2]), (names[1], names[2])):
        group = subset(fields, board, seed, old, new)
        pairs.append(group)
        for side, arm in (("before", old), ("after", new)):
            check(all(r[side + "_artifact"] == roster[arm]["artifact"] and
                      r[side + "_file"] == roster[arm]["saved"] and r[side + "_job"] == roster[arm]["job"]
                      for r in group.values()), "different board in field file")
    probe, = read(HERE / "sources20.json")[board]["sources"]
    source = probe["net"]
    victim, = probe["victims"]
    original, combined, guarded = map(surface, snapshots)
    outline = sh.union_all(snapshots[0].board.outline)
    layers = tuple(snapshots[0].z)
    check(all(sh.equals(outline, sh.union_all(s.board.outline)) and tuple(s.z) == layers
              for s in snapshots[1:]), "board outline or layers changed")
    title = f"{TITLE[board]}   /   {seed}   ·   Where did the copper change?"
    body = [label(32, 60, title, 43, INK, True),
            label(33, 103, "Both edits use the same routed file. Each layer is viewed from above at the same scale.", 24, MUTED),
            label(2364, 60, f"Charge probe    {source} → {victim}", 24, INK, True, True),
            label(2364, 102, f"{len(layers)} layers    ·    Saved fill", 21, MUTED, False, True),
            rect(30, 135, 2336, 60, SUBSTRATE)]
    for x, color, name in ((54, FOIL, "Other copper"), (383, SOURCE, "Source"),
                           (661, RECEIVER, "Receiver"), (992, ADD_SOURCE, "Added on source"),
                           (1492, ADD, "Added elsewhere"), (2010, REMOVE, "Removed")):
        body += [rect(x, 154, 25, 22, color), label(x + 41, 174, name, 23, "white", True)]
    areas = []
    for i, (arm, shapes) in enumerate(zip(names, (original, combined, guarded))):
        x = 30 + 783 * i
        details = [] if not i else list(changes(original, shapes, layers, source, victim, probe["reference"]))
        kind = display_name(family) if not i else ("Combined" if i == 1 else "Guarded")
        caption = edit_counts(roster[arm]) if i else "Before either edit"
        color = (COLORS[family], "#30576f", DEEP)[i]
        views, bottom = maps(x, 322, 770, outline, layers, shapes, details, source, victim)
        body += [rect(x, 212, 770, 59, color), label(x + 16, 252, kind, 30, "white", True),
                 rect(x, 274, 770, bottom - 274 + 85, "white"),
                 label(x + 16, 307, caption, 21, MUTED), *views]
        if not i:
            lower = f"Modeled metal    {sum(g.area for g in shapes.values()):.3f} mm²"
            upper = "Each edit is compared directly with this original."
        else:
            added, removed = (sum(item[k] for item, _, _ in details) for k in ("added_mm2", "removed_mm2"))
            source_gain = sum(item["added_mm2"] for item, _, _ in details if item["net"] == source)
            lower = f"Added    {added:.3f} mm²     ·     Removed    {removed:.3f} mm²"
            upper = f"Of the new copper, {source_gain:.3f} mm² is on the source."
            for item, _, _ in details:
                if item["added_mm2"] + item["removed_mm2"] or item["function"] in ("source", "receiver"):
                    areas.append(dict(board=board, seed=seed, before=family, after=arm,
                                      before_artifact=roster[family]["artifact"], after_artifact=roster[arm]["artifact"],
                                      **item))
        body += [label(x + 16, bottom + 27, lower, 21, INK, True),
                 label(x + 16, bottom + 61, upper, 20, MUTED)]
    y = metrics(body, bottom + 145, pairs)
    for text in (
        "Areas sum planar unions by net and layer, including saved pours and lands. They exclude vertical barrel surfaces. Small differences may round to zero at this scale.",
        "Changes use the frozen editor’s geometry. The independent solver supplies the ranges. Direction requires separation in all required checks. Mixed or overlap earns no win.",
        "Loss, drop and sense display PEEC and also require four finite-volume checks. Sense and copper mutual inductance use magnitudes. Receiver capacitance is clamped.",
        "The rise check varies assumptions for contacts and deposition. Each metric describes its own tradeoff. See the full menu for the balanced edit and the published design.",
    ):
        y += 32
        body.append(label(34, y, text, 21, MUTED))
    return canvas(2400, y + 36, title, body), areas


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    root = args.root.resolve()
    verify_plan(root)
    folder = args.folder
    trials = csv_rows(folder / "copper-trials.csv")
    fields = csv_rows(folder / "copper-fields.csv")
    usable = {(r["board"], int(r["seed"]), r["arm"]) for r in trials if r["usable"] == "True"}
    areas = []
    for board in BOARDS:
        for seed in SEEDS:
            for family in PARENTS:
                if not all((board, seed, family + suffix) in usable for suffix in ("", "combined", "guarded")):
                    continue
                _, offers, inputs = ledger(root, board)
                archive = {(r["seed"], r["arm"]): r for r in offers}
                page, entries = plate(board, seed, family, trials, fields, archive, inputs)
                paint(page, folder / f"{board}-{seed}-{family}-growth.svg")
                areas.extend(entries)
    check(areas, "no eligible guarded and combined pair")
    write(folder / "copper-area.csv", areas)


if __name__ == "__main__":
    main()
