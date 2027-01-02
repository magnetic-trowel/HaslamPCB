# SPDX-License-Identifier: GPL-3.0-or-later
"""Print-ready copper comparisons from the native vector gallery and verified ledgers."""

from argparse import ArgumentParser
from html import escape
from math import floor, isfinite
from pathlib import Path
import re

from copper_results17 import (BOARDS, COMPARISONS, HERE, ROLES, SEEDS, check, csv_rows, read, write)
from copper_sheets import COLORS, TEXT, MUTED, BG, rect, precision, interval_text
from showcase14 import artwork, label, paint

AXES = (("dc_W", "Copper loss"), ("max_drop_V", "Max. drop"), ("sense_V", "Sense"),
        ("concentration_A_mm2", "Current density"), ("loop_H", "Drive L"),
        ("copper_mutual_H", "Copper |M|"), ("victim_F", "Receiver C"),
        ("thermal_rise_K", "Board rise"), ("heat_sensitivity", "Rise check"))
NAMES = dict(fit="Routed draft", r16combined="R16 combined", r17balanced="R17 balanced")
NO_COLOR = ("#f1f5f6", MUTED)


def range_of(row, prefix):
    bounds = [row[prefix + suffix] for suffix in ("_low", "_high")]
    if all(v in (None, "") for v in bounds):
        return None
    low, high = map(float, bounds)
    check(isfinite(low) and isfinite(high) and low <= high, "invalid interval")
    return low, high


def lower_bound(row):
    """Smallest fractional separation over every method, rounded toward zero."""
    sign = row["independent"]
    if sign not in {"lower", "higher"}:
        return None
    if row["section"] == "aux":
        methods = ["shown"]
    elif row["section"] == "electric":
        methods = ["panel", "coverage"]
    elif row["axis"].partition("/")[0] in ("dc_W", "max_drop_V", "sense_V"):
        methods = ["peec", "wall", "land", "overlay_wall", "overlay_land"]
    elif row["axis"] == "thermal_rise_K":
        methods = ["steady"]
    else:
        methods = ["peec"]
    bases = []
    for method in methods:
        before = range_of(row, method + "_before")
        after = range_of(row, method + "_after")
        check(before and after and min(*before, *after) >= 0, "missing magnitude interval")
        base, value = (before[0], after[1]) if sign == "lower" else (before[1], after[0])
        check((value < base if sign == "lower" else value > base), "contradictory direction")
        if base:
            bases.append(100. * abs(value - base) / base)
    if len(bases) != len(methods) or not all(map(isfinite, bases)):
        return None
    x = min(bases)
    precision = 0 if x >= 10 else 1 if x >= 1 else 2 if x >= .1 else 3
    shown = floor(x * 10**precision) / 10**precision
    return (f"{shown:.{precision}f}%" if shown else None)


def cell(row):
    sign = row["independent"]
    if sign in ("lower", "higher"):
        amount = lower_bound(row)
        if amount:
            return ("↓ " if sign == "lower" else "↑ ") + amount
    return {"missing": "Held", "no pair": "No pair", "alias": "Same", "mixed": "Mixed"}.get(
        sign, sign.capitalize())


def canvas(width, height, title, body):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
            f'viewBox="0 0 {width} {height}"><title>{escape(title)}</title>'
            + rect(0, 0, width, height, BG) + "".join(body) + "</svg>")


def subset(data, board, seed, old, new):
    rows = [r for r in data if (r["board"], int(r["seed"]), r["before"], r["after"]) ==
            (board, seed, old, new)]
    index = {r["axis"].partition("/")[0]: r for r in rows}
    check(len(rows) == len(index) == 15, "incomplete study")
    return index


