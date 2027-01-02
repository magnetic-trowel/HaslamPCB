# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline R20 galleries with independent ranges, all slots and clearly marked examples."""
from argparse import ArgumentParser
from pathlib import Path
import re

from copper_results20 import (ARMS, BOARDS, FAMILIES, HERE, PARENTS, POOLS, SEEDS,
                              check, read)
from copper_results import csv_rows
from copper_readback20 import observation, physical_pairs
from copper_visual17 import (AXES, MUTED, TEXT, artwork, canvas, interval_text, label,
                             paint, quantity, range_of, rect, subset)
from copper_visual18 import range_precision

ORIGIN = {"fit": "Fit", "retry": "Astra", "hybrid": "R19", "capacity2": "R20"}
TITLE = {"atten": "Attenuator", "balancer": "Balancer", "indicators": "Indicators",
         "modem": "Modem", "radio": "Radio"}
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
            return code + {"": "", "combined": " + C", "balanced": " + B", "guarded": " + G"}[suffix]
    raise ValueError("unexpected arm")


def display_name(arm):
    if arm == "human":
        return "Published design"
    if arm == "fit":
        return "Original fit"
    if arm == "retry":
        return "Astra retry"
    p, = [k for k in PARENTS if arm.startswith(k)]
    tag = {"": "revision", "combined": "+ combined", "balanced": "+ balanced", "guarded": "+ guarded"}[arm[len(p):]]
    return ORIGIN[p] + " " + tag


