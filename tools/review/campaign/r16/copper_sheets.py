# SPDX-License-Identifier: GPL-3.0-or-later
"""Make side-by-side plates from the independent gallery and copper ledger."""
from argparse import ArgumentParser
from html import escape
from pathlib import Path
import re

from copper_results import HERE, DIAGNOSTIC, SEED, check, csv_rows, read, relation
from showcase14 import artwork, label, paint, span

ORDER = ("tone", "sampler", "mixer", "bipolar")
NAMES = {"capacity": "Routed parent", "width": "Width only",
         "combined": "Combined", "quiet": "Quiet"}
TEXT = "#12323b"
MUTED = "#395962"
BG = "#edf3f3"
GREEN = "#086443"
BROWN = "#97421c"
COLORS = {"lower": ("#e1f4eb", GREEN), "higher": ("#fbeade", BROWN),
          "mixed": ("#f6efd7", "#725409"), "overlap": ("#f1f5f6", MUTED),
          "missing": ("#f1f5f6", MUTED), "no pair": ("#f1f5f6", MUTED)}
W = 2160


def rect(x, y, width, height, fill):
    return f'<rect x="{x}" y="{y}" width="{width}" height="{height}" fill="{fill}"/>'


def interval_text(bounds, factor, unit, places):
    if not bounds:
        return "—"
    values = [x * factor for x in bounds]
    return span(*values, unit, places).strip()


def precision(readings, factor):
    """Do not round a separated pair into an apparent tie."""
    base = readings[0][1]
    for places in (4, 5, 6):
        def shown(pair):
            return tuple(float(f"{x * factor:.{places}g}") for x in pair) if pair else None
        if all(relation(shown(x), shown(base)) == relation(x, base)
               and (not x or x[0] == x[1] or shown(x)[0] != shown(x)[1])
               for _, x in readings):
            return places
    return 6


def range_of(r, name, absolute=False):
    lo, hi = (r[name + tag] for tag in ("_low", "_high"))
    if not lo and not hi:
        return None
    a, b = float(lo), float(hi)
    check(a <= b, "reversed interval")
    if absolute:
        check(a * b >= 0, "pickup sign crossing requires separate treatment")
        return tuple(sorted((abs(a), abs(b))))
    return a, b


def edits(row):
    if row["trial"] == "width":
        return row["resize"] + " trace segments widened"
    labels = [row["resize"] + " widened"]
    for k, name in (("tracks", "new track"), ("vias", "via"), ("pours", "pour")):
        count = int(row[k])
        if count:
            labels.append(f"{count} {name}" + ("s" if count != 1 else ""))
    return "  ·  ".join(labels)


def inputs(exports, ledger, b):
    extra = b in DIAGNOSTIC
    cohort = "installed" if extra else "strict"
    gallery = (exports / "installed" if extra else exports) / ("edit-" + b) / "gallery"
    rows = [r for r in ledger if r["board"] == b]
    screens = [r for r in csv_rows(HERE / "copper.csv") if r["board"] == b]
    roles = ["capacity"] + [r["trial"] for r in screens]
    attempts = {r["arm"]: r for r in csv_rows(gallery / "attempts.csv") if r["arm"] != "human"}
    check(set(roles) == set(attempts) and all(r["strict"] == "True" and r["board"] == b
          and int(r["seed"]) == SEED and r["submitted_opens"] == r["refill_opens"]
          == r["submitted_errors"] == r["refill_errors"] == "0" for r in attempts.values()),
          "incomplete or different native cohort")
    check(rows and all(r["cohort"] == cohort and int(r["seed"]) == SEED
          and r["parent_artifact"] == attempts["capacity"]["artifact_sha"]
          and r["child_artifact"] == attempts[r["trial"]]["artifact_sha"] for r in rows),
          "wrong artwork")
    check(len({r["paired_mm"] for r in rows}) == 1, "different field grids")
    check(all(r["paired_mm"] == r["parent_paired_mm"] and r["fv_mm"] == r["parent_fv_mm"]
              for r in rows), "different parent grids")
    by_role = {role: {r["axis"].partition("/")[0]: r for r in rows if r["trial"] == role}
               for role in roles[1:]}
    check(all(len(group) == 15 for group in by_role.values())
          and len(rows) == len(by_role) * 15, "incomplete field ledger")
    for screen in screens:
        check(screen["independent_parent_gate"] == str(not extra)
              and all(row["parent_file"] == screen["parent_sha256"]
                      and row["child_file"] == screen["saved_sha256"]
                      for row in by_role[screen["trial"]].values()), "mismatched paired screen")
    drawings = [(gallery / "boards" / (attempts[a]["artifact_sha"][:24] + ".svg"))
                .read_text(encoding="utf-8") for a in roles]
    return roles, drawings, screens, by_role


