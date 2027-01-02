# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline R19 galleries with independent ranges, all slots and clearly marked examples."""
from argparse import ArgumentParser
from pathlib import Path
import re

from copper_results19 import (ARMS, BOARDS, FAMILIES, HERE, PARENTS, POOLS, SEEDS,
                              check, csv_rows, read)
from copper_visual17 import (AXES, MUTED, TEXT, artwork, canvas, interval_text, label,
                             paint, quantity, range_of, rect, subset)
from copper_visual18 import range_precision

ORIGIN = {"fit": "Fit", "retry": "Astra", "hybrid": "R17", "capacity2": "R18"}
TITLE = {"pfet": "PFET", "sensors": "Sensors", "dimmer": "Dimmer", "bridge": "Bridge"}
COLORS = {"fit": "#3a5970", "retry": "#735236", "hybrid": "#2e5575", "capacity2": "#07635f"}
INK = "#133746"
DEEP = "#174d56"
GREEN = "#00634f"
BRIGHT = "#dbf1e6"


def short(arm):
    if arm == "human":
        return "Human"
    for parent, code in ORIGIN.items():
        if arm.startswith(parent):
            suffix = arm[len(parent):]
            return code + {"": "", "combined": " + C", "balanced": " + B"}[suffix]
    raise ValueError("unexpected arm")


def display_name(arm):
    if arm == "human":
        return "Published design"
    if arm == "fit":
        return "Original fit"
    if arm == "retry":
        return "Astra retry"
    p, = [k for k in PARENTS if arm.startswith(k)]
    tag = {"": "revision", "combined": "+ combined", "balanced": "+ balanced"}[arm[len(p):]]
    return ORIGIN[p] + " " + tag


def reason(row):
    if row["usable"] == "True":
        return ""
    if row["arm"] == "human":
        return "Mechanical hold" if row.get("mechanical") == "False" else "Original held"
    if row.get("source_status") in ("no candidate", "placement DRC", "route DRC", "no measured fit loss", "not assigned"):
        text = row["source_status"]
        return text[:1].upper() + text[1:]
    return {"no draft": "No eligible parent", "no trial": "No proposal", "unavailable": "No saved board",
            "native hold": "Primary native hold", "held": "Saved edit held",
            "saved": "Native hold"}.get(row["scheduled"], "Unavailable")


def edit_counts(row):
    counts = []
    if int(row["resize"]):
        counts.append(f'{row["resize"]} widened')
    for item in ("tracks", "vias", "pours"):
        n = int(row[item])
        if n:
            counts.append(f"{n} " + (item[:-1] if n == 1 else item))
    return "   ".join(counts) or "No added copper"


def artwork_by_arm(exports, roster, board, seed, study_name=None):
    """Use only signed gallery artifacts from the exact joint edit study."""
    gallery = exports / (study_name or ("edit-" + board)) / "gallery"
    attempts = [r for r in csv_rows(gallery / "attempts.csv")
                if int(r["seed"]) == seed and r["board"] == board]
    result = {}
    for arm, trial in roster.items():
        if trial["usable"] != "True" and arm != "human":
            continue
        attempt, = [r for r in attempts if r["arm"] == arm]
        check(attempt["chosen"] == "True" and attempt["artifact_sha"] == trial["artifact"]
              and attempt["strict"] == trial["strict"], "different plate")
        if arm != "human":
            check(attempt["strict"] == "True" and all(attempt[k] == "0" for k in
                  ("submitted_errors", "refill_errors", "submitted_opens", "refill_opens")),
                  "generated board missing native pass")
        path = gallery / "boards" / (trial["artifact"][:24] + ".svg")
        result[arm] = path.read_text(encoding="utf-8")
    check(len({re.search(r'viewBox="([^"]+)"', svg)[1] for svg in result.values()}) == 1,
          "different board extents")
    return result