def reason(row):
    if row["usable"] == "True":
        return ""
    if row["arm"] == "human":
        return "Mechanical hold" if row.get("mechanical") == "False" else "Original held"
    if row.get("editor_hold") == "no editable loaded rail":
        if row.get("all_loads_locked") == "True":
            return "Locked loaded rails"
        return "No editable loaded rail"
    if "Unresolved projected charge" in row.get("editor_hold", ""):
        return "Charge unresolved"
    if "geometric pad disconnection" in row.get("primary_hold", ""):
        return "Disconnected pad"
    if "submitted parts" in row.get("primary_hold", ""):
        return "Part identity hold"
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
        self.title = TITLE[board] + "   /   " + str(seed)
        self.roster = {r["arm"]: r for r in rows if (r["board"], int(r["seed"])) == (board, seed)}
        check(set(self.roster) == {"human", *ARMS}, "incomplete roster")
        self.arts = artwork_by_arm(exports, self.roster, board, seed, study_name)
        self.winners = {(r["group"], r["axis"].partition("/")[0]): r for r in winners
                        if (r["board"], int(r["seed"])) == (board, seed)}
        check(len(self.winners) == len(POOLS) * 15, "missing winner tests")
        self.ranges, self.partial = {}, set()
        for arm in ARMS:
            group = subset(data, board, seed, "human", arm)
            for side, choice in (("before", "human"), ("after", arm)):
                item = self.roster[choice]
                for key, value in group.items():
                    check(value[side + "_artifact"] == item["artifact"]
                          and (not item["artifact"] or value[side + "_file"] == item["saved"]),
                          "measurement disagrees with board")
                    bounds = range_of(value, "shown_" + side)
                    if bounds is not None and observation(value, side, item, key) is None:
                        self.partial.add((choice, key))
                    check(self.ranges.setdefault((choice, key), bounds) == bounds, "unequal human data")
        self.format = {}
        for key, _ in AXES:
            spans = [self.ranges[a, key] for a in self.roster]
            factor, units = quantity(key, spans)
            self.format[key] = factor, units, range_precision(spans, factor)
        source, = read(HERE / "sources20.json")[board]["sources"]
        receiver, = source["victims"]
        self.probe = f"Charge probe    {source['net']} → {receiver}"
        gr = {r[k] for r in data if (r["board"], int(r["seed"])) == (board, seed)
              for k in ("before_paired_mm", "after_paired_mm") if r[k]}
        self.grids = " / ".join(next(iter(gr)).split()) + " mm" if len(gr) == 1 else "see data"

    def text(self, arm, key, precision=6):
        factor, units, digits = self.format[key]
        shown = interval_text(self.ranges[arm, key], factor, units, min(digits, precision))
        return shown + (" †" if (arm, key) in self.partial else "")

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
        if self.winners["human", "dc_W"]["status"] == "missing":
            return "Original fill · DC comparison held"
        if row.get("changed_fill") == "True":
            return "Original fill · refill differs"
        return "Original fill · native pass" if row["strict"] == "True" else "Original fill · as saved only"

    def unavailable(self, arm):
        if arm in ARMS:
            family, = [p for p in PARENTS if arm in FAMILIES[p]]
            if self.roster[family].get("all_loads_locked") == "True":
                return "Locked loaded rails"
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
             ("R19 menu", "R19", COLORS["hybrid"]), ("R20 menu", "R20", COLORS["capacity2"]))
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
            subtitle = ("Retry from an open fit" if "geometric pad disconnection" in sheet.roster["fit"].get("primary_hold", "")
                        else "Retry from the shared fit" if sheet.roster[arm].get("parent_file")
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
    note = ("R19 includes the fit, Astra retry, R19 revision and their combined and balanced edits. "
            "R20 adds the R20 revision family and guarded edits.")
    for j, line in enumerate((
        note,
        "Loss leaders require separation against every distinct rival in PEEC and four finite-volume checks. Examples follow a fixed order. No overall ranking.",
        "Intervals show the matched field grids for PEEC, a charge model and board heat. Sense and mutual inductance use magnitudes. Receiver C is clamped.",
        "Human uses the original fill. The † symbol marks a range with incomplete cross-checks. No win is awarded. See the full menu for other objectives.")):
        body.append(label(34, 1161 + 31*j, line, 21, MUTED))
    return canvas(width, 1288, title, body)

def full_menu(sheet):
    width, start, column = 2792, 524, 560
    title = sheet.title + "   ·   Every registered copper option"
    description = "Each column keeps its parent’s component positions. Unavailable routes and unsupported proposals keep their original slots."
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
            tag = ("Routed", "Combined", "Balanced", "Guarded")[j]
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
                     artwork(sheet.arts[arm], n * 4 + j, x + 9, y + 53, column - 29, 302)]
    body += [label(34, 619, "R20 leaders", 32, INK, True),
             label(34, 652, "Lowest separated option per metric", 22, MUTED)]
    for j, (key, title1) in enumerate(AXES):
        y = 674 + 55 * j
        text = sheet.leader("R20", key)
        led = sheet.winners["R20", key]["status"] == "separated"
        body += [rect(31, y, start - 44, 51, BRIGHT if led else "white"),
                 label(45, y + 34, title1, 22, INK),
                 label(start - 30, y + 34, text, 22, GREEN if led else MUTED, True, True)]
    for j, line in enumerate(("C = combined    ·    B = balanced", "G = guarded", "* One drawing under several labels",
                              "Human is a separate reference.", "An empty proposal stays empty.", "Guarded edits use projected charge.",
                              "The figures use saved copper.")):
        body.append(label(34, 1207 + j * 37, line, 21, MUTED))
    step, left = 267, 353
    body.append(label(31, 1771, "Measured ranges", 29, INK, True))
    for j, (_, title2) in enumerate(AXES):
        body.append(label(left + step * (j + 1) - 12, 1770, title2, 22, INK, True, True))
    y = 1796
    for i, arm in enumerate(("human", *ARMS)):
        if i in (1, 5, 9, 13):
            y += 9
        parent = next((p for p in PARENTS if arm.startswith(p)), "human")
        body += [rect(30, y, left - 34, 47, COLORS.get(parent, INK)),
                 label(45, y + 32, display_name(arm), 23, "white", True)]
        if sheet.roster[arm]["usable"] != "True":
            body.append(label(left + 20, y + 31, sheet.unavailable(arm), 21, MUTED))
        else:
            for k, (axis, _) in enumerate(AXES):
                x = left + step * k
                winner = arm in sheet.winners["R20", axis]["leaders"].split()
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
        "A † marks incomplete cross-checks, so the displayed interval earns no win. Refill controls effective copper. Compare the human design as saved. Warnings can remain.",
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
            for n, desc in enumerate(("R20 leader", "R20 vs human")):
                body += [rect(168, y, start - 171, 49, "white"), label(185, y + 34, desc, 22, INK, True)]
                for j, (axis, _) in enumerate(AXES):
                    if n == 0:
                        text = sheet.leader("R20", axis)
                        win = sheet.winners["R20", axis]["status"] == "separated"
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
        "C = combined. B = balanced. G = guarded. An asterisk marks one layout under several labels. A leader must beat all distinct generated rivals on every required check.",
        "R20 includes all eligible parents and edits. The comparator uses each method's lowest generated interval, which can come from different layouts. It uses the human fill as saved.",
        "No pair means at least one side lacks a qualified drawing. Unopposed means just one distinct drawing qualified. Different seeds share the same circuit.",
        "Mixed means the methods differ. Held means incomplete support. Unresolved means no unique leader. Rise check varies contact and heat deposition.",
    ):
        y += 32
        body.append(label(32, y, line, 21, MUTED))
    return canvas(width, y + 36, title, body)