def metrics(board, groups, screens):
    """The displayed range is one named method. Color uses every required model."""
    tone = board == "tone"
    for key, title, factor, unit in (
            ("dc_W", "Copper loss", 1000 if tone else 1, "nW" if tone else "µW"),
            ("max_drop_V", "Max. drop", 1 if tone else 0.001, "µV" if tone else "mV"),
            ("sense_V", "Sense voltage", 1, "µV"),
            ("concentration_A_mm2", "Current density", 1, "A/mm²"),
            ("loop_H", "Drive inductance", 1, "nH"),
            ("copper_mutual_H", "Copper mutual", 1, "pH"),
            ("loop_area_mm2", "Loop area", 1, "mm²"),
            ("victim_F", "Receiver capacitance", 1000, "fF"),
            ("thermal_rise_K", "Board rise", 1, "K"),
            ("heat_sensitivity", "Rise sensitivity", 1, "K")):
        values = [r[key] for r in groups.values()]
        baseline, = {range_of(r, "shown_before") for r in values}
        edits = [(r["independent"], range_of(r, "shown_after")) for r in values]
        yield title, factor, unit, [(None, baseline)] + edits
    if board == "sampler":
        yield "fv"
        for key, title, factor, unit in (("dc_W", "Copper loss", 1, "µW"),
                                         ("max_drop_V", "Max. drop", 0.001, "mV"),
                                         ("sense_V", "Sense voltage", 1, "µV")):
            values = [r[key] for r in groups.values()]
            baseline, = {range_of(r, "wall_before") for r in values}
            yield title, factor, unit, [(None, baseline)] + [
                (r["extra_fv"], range_of(r, "wall_after")) for r in values]
    yield "portable"
    for key, title, unit in (("signed_magnetic_uV", "Pickup magnitude", "µV"),
                             ("reflow_flags", "Land flags", "")):
        baseline, = {range_of(r, "parent_" + key, True) for r in screens}
        changes = [range_of(r, "saved_" + key, True) for r in screens]
        if baseline is not None:
            yield title, 1, unit, [(None, baseline)] + [(relation(x, baseline), x) for x in changes]