def matrix(data, boards=BOARDS):
    width = 2160
    title = "Copper changes on the same routed drafts"
    body = [label(38, 66, title, 48, TEXT, True),
            label(38, 111, "Each row compares two saved boards with identical placement. The third row in each group compares the two edits directly.", 25, MUTED)]
    legends = ("R16 combined vs draft", "R17 balanced vs draft", "Balanced vs combined")
    start, col = 538, 176
    y = 151
    body.extend([label(38, y + 12, "Board and seed", 20, MUTED, True),
                 label(262, y + 12, "Comparison", 20, MUTED, True)])
    for n, (_, field) in enumerate(AXES):
        body.append(label(start + col * (n + 1) - 13, y + 12, field,
                          17 if field == "Current density" else 20, MUTED, True, True))
    y += 32
    for b in boards:
        for seed in SEEDS:
            body += [rect(30, y, 211, 129, "#163c47"), label(49, y + 52, b.title(), 28, "white", True),
                     label(49, y + 90, str(seed), 24, "#cbe6e4")]
            for n, (old, new) in enumerate(COMPARISONS):
                rows = subset(data, b, seed, old, new)
                body += [rect(244, y, start - 247, 41, "white"),
                         label(259, y + 29, legends[n], 21, TEXT, n == 2)]
                for i, (key, _) in enumerate(AXES):
                    row = rows[key]
                    bg, fg = COLORS.get(row["independent"], NO_COLOR)
                    x = start + i * col
                    body += [rect(x, y, col - 3, 41, bg), label(x + col - 13, y + 28, cell(row),
                             21, fg, row["independent"] in ("lower", "higher"), True)]
                y += 44
            y += 9
    lines = [
        "Arrows show the smallest percentage gap across all required methods, rounded down. No number means a tiny gap or a zero baseline.",
        "Mixed means the methods disagree. Overlap means their ranges intersect within each method. Held indicates insufficient evidence. No comparison is a fabrication recommendation.",
        "Sense voltage and copper mutual inductance use magnitudes. Receiver capacitance assumes a clamped receiver.",
        "The rise check varies heat deposition and component contact assumptions. It cannot resolve a hold in the primary board rise test.",
    ]
    for line in lines:
        y += 32
        body.append(label(39, y, line, 20, MUTED))
    return canvas(width, y + 30, title, body)


def edit_line(row):
    n = int(row["resize"])
    parts = [f"{n} widened"]
    for field, text in (("tracks", "new trace"), ("vias", "via"), ("pours", "pour")):
        n = int(row[field])
        if n:
            parts.append(f"{n} {text}" + ("s" if n != 1 else ""))
    return "  ·  ".join(parts)


def drawings(gallery, board, seed, groups):
    attempts = {i["arm"]: i for i in csv_rows(gallery / "attempts.csv")
                if i["board"] == board and int(i["seed"]) == seed and i["arm"] != "human"}
    check(set(attempts) == set(NAMES), "incomplete native gallery")
    for arm, info in attempts.items():
        check(info["strict"] == "True" and all(info[q] == "0" for q in
              ("submitted_opens", "refill_opens", "submitted_errors", "refill_errors")),
              "unexpected native hold")
        for group, metrics in groups.items():
            side = "before" if arm == "fit" else "after" if arm == group else None
            if side:
                check(all(row[side + "_artifact"] == info["artifact_sha"]
                          for row in metrics.values()), "incorrect reference artwork")
    names = [attempts[arm]["artifact_sha"][:24] + ".svg" for arm in NAMES]
    arts = [(gallery / "boards" / name).read_text(encoding="utf-8") for name in names]
    check(len({re.search(r'viewBox="([^"]+)"', s)[1] for s in arts}) == 1, "different board extents")
    return arts


def quantity(key, bounds):
    maxval = max((pair[1] for pair in bounds if pair), default=0)
    if key == "dc_W":
        return (1e3, "nW") if maxval < 1 else (1e-3, "mW") if maxval > 1000 else (1, "µW")
    if key in ("max_drop_V", "sense_V"):
        return (1e-3, "mV") if maxval > 1000 else (1, "µV")
    return {"victim_F": (1e3, "fF"), "copper_mutual_H": (1, "pH"), "loop_H": (1, "nH"),
            "concentration_A_mm2": (1, "A/mm²"), "thermal_rise_K": (1, "K"),
            "heat_sensitivity": (1, "K")}[key]