def opportunities(menus, boards=BOARDS):
    """Compare retrospective opportunities and show the amount of physical overlap."""
    title = "Where did a larger menu change the result?"
    width, start, step = 2400, 670, 188
    rows = (("R19", "R19 menu"), ("R20_prior_edits", "R20 without guarded edits"),
            ("R19_guarded", "R19 with guarded edits"), ("Astra", "Literal Astra retry"),
            ("retry", "Astra retry and its edits"), ("human", "Human original"))
    body = [label(32, 60, title, 42, INK, True),
            label(33, 106, "Compare the full R20 menu with each row. Counts give distinct R20 layouts, distinct comparator layouts and layouts shared by both.", 24, MUTED)]
    y = 139
    palette = {"lower": (BRIGHT, GREEN), "higher": ("#ffe8d9", "#893904"), "mixed": ("#fbf0c8", "#70470c"),
               "missing": ("#e8edf3", "#496178")}
    tests = {(r["board"], int(r["seed"]), r["right"], r["axis"].partition("/")[0]): r for r in menus
             if r["left"] == "R20" and r["board"] in boards}
    for b in boards:
        body += [label(33, y + 32, TITLE[b], 29, DEEP, True),
                 label(254, y + 32, "R20 against", 20, INK, True),
                 label(start - 14, y + 31, "Counts", 20, INK, True, True)]
        for j, (_, desc) in enumerate(AXES):
            body.append(label(start + (j + 1) * step - 10, y + 31, desc, 20, INK, True, True))
        y += 49
        for seed in SEEDS:
            body += [rect(30, y, 149, 41 * len(rows) - 3, INK),
                     label(53, y + 114, "Seed", 21, "white"), label(53, y + 150, str(seed), 26, "white", True)]
            for group, desc in rows:
                data = [tests[b, seed, group, key] for key, _ in AXES]
                sets = {tuple(int(v[k]) for k in ("left_distinct", "right_distinct", "shared")) for v in data}
                (n, m, overlap), = sets
                check(0 <= overlap <= min(n, m), "invalid shared drawings")
                counts = f"{n} / {m} / {overlap}"
                body += [rect(184, y, start - 188, 38, "white"), label(201, y + 27, desc, 20, INK),
                         label(start - 14, y + 27, counts, 19, INK, True, True)]
                for j, metric in enumerate(data):
                    vote = metric["independent"]
                    text = {"missing": "Held", "same": "Same set"}.get(vote, vote.capitalize())
                    bg, fg = palette.get(vote, ("white", MUTED))
                    x = start + j * step
                    body += [rect(x, y, step - 4, 38, bg),
                             label(x + step - 12, y + 27, text, 20, fg, vote in ("lower", "higher"), True)]
                y += 41
            y += 10
        y += 6
    for line in (
        "All generated comparators here are subsets of R20. A larger search can only improve or retain the minimum on common support. The separate human original can win.",
        "Each method uses its own best supported range. Lower or higher requires full agreement. Different layouts may supply those minima. These are retrospective opportunities.",
        "No pair means an empty side. Held marks incomplete physics. Mixed marks disagreement. Same set means identical physical menus. Two starts share each circuit.",
    ):
        y += 32
        body.append(label(32, y, line, 21, MUTED))
    return canvas(width, y + 36, title, body)


