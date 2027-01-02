# SPDX-License-Identifier: GPL-3.0-or-later
"""Four-way R18 copper plates and direct matched comparisons. Offline rendering only."""

from argparse import ArgumentParser
from html import escape
from pathlib import Path
import re

from copper_results18 import (BOARDS, COPPER, HERE, OWN, PARENT, SEEDS, SIBLINGS, VERSIONS,
                              check, csv_rows, read, write)
from copper_visual17 import (AXES, COLORS, MUTED, NO_COLOR, TEXT, artwork, canvas, cell,
                             edit_line, interval_text, label, lower_bound, paint, quantity,
                             range_of, rect, subset)

NAMES = {"hybrid": "R17 revision", "capacity2": "R18 revision",
         "r17combined": "R17 combined", "r17balanced": "R17 balanced",
         "r18combined": "R18 combined", "r18balanced": "R18 balanced", "fit": "Shared fit"}
DARK = "#153c47"
NEW = "#166664"
STEPS = OWN + VERSIONS
SHORT = ("R17 combined vs parent", "R17 balanced vs parent",
         "R18 combined vs parent", "R18 balanced vs parent",
         "Combined, R18 vs R17", "Balanced, R18 vs R17")
SCOPE = ("Combined, R18 vs R17", "Balanced, R18 vs R17",
         "R17 balanced vs combined", "R18 balanced vs combined")


def panel_rows(data, boards):
    for board in boards:
        for seed in SEEDS:
            for old, new in STEPS + SIBLINGS:
                group = subset(data, board, seed, old, new)
                for key, title in AXES:
                    row = group[key]
                    gap = lower_bound(row)
                    yield dict(board=board, seed=seed, before=old, after=new, metric=title, axis=row["axis"],
                               independent=row["independent"], edge_gap_percent_floor=gap[:-1] if gap else "",
                               before_file=row["before_file"], after_file=row["after_file"])


def metrics_line(rows, start, y, step, height=38):
    cells = []
    for i, (key, _) in enumerate(AXES):
        row = rows[key]
        bg, fg = COLORS.get(row["independent"], NO_COLOR)
        x = start + i * step
        cells += [rect(x, y, step - 3, height - 2, bg),
                  label(x + step - 14, y + height * .69, cell(row), 20, fg,
                        row["independent"] in ("lower", "higher"), True)]
    return cells


def headings(start, y, step):
    return [label(start + step * (i + 1) - 14, y, field, 18 if field == "Current density" else 20,
                  MUTED, True, True) for i, (_, field) in enumerate(AXES)]


def range_precision(bounds, factor):
    """Retain small gaps in the displayed intervals when the labels have room."""
    edges = sorted(set(x * factor for interval in bounds if interval for x in interval))
    for places in (5, 6, 7):
        if len({f"{x:.{places}g}" for x in edges}) == len(edges):
            return places
    return 7


def matrix(data, boards):
    title = "Copper choices after two placement revisions"
    width, start, step = 2256, 564, 184
    body = [label(36, 61, title, 46, TEXT, True),
            label(36, 103, "Each revision starts from the same fit. The first four rows compare edits with their own saved revision. The last two compare complete paths.", 24, MUTED)]
    y = 126
    for n, b in enumerate(boards):
        body += [label(35, y + 31, b.title(), 29, TEXT, True), label(214, y + 31, "Comparison", 20, MUTED, True)]
        body += headings(start, y + 31, step)
        y += 47
        for seed in SEEDS:
            body += [rect(32, y, 165, 230, DARK), label(55, y + 98, "SEED", 17, "#c4e5e3", True),
                     label(55, y + 140, str(seed), 31, "white", True)]
            for i, (old, new) in enumerate(STEPS):
                rows = subset(data, b, seed, old, new)
                if i == 4:
                    y += 4
                body += [rect(200, y, start - 203, 36, "white"),
                         label(215, y + 26, SHORT[i], 20, TEXT, i >= 4)]
                body += metrics_line(rows, start, y, step)
                y += 38
            y += 8
    for note in (
        "Arrows show the smallest percentage separation of range edges across required methods, rounded down. Very small gaps or zero baselines show direction alone.",
        "Mixed means methods disagree. Overlap leaves the direction unresolved. Held marks missing support. No pair means the saved comparison was unavailable.",
        "Same marks duplicate physical copper. Sense voltage and copper mutual inductance use magnitudes. Receiver C uses a clamped receiver.",
        "Rise check is a separate heat sensitivity. Cross-version differences can reflect both placement and routing. Review the plates for absolute ranges.",
    ):
        y += 30
        body += [label(36, y, note, 20, MUTED)]
    return canvas(width, y + 31, title, body)