class Sheet:
    def __init__(self, exports, rows, data, winners, board, seed, study_name=None):
        self.board, self.seed = board, seed
        self.recovery = study_name == "independent-recovery-edit-dimmer"
        self.title = TITLE[board] + (" recovery" if self.recovery else "") + "   /   " + str(seed)
        self.roster = {r["arm"]: r for r in rows if (r["board"], int(r["seed"])) == (board, seed)}
        check(set(self.roster) == {"human", *ARMS}, "incomplete roster")
        self.arts = artwork_by_arm(exports, self.roster, board, seed, study_name)
        self.winners = {(r["group"], r["axis"].partition("/")[0]): r for r in winners
                        if (r["board"], int(r["seed"])) == (board, seed)}
        check(len(self.winners) == len(POOLS) * 15, "missing winner tests")
        self.ranges = {}
        for arm in ARMS:
            group = subset(data, board, seed, "human", arm)
            for side, choice in (("before", "human"), ("after", arm)):
                item = self.roster[choice]
                for key, value in group.items():
                    check(value[side + "_artifact"] == item["artifact"]
                          and (not item["artifact"] or value[side + "_file"] == item["saved"]),
                          "measurement disagrees with board")
                    bounds = range_of(value, "shown_" + side)
                    check(self.ranges.setdefault((choice, key), bounds) == bounds, "unequal human data")
        self.format = {}
        for key, _ in AXES:
            spans = [self.ranges[a, key] for a in self.roster]
            factor, units = quantity(key, spans)
            self.format[key] = factor, units, range_precision(spans, factor)
        source, = read(HERE / "sources19.json")[board]["sources"]
        receiver, = source["victims"]
        self.probe = f"Charge probe    {source['net']} → {receiver}"
        gr = {r["after_paired_mm"] for r in data if (r["board"], int(r["seed"])) == (board, seed)
              and r["after_paired_mm"]}
        self.grids = " / ".join(next(iter(gr)).split()) + " mm" if len(gr) == 1 else "see data"

    def text(self, arm, key, precision=6):
        factor, units, digits = self.format[key]
        return interval_text(self.ranges[arm, key], factor, units, min(digits, precision))

    def preferred(self, group, axis="dc_W"):
        item = self.winners[group, axis]
        check(item["illustration"] in ("", *POOLS[group]), "wrong illustration group")
        return item["illustration"], item["display"]

    def leader(self, group, axis):
        item = self.winners[group, axis]
        if item["status"] == "separated":
            first, *others = item["leaders"].split()
            return short(first) + (" *" if others else "")
        return {"missing": "Held", "empty": "None", "unresolved": "Unresolved",
                "unopposed": "Unopposed"}[item["status"]]

    def human_note(self):
        row = self.roster["human"]
        if row["usable"] != "True":
            return reason(row) + " · context only"
        if row.get("changed_fill") == "True":
            return "Original fill · refill differs"
        return "Original fill · native pass" if row["strict"] == "True" else "Original fill · as saved only"

    def unavailable(self, arm):
        if arm in ARMS:
            family, = [p for p in PARENTS if arm in FAMILIES[p]]
            if self.roster[family].get("source_status") == "not assigned":
                return "Not assigned"
        return reason(self.roster[arm])