def effects(roster, data, boards=BOARDS, *, siblings=False):
    """All three comparisons on each eligible routed parent, in assignment order."""
    title = "Which edit works better on each routed parent?" if siblings else "What changed after adding copper?"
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
            alias = records[board, seed, parent].get("alias")
            name = display_name(parent) + (" *" if alias else "")
            body += [rect(30, y, 294, 112, COLORS[parent]),
                     label(50, y + 46, name, 24, "white", True),
                     label(50, y + 84, f"Seed {seed}", 21, "white")]
            c, a, g = FAMILIES[parent][1:]
            pairs = (((c, a, "Balanced vs combined"), (c, g, "Guarded vs combined"), (a, g, "Guarded vs balanced"))
                     if siblings else ((parent, c, "Combined vs parent"), (parent, a, "Balanced vs parent"),
                                       (parent, g, "Guarded vs parent")))
            for old, new, name in pairs:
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
        "No pair means at least one alternative failed to qualify. An asterisk marks an alias of a previous parent. Summary counts use each physical pair once per start.",
    ):
        y += 32
        body.append(label(32, y, line, 21, MUTED))
    return canvas(width, y + 36, title, body)


def highlights(data):
    """Count paired edits and retain unresolved directions in the denominator."""
    def summary(rows, outcome, caption, unavailable):
        valid = physical_pairs(rows)
        if not valid:
            return f'<li><strong>No pairs</strong>{unavailable}</li>'
        wins = sum(r["independent"] == outcome for r in valid)
        return f'<li><strong>{wins} / {len(valid)}</strong>{caption}</li>'

    own = [r for r in data if r["before"] in PARENTS and r["after"] in FAMILIES[r["before"]][1:]]
    return '<ul>' + "".join((
        summary((r for r in own if r["axis"] == "dc_W"), "lower",
                "edits lowered simulated copper loss against their own routed parent.",
                "No saved edit qualified against its own routed parent."),
        summary((r for r in data if r["axis"].startswith("victim_F/") and r["before"].endswith("combined")
                 and r["after"].endswith("guarded")), "lower",
                "guarded edits lowered receiver capacitance compared with the combined edit on the same route.",
                "No guarded and combined edits qualified together on one route."),
        summary((r for r in own if r["axis"].startswith("victim_F/") and r["after"].endswith("guarded")), "higher",
                "guarded edits increased receiver capacitance relative to their original route.",
                "No guarded edit qualified for a comparison with its original route."),
    )) + '</ul>'