def artwork_by_arm(exports, data, roster, board, seed):
    """Match saved artwork to the assigned strict artifact, regardless of label aliases."""
    gallery = exports / ("edit-" + board) / "gallery"
    result = {}
    strict = {a: row for a, row in roster.items() if row["strict"] == "True"}
    if not strict:
        return result
    attempts = [r for r in csv_rows(gallery / "attempts.csv") if int(r["seed"]) == seed and
                r["board"] == board and r["arm"] != "human"]
    for arm, trial in strict.items():
        attempt, = [r for r in attempts if r["arm"] == arm]
        check(attempt["strict"] == "True" and attempt["artifact_sha"] == trial["artifact"]
              and all(attempt[k] == "0" for k in ("submitted_errors", "refill_errors",
                                                 "submitted_opens", "refill_opens")), "unconfirmed plate")
        for row in data:
            if row["board"] != board or int(row["seed"]) != seed:
                continue
            for side in ("before", "after"):
                if row[side] == arm:
                    check(row[side + "_artifact"] == trial["artifact"] and row[side + "_file"] == trial["saved"],
                          "measurement and art differ")
        path = gallery / "boards" / (trial["artifact"][:24] + ".svg")
        result[arm] = path.read_text(encoding="utf-8")
    check(len({re.search(r'viewBox="([^"]+)"', svg)[1] for svg in result.values()}) == 1,
          "different board extents")
    return result


def placement_images(arts, rows, start, step, height):
    body = [label(35, 179, "Routed layouts", 23, TEXT, True)]
    for i, arm in enumerate(("fit", "hybrid", "capacity2")):
        slot = (height + 63) // 3
        y = 207 + slot * i
        color = (MUTED, DARK, NEW)[i]
        body += [rect(32, y, start - 42, 34, color), label(45, y + 24, NAMES[arm], 20, "white", True)]
        if arm in arts:
            body.append(artwork(arts[arm], 10 + i, 37, y + 39, start - 54, slot - 48))
        else:
            body.append(label(48, y + 92, "Unavailable", 18, MUTED))
    for i, arm in enumerate(COPPER):
        x = start + i * step
        color = NEW if i >= 2 else DARK
        body += [rect(x, 142, step - 8, 55, color), label(x + 15, 179, NAMES[arm], 27, "white", True),
                 rect(x, 201, step - 8, height + 67, "white")]
        entry = rows[arm]
        if arm not in arts:
            why = "Native hold" if entry["scheduled"] == "saved" else entry["scheduled"].capitalize()
            body.append(label(x + 18, 261, why, 23, MUTED, True))
            continue
        cap = edit_line(entry)
        body.append(label(x + 14, 236, cap, 19, MUTED))
        body.append(artwork(arts[arm], i, x + 6, 248, step - 20, height))
        if entry["alias"]:
            body.append(label(x + step - 22, 179, "Same as " + NAMES[entry["alias"]], 17, "#d9fbf3", True, True))
    return body