def plate(exports, data, trials, board, seed):
    groups = {arm: subset(data, board, seed, "fit", arm) for arm in ROLES}
    other = subset(data, board, seed, *ROLES)
    gallery = exports / ("edit-" + board) / "gallery"
    arts = drawings(gallery, board, seed, groups)
    menu = {r["arm"]: r for r in trials if r["board"] == board and int(r["seed"]) == seed}
    for role, group in groups.items():
        check(menu[role]["saved"] == group["dc_W"]["after_file"] and
              menu[role]["parent"] == group["dc_W"]["before_file"], "incorrect trial")
    pitch, = {v[p] for g in groups.values() for v in g.values() for p in ("before_paired_mm", "after_paired_mm")}
    receiver, = read(HERE / "sources17.json")[board]["sources"][0]["victims"]
    width, col = 2160, 702
    title = f"{board.title()}   /   Routed copper   ·   {seed}"
    body = [label(34, 63, title, 46, TEXT, True),
            label(34, 106, "Each edit starts from the same draft. All three saved files passed independent native checks.", 24, MUTED),
            label(width - 35, 60, "Field grids    " + pitch.replace(" ", " / ") + " mm", 24, MUTED, True, True),
            label(width - 35, 103, "Receiver    " + receiver, 23, MUTED, False, True)]
    _, _, w, h = map(float, re.search(r'viewBox="([^"]+)"', arts[0])[1].split())
    art_height = min(590, round(676 * h / w))
    for i, arm in enumerate(NAMES):
        x = 31 + col * i
        caption = "R16 fit  ·  original routed copper" if arm == "fit" else edit_line(menu[arm])
        body += [rect(x, 136, col - 8, art_height + 114, "white"),
                 label(x + 17, 177, NAMES[arm], 30, TEXT, True),
                 label(x + 17, 211, caption, 21, MUTED),
                 artwork(arts[i], i, x + 9, 230, col - 26, art_height)]
    y = art_height + 281
    body += [label(34, y, "Independent ranges", 24, TEXT, True),
             label(width - 39, y, "Cell colors show direction against the routed draft", 21, MUTED, False, True)]
    y += 14
    for key, field in AXES:
        rows = [g[key] for g in groups.values()]
        parent, = {range_of(r, "shown_before") for r in rows}
        entries = [(None, parent)] + [(r["independent"], range_of(r, "shown_after")) for r in rows]
        scale, unit = quantity(key, [pair for _, pair in entries])
        places = precision(entries, scale)
        for i, (sign, pair) in enumerate(entries):
            x = 31 + col * i
            bg, fg = COLORS.get(sign, NO_COLOR) if sign else ("white", TEXT)
            name = ("Partial" if pair else "Held") if sign == "missing" else sign
            body += [rect(x, y, col - 8, 43, bg), label(x + 16, y + 29, name.capitalize() if name else field,
                     22, fg), label(x + col - 25, y + 29, interval_text(pair, scale, unit, places),
                                   23, TEXT, True, True)]
        y += 46
    y += 34
    body.append(label(34, y, "R17 balanced against R16 combined", 24, TEXT, True))
    y += 13
    for n, (key, field) in enumerate(AXES):
        x = 31 + 233 * n
        bg, fg = COLORS.get(other[key]["independent"], NO_COLOR)
        body += [rect(x, y, 230, 72, bg), label(x + 12, y + 27, field, 20, MUTED),
                 label(x + 12, y + 57, cell(other[key]), 23, fg, True)]
    y += 87
    notes = (
        "Ranges show PEEC and one charge model. Loss, drop and sense require four finite-volume checks as well. Copper |M| excludes ideal closures.",
        "Board rise and the separate contact sensitivity are in kelvin above ambient. A held result receives no directional credit. Grid and modeling ranges describe numerical spread.",
        "Percentages show the smallest interval separation across required methods, rounded down. Mixed means method disagreement. Overlap leaves the direction unresolved.",
    )
    for note in notes:
        y += 31
        body.append(label(35, y, note, 20, MUTED))
    return canvas(width, y + 28, title, body)


def direction_rows(data, boards):
    """The exact bounds behind each matrix cell. Keep unrounded intervals in copper-fields.csv."""
    for board in boards:
        for seed in SEEDS:
            for old, new in COMPARISONS:
                axes = subset(data, board, seed, old, new)
                for key, title in AXES:
                    row = axes[key]
                    shown = lower_bound(row)
                    yield dict(board=board, seed=seed, before=old, after=new, measure=title,
                               axis=row["axis"], direction=row["independent"],
                               edge_gap_percent_floor=shown[:-1] if shown else "",
                               before_file=row["before_file"], after_file=row["after_file"])