def hero(sheet):
    width, col = 2320, 568
    title = sheet.title + "   ·   Copper loss"
    body = [label(34, 59, title, 43, INK, True),
            label(35, 101, "Each menu shows its lowest separated drawing or a labelled example when the tests do not resolve one.", 24, MUTED),
            label(width - 35, 57, "Field grids    " + sheet.grids, 22, MUTED, True, True),
            label(width - 35, 99, sheet.probe, 21, MUTED, False, True)]
    items = (("Published original", "human", INK), ("Literal Astra retry", "Astra", COLORS["retry"]),
             ("Fit + R18 family" if sheet.recovery else "R18 menu", "R18", COLORS["hybrid"]),
             ("All options" if sheet.recovery else "R19 menu", "R19", COLORS["capacity2"]))
    seen = {}
    for i, (name, group, color) in enumerate(items):
        x = 27 + i * col
        arm, selection = sheet.preferred(group)
        if group == "human":
            arm = "human"
        body += [rect(x, 132, col - 8, 58, color), label(x + 16, 172, name, 30, "white", True),
                 rect(x, 193, col - 8, 498, "white")]
        if not arm:
            status = reason(sheet.roster["retry"]) if group == "Astra" else "No eligible layout"
            body.append(label(x + 20, 270, status, 25, MUTED, True))
            continue
        identity = sheet.roster[arm]["physical"]
        same = seen.setdefault(identity, i) if identity else i
        if same != i:
            body.append(label(x + col - 25, 169, f"Same as column {same + 1}", 19, "white", True, True))
        if group == "human":
            subtitle = sheet.human_note()
        elif group == "Astra":
            subtitle = ("Retry from the shared fit" if sheet.roster[arm].get("parent_file")
                        else "Second blank-board attempt")
        else:
            subtitle = display_name(arm) + "   ·   " + {"leader": "loss leader", "sole option": "only drawing",
                                                       "example": "example only"}[selection]
        body.append(label(x + 15, 230, subtitle, 22, color, True))
        body.append(artwork(sheet.arts[arm], i, x + 10, 252, col - 28, 422))
        for j, (key, desc) in enumerate(AXES):
            y = 699 + j * 47
            text = sheet.text(arm, key)
            body += [rect(x, y, col - 8, 44, "#d9eeeb" if not j else "white"),
                     label(x + 13, y + 30, desc, 21, INK, not j),
                     label(x + col - 22, y + 30, text, 21 if len(text) <= 22 else 18, INK, True, True)]
    note = ("This separate test starts with a recovered fit. The third column includes that fit, the R18 revision and its edits. All options adds the other eligible families."
            if sheet.recovery else
            "R18 includes the fit, the R18 revision and its two edits. R19 includes all four parents and their combined and balanced edits when eligible.")
    for j, line in enumerate((
        note,
        "Loss leaders require separation against every distinct rival in PEEC and four finite-volume checks. Examples follow a fixed order. No overall ranking.",
        "Intervals show the matched field grids for PEEC, a charge model and board heat. Sense and mutual inductance use magnitudes. Receiver C is clamped.",
        "Human uses the original saved fill. Copper faces appear in orange and cyan. Consult the full menu for all drawings and the other objective leaders.")):
        body.append(label(34, 1161 + 31*j, line, 21, MUTED))
    return canvas(width, 1288, title, body)