def plate(exports, data, trials, board, seed):
    roster = {r["arm"]: r for r in trials if r["board"] == board and int(r["seed"]) == seed}
    check(set(roster) == set(NAMES), "incomplete intervention roster")
    group = {arm: subset(data, board, seed, PARENT[arm], arm) for arm in COPPER}
    originals = {"fit": subset(data, board, seed, "fit", "r17combined"),
                 "hybrid": group["r17combined"], "capacity2": group["r18combined"]}
    arts = artwork_by_arm(exports, data, roster, board, seed)
    width, start, step = 2510, 287, 548
    title = f"{board.title()}   /   Copper after placement   ·   {seed}"
    grids = {r["after_paired_mm"] for g in group.values() for r in g.values() if r["after_paired_mm"]}
    grid = " / ".join(next(iter(grids)).split()) + " mm" if len(grids) == 1 else "see evidence"
    source, = read(HERE / "sources18.json")[board]["sources"]
    receiver, = source["victims"]
    body = [label(33, 64, title, 46, TEXT, True),
            label(34, 109, "Each pair starts from its own saved revision. The two revisions use the same initial draft.", 25, MUTED),
            label(width - 37, 60, "Field grids    " + grid, 23, MUTED, True, True),
            label(width - 37, 105, f"Charge probe    {source['net']} → {receiver}", 23, MUTED, False, True)]
    body += placement_images(arts, roster, start, step, 510)
    y = 822
    body += [label(33, y, "Independent ranges", 25, TEXT, True),
             label(width - 41, y, "Directions compare each edit with its own revision", 22, MUTED, False, True)]
    y += 17
    units_by_axis = {}
    for key, field in AXES:
        values = [g[key] for g in group.values()]
        bounds = [range_of(r, "shown_after") for r in values]
        factor, units = quantity(key, bounds)
        units_by_axis[key] = (factor, units)
        places = range_precision(bounds, factor)
        body += [rect(31, y, start - 39, 44, "white"), label(43, y + 30, field, 22, TEXT, True)]
        for n, sample in enumerate(values):
            x = start + n * step
            vote = sample["independent"]
            bg, ink = COLORS.get(vote, NO_COLOR)
            show = ("Partial" if bounds[n] else "Held") if vote == "missing" else vote.capitalize()
            text = interval_text(bounds[n], factor, units, places)
            body += [rect(x, y, step - 8, 44, bg), label(x + 15, y + 30, show, 21, ink, True),
                     label(x + step - 23, y + 30, text, 23 if len(text) < 26 else 20, TEXT, True, True)]
        y += 47
    y += 36
    body += [label(33, y, "Before edits", 25, TEXT, True)]
    spacing = 243
    body += headings(start, y, spacing)
    y += 16
    for arm, table in originals.items():
        color = {"fit": MUTED, "hybrid": DARK, "capacity2": NEW}[arm]
        body += [rect(31, y, start - 39, 40, color), label(43, y + 27, NAMES[arm], 20, "white", True)]
        for n, (key, _) in enumerate(AXES):
            factor, units = units_by_axis[key]
            bounds = range_of(table[key], "shown_before")
            span = interval_text(bounds, factor, units, 5)
            x = start + n * spacing
            body += [rect(x, y, spacing - 3, 40, "white"),
                     label(x + spacing - 14, y + 27, span, 18 if len(span) < 21 else 15, TEXT, False, True)]
        y += 43
    y += 36
    body += [label(33, y, "Direct comparisons", 25, TEXT, True)]
    body += headings(428, y, 227)
    y += 18
    for i, (old, new) in enumerate(VERSIONS + SIBLINGS):
        body += [rect(31, y, 394, 40, "white"), label(44, y + 27, SCOPE[i], 21, TEXT, i < 2)]
        body += metrics_line(subset(data, board, seed, old, new), 428, y, 227, 42)
        y += 42
    y += 14
    for line in (
        "Only independent native passes are pictured. The four edits share a drawing scale. Small previews show the initial fit and each revision. Same denotes duplicate copper.",
        "Ranges show PEEC and one charge model. Loss, drop and sense require four additional finite-volume checks. Receiver C is clamped. Copper |M| excludes ideal component closures.",
        "Board rise is above ambient. Rise check tests contact and heat deposition assumptions separately. Overlap is unresolved. Mixed means disagreement across methods.",
        "Percentages use the smallest separation between interval edges across all required models, rounded down. Very small gaps and zero baselines show direction alone.",
    ):
        y += 30
        body += [label(35, y, line, 21, MUTED)]
    return canvas(width, y + 30, title, body)