def render(exports, ledger, b):
    roles, drawings, screens, groups = inputs(exports, ledger, b)
    receiver, = read(HERE / "sources16.json")[b]["sources"][0]["victims"]
    pitches = groups["width"]["dc_W"]["paired_mm"].replace(" ", " / ")
    count = len(roles)
    col = (W - 50) // count
    width = col - 16
    dims = {tuple(re.search(r'viewBox="([^"]+)"', s)[1].split()) for s in drawings}
    check(len(dims) == 1, "inconsistent board extents")
    _, _, a, h = map(float, next(iter(dims)))
    art_height = min(600, round((width - 16) * h / a) + 16)
    body = []
    extra = b in DIAGNOSTIC
    state = "Installed layers only  ·  original parts hold" if extra else "Strict native checks passed"
    body.extend([label(34, 57, b.title() + "   /   Routed copper", 46, TEXT, True),
                 label(W-34, 51, state, 28, BROWN if extra else GREEN, True, True),
                 label(36, 101, "R16   ·   Seed 23017   ·   Same placement and loads   ·   "
                       "Top copper in orange, bottom in cyan   ·   Receiver " + receiver, 23, MUTED),
                 label(W-34, 101, f"Field grids   {pitches} mm", 23, MUTED, right=True)])
    for i, role in enumerate(roles):
        x = 33 + col * i
        title = edits(screens[i-1]) if i else "Original traces and pours"
        body.extend([rect(x, 128, width, 94, "white"),
                     label(x+15, 166, NAMES[role], 30, TEXT, True),
                     label(x+15, 201, title, 19, MUTED),
                     rect(x, 222, width, art_height, "#0c1b2c"),
                     artwork(drawings[i], i, x+8, 230, width-16, art_height-16)])
    y = 222 + art_height

    def section(title, right):
        return [label(34, y+42, title, 26, TEXT, True),
                label(W-34, y+42, right, 21, MUTED, right=True)]
    body.extend(section("Independent field estimates", "Each label compares the edit with the routed parent"))
    y += 60
    for metric in metrics(b, groups, screens):
        if metric == "fv":
            body.extend(section("Separate finite-volume check   ·   0.15 / 0.125 mm",
                                "Wall model shown   ·   Labels require all four methods"))
            y += 60
            continue
        if metric == "portable":
            body.extend(section("Portable checks", "Pickup includes ideal component closures"))
            y += 60
            continue
        title, factor, unit, readings = metric
        places = precision(readings, factor)
        for i, (vote, bounds) in enumerate(readings):
            x = 33 + col * i
            bg, fg = COLORS[vote] if vote else ("white", TEXT)
            show = {"missing": "Unavailable" if not bounds else "Partial"}.get(vote, vote)
            body.extend([rect(x, y, width, 46, bg),
                         label(x+14, y+31, title if not vote else show.capitalize(), 21, fg),
                         label(x+width-14, y+31, interval_text(bounds, factor, unit, places),
                               22, TEXT, True, True)])
        y += 48
    y += 12
    notes = [
        "Ranges show PEEC electrical estimates, clamped capacitance at 1 V and rise above ambient. Labels include finite-volume and second panel checks where applicable.",
        "Lower or higher requires separation before rounding across all required models. Mixed indicates model disagreement. Overlap leaves the change unresolved.",
        "Rise sensitivity varies contact and heat deposition assumptions. Land flags indicate possible soldering imbalance. Neither test establishes build readiness."
    ]
    if b == "tone":
        notes[-1] = "One grid placed heat outside the laminate. The separate heat sensitivity study shows overlapping ranges. Neither result establishes build readiness."
    if b == "sampler":
        notes.append("Partial shows PEEC alone. The original coarse grid failed to resolve a ground contact. The separate finite-volume study cannot remove that hold.")
    if extra:
        notes.append("The original referee held all four boards for changes to disabled layer records. This diagnostic checks installed layers and receives no primary credit.")
    for note in notes:
        y += 31
        body.append(label(34, y, note, 20, MUTED))
    height = y + 28
    return "".join([f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{height}" '
                    f'viewBox="0 0 {W} {height}"><title>{escape(b.title())} copper edits</title>',
                    rect(0, 0, W, height, BG), *body, "</svg>"])