def full_menu(sheet):
    width, start, column = 2792, 524, 560
    title = sheet.title + "   ·   Every registered copper option"
    description = "Each column starts from one routed parent. The combined and balanced edits keep that parent's component positions."
    if sheet.recovery:
        description = "Separate recovery study. The fit used 0.17.1, followed by a fresh Astra retry and the 0.16.0 revision. The R17 revision was not assigned."
    elif sheet.board == "dimmer":
        description = "The fitter returned no draft. Astra retried from the blank board. Only that route supplied edits to this comparison."
    body = [label(32, 61, title, 44, INK, True),
            label(33, 105, description, 24, MUTED),
            label(width - 39, 60, "Field grids    " + sheet.grids, 22, MUTED, True, True),
            label(width - 39, 103, sheet.probe, 21, MUTED, False, True)]
    body += [rect(30, 139, start - 43, 53, INK), label(45, 175, "Published original", 27, "white", True),
             rect(30, 196, start - 43, 365, "white"),
             label(46, 228, sheet.human_note(), 21, MUTED, True),
             artwork(sheet.arts["human"], 31, 38, 251, start - 59, 299)]
    for n, (p, family) in enumerate(FAMILIES.items()):
        x = start + n * column
        body += [rect(x, 139, column - 11, 53, COLORS[p]),
                 label(x + 15, 175, display_name(p), 27, "white", True)]
        for j, arm in enumerate(family):
            y = 196 + 378 * j
            t = sheet.roster[arm]
            tag = ("Routed", "Combined", "Balanced")[j]
            body += [rect(x, y, column - 11, 366, "white"),
                     label(x + 15, y + 32, tag, 21, INK, True)]
            if arm not in sheet.arts:
                body.append(label(x + 18, y + 186, sheet.unavailable(arm), 24, MUTED))
                continue
            if t["alias"]:
                description = "Same as " + short(t["alias"])
            elif j:
                description = edit_counts(t)
            else:
                description = "Before copper edits"
            body += [label(x + column - 25, y + 31, description, 18, MUTED, False, True),
                     artwork(sheet.arts[arm], n * 3 + j, x + 9, y + 53, column - 29, 302)]
    body += [label(34, 619, "Recovery leaders" if sheet.recovery else "R19 leaders", 32, INK, True),
             label(34, 652, "Lowest separated option per metric", 22, MUTED)]
    for j, (key, title1) in enumerate(AXES):
        y = 674 + 55 * j
        text = sheet.leader("R19", key)
        led = sheet.winners["R19", key]["status"] == "separated"
        body += [rect(31, y, start - 44, 51, BRIGHT if led else "white"),
                 label(45, y + 34, title1, 22, INK),
                 label(start - 30, y + 34, text, 22, GREEN if led else MUTED, True, True)]
    for j, line in enumerate(("C = combined    ·    B = balanced", "* Same drawing under multiple labels",
                              "Human is a separate reference.")):
        body.append(label(34, 1207 + j * 37, line, 21, MUTED))
    step, left = 267, 353
    body.append(label(31, 1393, "Measured ranges", 29, INK, True))
    for j, (_, title2) in enumerate(AXES):
        body.append(label(left + step * (j + 1) - 12, 1392, title2, 22, INK, True, True))
    y = 1418
    for i, arm in enumerate(("human", *ARMS)):
        if i in (1, 4, 7, 10):
            y += 9
        parent = next((p for p in PARENTS if arm.startswith(p)), "human")
        body += [rect(30, y, left - 34, 47, COLORS.get(parent, INK)),
                 label(45, y + 32, display_name(arm), 23, "white", True)]
        if sheet.roster[arm]["usable"] != "True":
            body.append(label(left + 20, y + 31, sheet.unavailable(arm), 21, MUTED))
        else:
            for k, (axis, _) in enumerate(AXES):
                x = left + step * k
                winner = arm in sheet.winners["R19", axis]["leaders"].split()
                text = sheet.text(arm, axis, 5)
                size = 19 if len(text) < 21 else 16 if len(text) < 27 else 14
                body += [rect(x, y, step - 4, 47, BRIGHT if winner else "white"),
                         label(x + step - 14, y + 32, text, size, GREEN if winner else INK, winner, True)]
        y += 51
    y += 13
    for line in (
        "Green marks a drawing separated from every other distinct generated layout across all required checks. Equal copies share credit once. Each metric is evaluated separately.",
        "Loss, drop and sense also require four finite-volume checks. Displayed ranges use PEEC, a charge model and board heat. Rise check tests contact and deposition assumptions.",
        "Sense and copper mutual inductance use magnitudes. Receiver C is clamped. Held indicates incomplete evidence. Unresolved means no single layout separates from all rivals.",
        "Added widths, tracks, vias and pours come from the edit receipts. Refill controls the effective copper. Native checks may retain warnings. Compare the human fill as saved.",
    ):
        y += 32
        body.append(label(33, y, line, 22, MUTED))
    return canvas(width, y + 35, title, body)