def index():
    """An offline index. Keep the route evidence separate from portable scheduling."""
    sections = []
    for b in BOARDS:
        images = []
        for seed in SEEDS:
            name = f"{b}-{seed}"
            images.append(f'<figure><a href="{name}.svg"><img src="{name}.png" loading="lazy" '
                          f'alt="{b.title()} seed {seed}, two revisions and four copper options"></a>'
                          f'<figcaption>Seed {seed} &nbsp; <a href="{name}.svg">Vector</a> '
                          f'<a href="{name}.png">PNG</a></figcaption></figure>')
        sections.append(f'<section><h2>{escape(b.title())}</h2><div>{"".join(images)}</div></section>')
    return """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>R18 copper comparisons</title><style>
*{box-sizing:border-box}body{margin:auto;max-width:1440px;background:#edf3f3;color:#12323b;
font:17px/1.55 system-ui,sans-serif;padding:clamp(14px,3vw,44px)}a{color:#086443;font-weight:650;
text-underline-offset:4px}h1,h2{line-height:1.12;margin:0 0 .45em}h1{font-size:clamp(32px,4vw,54px)}
h2{font-size:32px}p{max-width:78ch;margin:0 0 1.1em}nav{display:flex;gap:1.3em;flex-wrap:wrap;
margin:1.6em 0}section{padding:2em 0;border-top:1px solid #9bb2b3}img{display:block;width:100%;
height:auto}figure{margin:0;background:white}figcaption{padding:.8em 1em;font-weight:650}
figcaption a{margin-left:1em}div{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,480px),1fr));gap:16px}
small{font-size:15px;font-weight:650;color:#395962;display:block;margin-bottom:1em}
</style><body><small>R18 &nbsp; / &nbsp; SAVED COPPER</small>
<h1>Two revisions, four copper options</h1>
<p>R17 and R18 each revise one shared fit draft. Combined and balanced are separate edits of each revision.
Compare an edit with its own parent to isolate copper changes. The direct R18 and R17 comparisons also include placement and routing.</p>
<nav><a href="copper-directions.csv">Displayed comparisons</a>
<a href="copper-trials.csv">Assigned boards</a><a href="copper-fields.csv">Measured intervals</a></nav>
<figure><a href="copper-directions.svg"><img src="copper-directions.png"
alt="Copper comparison matrix across matched circuits and seeds"></a>
<figcaption>All interventions <a href="copper-directions.svg">Vector</a>
<a href="copper-directions.png">PNG</a></figcaption></figure>
<p style="margin-top:1.25em">Select any image to zoom. Ranges describe numerical sensitivity.
A small baseline can yield a large relative difference. Check actual magnitudes and other constraints before choosing.</p>
""" + "".join(sections) + "</body></html>\n"


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("exports", type=Path)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    ledger = csv_rows(args.folder / "copper-trials.csv")
    data = csv_rows(args.folder / "copper-fields.csv")
    write(args.folder / "copper-directions.csv", list(panel_rows(data, BOARDS)))
    paint(matrix(data, BOARDS), args.folder / "copper-directions.svg")
    for board in BOARDS:
        for seed in SEEDS:
            paint(plate(args.exports, data, ledger, board, seed), args.folder / f"{board}-{seed}.svg")
    (args.folder / "index.html").write_text(index(), encoding="utf-8")


if __name__ == "__main__":
    main()