def index(data, folder=None):
    blocks = []
    for board in BOARDS:
        cards = []
        for seed in SEEDS:
            name = f"{board}-{seed}"
            changes = ""
            if folder is not None:
                for family in PARENTS:
                    image = f"{name}-{family}-growth"
                    if (folder / f"{image}.svg").is_file():
                        check((folder / f"{image}.png").is_file(), "missing copper map")
                        changes += (f'<details><summary>Where did the copper change on {display_name(family)}?</summary>'
                                    f'<figure><a href="{image}.svg"><img src="{image}.png" loading="lazy" '
                                    f'alt="All layers of {TITLE[board]} {seed} with added and removed copper"></a>'
                                    f'<figcaption>Changes by layer <a href="{image}.svg">Vector</a> '
                                    f'<a href="{image}.png">PNG</a> <a href="copper-area.csv">Areas</a></figcaption>'
                                    f'</figure></details>')
            cards.append(f'<article><h3>Seed {seed}</h3><figure><a href="{name}-loss.svg">'
                         f'<img src="{name}-loss.png" loading="lazy" alt="{TITLE[board]}, {seed}. Four layouts for the loss comparison"></a>'
                         f'<figcaption>Loss comparison <a href="{name}-loss.svg">Vector</a> <a href="{name}-loss.png">PNG</a></figcaption></figure>'
                         f'<details><summary>All choices and ranges</summary><figure><a href="{name}.svg">'
                         f'<img src="{name}.png" loading="lazy" alt="Every registered option for {TITLE[board]}, {seed}"></a>'
                         f'<figcaption>All options <a href="{name}.svg">Vector</a> <a href="{name}.png">PNG</a></figcaption></figure></details>{changes}</article>')
        blocks.append(f'<section><h2>{TITLE[board]}</h2><div>{"".join(cards)}</div></section>')
    return """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>R20 · Copper comparisons</title><style>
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
</style><body><small>R20 &nbsp; / &nbsp; SAVED COPPER</small>
<h1>Which routed layouts benefit from more copper?</h1>
""" + highlights(data) + """
<p>Each of five circuits has two starts. The fit, literal Astra retry, R19 revision and R20 revision receive the same combined, balanced and guarded edit requests when eligible.
The counts use each physical pair once per start, including uncertain and held physics among qualified pairs. Missing layouts stay in the assignment tables. The five fits with an open connection provided saved geometry for the retry. The two numerical revisions needed a measured loss and skipped those starts.</p>
<p>Combined can add copper paths, vias and pours. Balanced weighs widening against exposure. Guarded limits growth near the declared receiver and screens the projected change in clamped charge.
The independent solver checks the actual saved layouts. A dagger (†) marks a displayed interval that lacks one or more required cross-checks.
The results here are retrospective. The portable inspection order is evaluated separately.</p>
<p>The R19 menu includes fit, Astra retry and R19 revision families with combined and balanced edits. R20 adds a revision family and guarded edits to each family.
A larger menu creates more chances to find a low interval. Compare matched roles to isolate the effect of changing the routed parent.</p>
<nav><a href="copper-trials.csv">Assignments</a><a href="copper-fields.csv">Measured intervals</a>
<a href="copper-leaders.csv">Individual leaders</a><a href="copper-menus.csv">Menu comparisons</a>
<a href="copper-matched.csv">Same edits across families</a><a href="copper-parity.csv">R19 edit parity</a>
<a href="copper-checks.csv">Native checks</a></nav>
<p>The native table separates active warnings, excluded warnings and disabled rules at each stage.
The project rules permit warnings, including copper edge clearance on Attenuator. Radio disables that check.
All designs still need engineering review before fabrication.</p>
<figure><a href="copper-directions.svg"><img src="copper-directions.png"
alt="Lowest separated generated option and comparisons with the human original across all starts"></a>
<figcaption>All starts <a href="copper-directions.svg">Vector</a><a href="copper-directions.png">PNG</a></figcaption></figure>
<section><h2>What did each extra option add?</h2>
<p>Compare the full menu against R19, the literal Astra retry, that retry with its edits and the human design. Two additional rows remove either the new revision family or the new guarded edit. Lower requires separation in every required method. Different layouts can supply each method’s best interval.</p>
<figure><a href="copper-opportunities.svg"><img src="copper-opportunities.png" loading="lazy"
alt="Full menu comparisons against nested menus and the published human design"></a>
<figcaption>Menu comparisons <a href="copper-opportunities.svg">Vector</a><a href="copper-opportunities.png">PNG</a></figcaption></figure></section>
<section><h2>Edits on the same placement</h2><p>Read down each group to compare all three edits with the routed parent. The next chart compares the edits with one another.
For a comparison across families, the <a href="copper-matched.csv">same-role table</a> compares original routes, combined, balanced and guarded edits in separate rows. Each direction reads left compared with right.</p>
<figure><a href="copper-effects.svg"><img src="copper-effects.png" loading="lazy"
alt="Paired copper changes for each eligible parent, showing loss, voltage, current density, coupling and heat"></a>
<figcaption>All eligible parents <a href="copper-effects.svg">Vector</a><a href="copper-effects.png">PNG</a></figcaption></figure>
<figure><a href="copper-trades.svg"><img src="copper-trades.png" loading="lazy"
alt="Differences between paired edits on each qualified parent"></a>
<figcaption>Between edits <a href="copper-trades.svg">Vector</a><a href="copper-trades.png">PNG</a></figcaption></figure></section>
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
                                      (board, seed, "R20", "human")}
            check(len(sheet.human_comparison) == 15, "missing human tests")
            sheets[board, seed] = sheet
            paint(hero(sheet), folder / f"{board}-{seed}-loss.svg")
            paint(full_menu(sheet), folder / f"{board}-{seed}.svg")
    paint(overview(sheets), folder / "copper-directions.svg")
    paint(opportunities(menus), folder / "copper-opportunities.svg")
    paint(effects(rows, data), folder / "copper-effects.svg")
    paint(effects(rows, data, siblings=True), folder / "copper-trades.svg")
    (folder / "index.html").write_text(index(data, folder), encoding="utf-8")


if __name__ == "__main__":
    main()