def overview(sheets):
    title = "Copper choices across the four routed families"
    width, start, step = 2344, 464, 205
    body = [label(32, 60, title, 42, INK, True),
            label(33, 106, "The first row names a single separated leader. The second compares the best generated intervals with the original human design.", 24, MUTED)]
    y = 143
    for b in BOARDS:
        body.append(label(33, y + 32, TITLE[b], 31, DEEP, True))
        for j, (_, desc) in enumerate(AXES):
            body.append(label(start + (j + 1) * step - 10, y + 31, desc, 20, INK, True, True))
        y += 48
        for seed in SEEDS:
            sheet = sheets[b, seed]
            body += [rect(30, y, 133, 102, INK), label(52, y + 61, str(seed), 26, "white", True)]
            for n, desc in enumerate(("R19 leader", "R19 vs human")):
                body += [rect(168, y, start - 171, 49, "white"), label(185, y + 34, desc, 22, INK, True)]
                for j, (axis, _) in enumerate(AXES):
                    if n == 0:
                        text = sheet.leader("R19", axis)
                        win = sheet.winners["R19", axis]["status"] == "separated"
                        fill, ink = ("#d8e7ec", INK) if win else ("white", MUTED)
                    else:
                        sign = sheet.human_comparison[axis]
                        text = {"missing": "Held"}.get(sign, sign.capitalize())
                        fill, ink = {"lower": (BRIGHT, GREEN), "higher": ("#ffe8d9", "#893904"),
                                     "mixed": ("#fbf0c8", "#70470c")}.get(sign, ("white", MUTED))
                    x = start + j * step
                    body += [rect(x, y, step - 4, 49, fill), label(x + step - 12, y + 34, text, 21, ink, True, True)]
                y += 53
            y += 8
        y += 18
    for line in (
        "C = combined. B = balanced. An asterisk marks equivalent labels on one physical drawing. A leader must separate from every distinct generated rival on all required checks.",
        "R19 includes all eligible parents and edits. The comparator uses each method's lowest generated interval, which can come from different layouts. It uses the human fill as saved.",
        "On Dimmer only Astra’s second blank-board attempt supplied a parent. Mechanical checks held the Dimmer and Bridge originals, so both have no human pair.",
        "Mixed means the methods differ. Held means incomplete support. Unresolved means no unique leader. Rise check varies contact and heat deposition.",
    ):
        y += 32
        body.append(label(32, y, line, 21, MUTED))
    return canvas(width, y + 36, title, body)

def effects(roster, data, boards=BOARDS):
    """All three comparisons on each eligible routed parent, in assignment order."""
    title = "What changes when only the copper changes?"
    width, start, step = 2344, 620, 188
    routes = [(b, seed, arm) for b in boards for seed in SEEDS for arm in PARENTS]
    records = {(r["board"], int(r["seed"]), r["arm"]): r for r in roster}
    check(len(records) == len(roster) and all(key in records for key in routes), "incomplete parent list")
    used = [key for key in routes if records[key]["usable"] == "True"]
    families = len({(b, s) for b, s, _ in routes})
    body = [label(32, 60, title, 43, INK, True),
            label(33, 106, f"{len(used)} routes qualified in {len(routes)} parent slots across {families} starts. Each group keeps its parent's component placement. Read each row relative to the second named layout.", 23, MUTED)]
    palette = {"lower": (BRIGHT, GREEN), "higher": ("#ffe8d9", "#893904"), "mixed": ("#fbf0c8", "#70470c"),
               "missing": ("#e8edf3", "#496178")}
    y = 134
    for board in boards:
        cases = [(s, p) for b, s, p in used if b == board]
        body += [label(33, y + 34, TITLE[board], 31, DEEP, True),
                 label(343, y + 33, "Comparison", 20, INK, True)]
        for j, (_, text) in enumerate(AXES):
            body.append(label(start + (j + 1) * step - 10, y + 33, text, 20, INK, True, True))
        y += 50
        if not cases:
            body.append(label(35, y + 33, "No eligible routes", 22, MUTED))
            y += 52
        for seed, parent in cases:
            body += [rect(30, y, 294, 112, COLORS[parent]),
                     label(50, y + 46, display_name(parent), 24, "white", True),
                     label(50, y + 84, f"Seed {seed}", 21, "white")]
            c, a = parent + "combined", parent + "balanced"
            for old, new, name in ((parent, c, "Combined vs parent"), (parent, a, "Balanced vs parent"),
                                   (c, a, "Balanced vs combined")):
                tests = subset(data, board, seed, old, new)
                body += [rect(328, y, start - 332, 36, "white"), label(343, y + 26, name, 21, INK)]
                for j, (axis, _) in enumerate(AXES):
                    metric = tests[axis]
                    check(all(metric[side + "_artifact"] == records[board, seed, arm]["artifact"]
                              for side, arm in (("before", old), ("after", new))), "changed paired board")
                    sign = metric["independent"]
                    text = "Held" if sign == "missing" else sign.capitalize()
                    bg, fg = palette.get(sign, ("white", MUTED))
                    x = start + j * step
                    body += [rect(x, y, step - 4, 36, bg),
                             label(x + step - 12, y + 26, text, 20, fg, sign in ("lower", "higher"), True)]
                y += 38
            y += 8
        y += 16
    for line in (
        "Lower and higher require separated intervals across every required method at matching grids. Mixed includes a direction alongside overlap. Held marks incomplete support.",
        "Sense and copper mutual inductance use magnitudes. Receiver C is clamped. Rise check varies heat deposition and contact assumptions. Each metric is a separate comparison.",
        "Only Astra supplied a parent on Dimmer after a second attempt from the blank. The full menus list all unavailable slots. Two starts on one board share the same circuit.",
    ):
        y += 32
        body.append(label(32, y, line, 21, MUTED))
    return canvas(width, y + 36, title, body)