def index(boards):
    """Offline links to the original vector plates and their raster previews."""
    notes = {
        "light": "Balanced reduces copper loss on both drafts. Receiver capacitance overlaps the draft on both. Combined cuts loss further and increases receiver capacitance.",
        "logic": "On both drafts combined cuts loss much further. Balanced limits added receiver capacitance, though both edits increase it against the draft.",
        "valve": "The result changes with the route. Combined leads on loss for 19531. Balanced leads on loss, drop and modeled board rise for 47221.",
        "buffer": "Combined lowers copper mutual inductance on both drafts. Receiver capacitance remains unresolved across the two methods for 47221.",
    }
    links, sections = [], []
    for board in boards:
        links.append(f'<a href="#{board}">{board.title()}</a>')
        plates = []
        for seed in SEEDS:
            stem = f"{board}-{seed}"
            plates.append(f'<figure><a href="{stem}.svg"><img loading="lazy" width="2160" '
                          f'src="{stem}.png" alt="{board.title()} {seed} routed draft and both saved copper options"></a>'
                          f'<figcaption>Seed {seed} &nbsp; <a href="{stem}.svg">Vector</a> '
                          f'<a href="{stem}.png">PNG</a></figcaption></figure>')
        sections.append(f'<section id="{board}"><h2>{board.title()}</h2><p>{escape(notes[board])}</p>'
                        f'<div class="plates">{"".join(plates)}</div></section>')
    return """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>R17 copper comparisons</title>
<style>
*{box-sizing:border-box}body{margin:0 auto;max-width:1380px;background:#edf3f3;color:#12323b;
font:17px/1.5 system-ui,sans-serif;padding:clamp(14px,3vw,44px)}a{color:#086443;font-weight:650;
text-underline-offset:4px}h1,h2{line-height:1.12;margin:0 0 .42em}h1{font-size:clamp(32px,4vw,58px)}
h2{font-size:32px}p{max-width:78ch;margin:0 0 1.15em}nav{display:flex;gap:1.3em;flex-wrap:wrap;
margin:1.6em 0}section{padding:2em 0;border-top:1px solid #9bb2b3}img{display:block;width:100%;
height:auto}figure{margin:0;background:white}figcaption{padding:.8em 1em;font-weight:650}
figcaption a{margin-left:1em}.plates{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,475px),1fr));gap:16px}
small{font-size:15px;font-weight:650;color:#395962;display:block;margin-bottom:1em}
</style><body><small>R17 &nbsp; / &nbsp; SAVED COPPER</small>
<h1>Which edits help on each route?</h1>
<p>The two options start from identical placement and routed copper. Independent checks compare
each saved edit with its draft, then compare balanced directly with combined. Select a figure for the full vector drawing.</p>
<nav>""" + "".join(links) + """</nav>
<figure><a href="copper-directions.svg"><img src="copper-directions.png"
alt="Independent comparisons of the draft, R16 combined and R17 balanced by circuit and seed"></a>
<figcaption>All comparisons <a href="copper-directions.svg">Vector</a>
<a href="copper-directions.png">PNG</a> <a href="copper-directions.csv">CSV</a></figcaption></figure>
<p style="margin-top:1.2em">Percentages show the smallest separation between range edges across
required methods. A small baseline can give a large relative change. Check the absolute values
on each plate and review unresolved results before making a design decision.</p>
""" + "".join(sections) + "</body></html>\n"


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("exports", type=Path, help="R17 export root containing edit-CASE/gallery")
    parser.add_argument("folder", type=Path, help="Folder with verified copper-fields.csv and copper-trials.csv")
    parser.add_argument("--boards", choices=BOARDS, nargs="+", default=BOARDS)
    args = parser.parse_args()
    data = csv_rows(args.folder / "copper-fields.csv")
    trials = csv_rows(args.folder / "copper-trials.csv")
    write(args.folder / "copper-directions.csv", list(direction_rows(data, args.boards)))
    paint(matrix(data, args.boards), args.folder / "copper-directions.svg")
    for board in args.boards:
        for seed in SEEDS:
            paint(plate(args.exports, data, trials, board, seed), args.folder / f"{board}-{seed}.svg")
    (args.folder / "index.html").write_text(index(args.boards), encoding="utf-8")


if __name__ == "__main__":
    main()