def index():
    """A static, offline index. Graphics keep their vector originals for zoom."""
    summaries = {
        "tone": "Combined cuts loss most sharply and raises receiver capacitance. Quiet cuts both, "
                "but its modeled pickup rises when the portable check includes component paths.",
        "mixer": "Combined and Quiet both reduce loss and magnetic transfer. Combined increases "
                 "receiver capacitance. All three edits add three assembly warnings.",
        "sampler": "Combined reduces receiver capacitance but increases copper-only magnetic transfer. "
                   "A coarse ground-contact check failed. The separate finer test finds less loss "
                   "with both edits and unchanged maximum drop.",
        "bipolar": "Combined cuts loss most sharply and raises panel capacitance at the receiver "
                   "from 97–99 to 171–173 fF. "
                   "Quiet lowers both and introduces six assembly warnings. The primary hold remains.",
    }
    nav = "".join(f'<a href="#{b}">{b.title()}</a>' for b in ORDER)
    pages = []
    for b in ORDER:
        state = "Installed layers · diagnostic" if b in DIAGNOSTIC else "Strict native checks"
        pages.append(f'<section id="{b}"><p class="kicker">{state}</p><h2>{b.title()}</h2>'
                     f'<p>{escape(summaries[b])}</p><a href="{b}.svg">'
                     f'<img loading="lazy" src="{b}.png" alt="{b.title()} copper drawings and paired measurements. '
                     f'{escape(summaries[b])}"></a><p class="links"><a href="{b}.svg">Zoomable drawing</a>'
                     f' · <a href="{b}.png">PNG</a> · <a href="#top">Back to top</a></p></section>')
    return """<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>R16 copper edits on routed boards</title>
<style>
body{font:18px/1.5 system-ui,sans-serif;margin:0;background:#f8fbfb;color:#12323b}
main{max-width:1620px;margin:auto;padding:clamp(20px,4vw,64px)}
h1,h2{line-height:1.1;letter-spacing:-.03em;margin:0 0 .4em}
h1{font-size:clamp(34px,4vw,64px)}h2{font-size:clamp(27px,3vw,46px)}
p{max-width:78ch}.kicker{font-weight:650;font-size:.84em;color:#086443;margin:0 0 .7em}
nav{display:flex;flex-wrap:wrap;gap:.5em 1.5em;margin:1.8em 0}
a{color:#076457;text-underline-offset:.22em}.links{font-size:.93em}
section{border-top:1px solid #cededd;padding:2em 0 1em;break-inside:avoid}
img{display:block;width:100%;height:auto;margin:1.5em 0 .5em}
@media print{section{break-before:page}nav,.links{display:none}}
</style>
<body><main id="top"><p class="kicker">HaslamPCB · R16 · seed 23017</p>
<h1>What changed after routing?</h1>
<p>Eleven edits started from four routed layouts. Each sheet compares the original with its
saved edits under identical loads. Changes to copper can pull loss, voltage drop and coupling
in different directions. The sheets keep those results separate.</p>
<p>All edited files passed refill and readback with zero KiCad errors or opens. Mixer and
Bipolar retain their original part-record holds. The supplementary comparisons do not count
as placement attempts or establish manufacturing readiness.</p>
<p class="links"><a href="copper-fields.csv">Matched field data</a> ·
<a href="copper.csv">Portable measurements</a></p><nav>""" + nav + "</nav>" + "".join(pages) + "</main></body></html>\n"


def export_index(out, ledger):
    for source in (ledger, HERE / "copper.csv"):
        name = "copper-fields.csv" if source == ledger else "copper.csv"
        dest = out / name
        if not dest.exists():
            with dest.open("xb") as f:
                f.write(source.read_bytes())
        check(dest.read_bytes() == source.read_bytes(), "different copper ledger")
    with (out / "index.html").open("x", encoding="utf-8") as f:
        f.write(index())


def generate(exports, ledger, out, boards):
    rows = csv_rows(ledger)
    out.mkdir(exist_ok=True)
    for b in boards or ORDER:
        check(not any((out / (b + ext)).exists() for ext in (".png", ".svg")), "existing sheet")
        paint(render(exports, rows, b), out / b)
        print(out / (b + ".png"))
    if not boards:
        export_index(out, ledger)


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("exports", type=Path)
    p.add_argument("ledger", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--board", action="append", choices=ORDER)
    a = p.parse_args()
    generate(a.exports, a.ledger, a.out, a.board)