def highlights(data):
    """Count paired edits and retain unresolved directions in the denominator."""
    def summary(rows, outcome, caption):
        valid = [r for r in rows if r["independent"] != "no pair"]
        wins = sum(r["independent"] == outcome for r in valid)
        return f'<li><strong>{wins} / {len(valid)}</strong>{caption}</li>'

    own = [r for r in data if r["before"] in PARENTS and r["after"] in FAMILIES[r["before"]][1:]]
    return '<ul>' + "".join((
        summary((r for r in own if r["axis"] == "dc_W"), "lower",
                "edits lowered simulated copper loss against their own routed parent."),
        summary((r for r in data if r["axis"].startswith("victim_F/") and r["before"].endswith("combined")
                 and r["after"].endswith("balanced")), "lower",
                "balanced edits reduced receiver capacitance compared with the combined edit on the same route."),
        summary((r for r in own if r["board"] == "bridge" and r["axis"].startswith("sense_V/")), "higher",
                "Bridge edits increased the sensed voltage magnitude despite lower loss."),
    )) + '</ul>'


def index(data):
    blocks = []
    for board in BOARDS:
        cards = []
        for seed in SEEDS:
            name = f"{board}-{seed}"
            cards.append(f'<article><h3>Seed {seed}</h3><figure><a href="{name}-loss.svg">'
                         f'<img src="{name}-loss.png" loading="lazy" alt="{TITLE[board]}, {seed}. Four layouts for the loss comparison"></a>'
                         f'<figcaption>Loss comparison <a href="{name}-loss.svg">Vector</a> <a href="{name}-loss.png">PNG</a></figcaption></figure>'
                         f'<details><summary>All choices and ranges</summary><figure><a href="{name}.svg">'
                         f'<img src="{name}.png" loading="lazy" alt="Every registered option for {TITLE[board]}, {seed}"></a>'
                         f'<figcaption>All options <a href="{name}.svg">Vector</a> <a href="{name}.png">PNG</a></figcaption></figure></details></article>')
        blocks.append(f'<section><h2>{TITLE[board]}</h2><div>{"".join(cards)}</div></section>')
    return """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>R19 · Copper comparisons</title><style>
*{box-sizing:border-box}body{margin:auto;max-width:1540px;background:#edf3f3;color:#12323b;
font:18px/1.55 system-ui,sans-serif;padding:clamp(14px,3vw,44px)}a{color:#086443;font-weight:650;
text-underline-offset:4px}h1,h2,h3{line-height:1.12;margin:0 0 .55em}h1{font-size:clamp(32px,4vw,54px)}
h2{font-size:32px}p{max-width:82ch;margin:0 0 1em}nav{display:flex;gap:1.3em;flex-wrap:wrap;
margin:1.6em 0}section{padding:2em 0;border-top:1px solid #9bb2b3}img{display:block;width:100%;
height:auto}figure{margin:0;background:white}figcaption{padding:.8em 1em;font-weight:650}
figcaption a{margin-left:1em}div{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,520px),1fr));gap:20px}
small{font-size:15px;font-weight:650;color:#395962;display:block;margin-bottom:1em}
ul{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,300px),1fr));gap:14px;
padding:0;margin:1.25em 0;list-style:none}li{background:white;padding:18px 22px 22px;border-top:6px solid #146267}
li:last-child{border-color:#a45926}strong{display:block;font-size:36px;line-height:1.3;margin-bottom:.25em}
summary{padding:12px;color:#074e50;font-weight:700;cursor:pointer}details{background:#d9e9e6;margin-top:.8em}
</style><body><small>R19 &nbsp; / &nbsp; SAVED COPPER</small>
<h1>Which routed layouts benefit from more copper?</h1>
""" + highlights(data) + """
<p>Each starting draft supplies four possible parents. The fit, literal Astra retry, R17 revision and R18 revision each receive the same combined and balanced edit choices when eligible.
These paired alternatives share four circuits and two starts per circuit. The independent field checks compare saved layouts. The portable inspection order is evaluated separately.</p>
<p>On Dimmer both fits stopped before routing. The literal retries started from the blank board. The menus here exclude later recovery experiments.</p>
<p>For the original human layouts, PFET and Sensors use the saved fill. Refilling changed some copper. Dimmer and Bridge appear for context only because component bodies overlap under the mechanical check.</p>
<nav><a href="copper-trials.csv">Assignments</a><a href="copper-fields.csv">Measured intervals</a>
<a href="copper-leaders.csv">Individual leaders</a><a href="copper-menus.csv">Menu comparisons</a>
<a href="copper-matched.csv">Same edits across families</a></nav>
<figure><a href="copper-directions.svg"><img src="copper-directions.png"
alt="Lowest separated generated option and comparisons with the human original across all starts"></a>
<figcaption>All starts <a href="copper-directions.svg">Vector</a><a href="copper-directions.png">PNG</a></figcaption></figure>
<section><h2>Edits on the same placement</h2><p>Read down each group to compare both edits with the routed parent and then with each other.
For a comparison across families, the <a href="copper-matched.csv">same-role table</a> compares original routes, combined edits and balanced edits in separate rows. Each direction reads left compared with right.</p>
<figure><a href="copper-effects.svg"><img src="copper-effects.png" loading="lazy"
alt="Paired copper changes for each eligible parent, showing loss, voltage, current density, coupling and heat"></a>
<figcaption>All eligible parents <a href="copper-effects.svg">Vector</a><a href="copper-effects.png">PNG</a></figcaption></figure></section>
<p style="margin-top:1.25em">Select an image to zoom. Expand any menu below to see every drawing, including unavailable slots. Unresolved results retain a labelled example. The human reference uses the original saved fill.</p>
""" + "".join(blocks) + "</body></html>\n"


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("exports", type=Path)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    folder = args.folder
    rows = csv_rows(folder / "copper-trials.csv")
    data = csv_rows(folder / "copper-fields.csv")
    winners = csv_rows(folder / "copper-leaders.csv")
    menus = csv_rows(folder / "copper-menus.csv")
    sheets = {}
    for board in BOARDS:
        for seed in SEEDS:
            sheet = Sheet(args.exports, rows, data, winners, board, seed)
            sheet.human_comparison = {r["axis"].partition("/")[0]: r["independent"] for r in menus
                                      if (r["board"], int(r["seed"]), r["left"], r["right"]) ==
                                      (board, seed, "R19", "human")}
            check(len(sheet.human_comparison) == 15, "missing human tests")
            sheets[board, seed] = sheet
            paint(hero(sheet), folder / f"{board}-{seed}-loss.svg")
            paint(full_menu(sheet), folder / f"{board}-{seed}.svg")
    paint(overview(sheets), folder / "copper-directions.svg")
    paint(effects(rows, data), folder / "copper-effects.svg")
    (folder / "index.html").write_text(index(data), encoding="utf-8")


if __name__ == "__main__":
    main()
