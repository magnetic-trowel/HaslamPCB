# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline R21 galleries with independent ranges, all slots and clearly marked examples."""
from argparse import ArgumentParser
from pathlib import Path
import re

from copper_results21 import (ARMS, BOARDS, FAMILIES, HERE, PARENTS, POOLS, SEEDS,
                              check, read)
from copper_results import csv_rows
from copper_readback21 import observation, physical_pairs
from copper_visual17 import (AXES, MUTED, TEXT, artwork, canvas, interval_text, label,
                             paint, quantity, range_of, rect, subset)
from copper_visual18 import range_precision

ORIGIN = {"retry":"Astra", "capacity2":"Aided", "hybrid":"R20"}
TITLE = {"camera":"Camera", "edge":"Edge", "socket":"Socket", "video":"Video"}
COLORS = {"retry":"#7a5023", "capacity2":"#086862", "hybrid":"#355477"}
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
            return code + {"": "", "combined": " + C", "balanced": " + B", "guarded": " + G", "local": " + L"}[suffix]
    raise ValueError("unexpected arm")


def display_name(arm):
    if arm == "human":
        return "Published design"
    if arm == "retry":
        return "Astra retry"
    p, = [k for k in PARENTS if arm.startswith(k)]
    tag = {"": "revision", "combined": "+ combined", "balanced": "+ balanced", "guarded": "+ guarded", "local": "+ local"}[arm[len(p):]]
    return ORIGIN[p] + " " + tag


def reason(row):
    if row["usable"] == "True":
        return ""
    if row["scheduled"]=="anchor hold":
        return "Mounts moved · diagnostic"
    if row["arm"] == "human":
        return "Mechanical hold" if row.get("mechanical") == "False" else "Original held"
    if row.get("editor_hold") == "no editable loaded rail":
        if row.get("all_loads_locked") == "True":
            return "Locked loaded rails"
        return "No editable loaded rail"
    if "Unresolved projected charge" in row.get("editor_hold", ""):
        return "Charge unresolved"
    if "mechanical feasibility" in row.get("primary_hold",""):
        return "Mechanical hold"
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
        if any(v["scheduled"]=="anchor hold" for v in self.roster.values()):
            self.title += "   ·   displaced mounts excluded"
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
        self.empty=not any(self.roster[a]["usable"]=="True" for a in PARENTS)
        self.no_pair=not any(self.ranges[a,k] for a in ARMS for k,_ in AXES)
        self.format = {}
        for key, _ in AXES:
            spans = [self.ranges[a, key] for a in self.roster]
            factor, units = quantity(key, spans)
            self.format[key] = factor, units, range_precision(spans, factor)
        source, = read(HERE / "sources21.json")[board]["sources"]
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


def exclusion_sheet(sheet, *, matrix=False):
    """An empty slate is an exclusion ledger. Never show displaced hardware as a contender."""
    width=2150
    note=TITLE[sheet.board]+"   /   "+str(sheet.seed)
    title=note+("   ·   Fifteen assigned slots" if matrix else "   ·   Copper edits withheld")
    body=[label(36,62,title,42,INK,True),
          label(width-40,59,"0 ELIGIBLE REVISIONS   /   3 ASSIGNED",23,"#854b26",True,True)]
    if matrix:
        body.append(label(38,107,"The first column identifies the revision. Its four edit slots stay empty when the saved parent cannot enter the comparison.",24,MUTED))
        start,step=820,320
        body += [rect(34,148,width-68,55,INK),label(50,185,"Assigned family",24,"white",True),
                 label(384,185,"Revision",24,"white",True)]
        for j,caption in enumerate(("Combined","Balanced","Guarded","Local supply")):
            body.append(label(start+j*step+13,185,caption,24,"white",True))
        for i,p in enumerate(PARENTS):
            y=210+116*i
            row=sheet.roster[p]
            body += [rect(34,y,319,108,COLORS[p]),label(50,y+63,display_name(p),25,"white",True),
                     rect(362,y,448,108,"white"),label(382,y+43,sheet.unavailable(p),23,INK,True),
                     label(382,y+81,"File    "+row["saved"][:16] if row["saved"] else "No saved drawing",20,MUTED)]
            for j,suffix in enumerate(("combined","balanced","guarded","local")):
                item=sheet.roster[p+suffix]
                check(item["scheduled"]=="no draft" and not item["artifact"],"unexpected excluded edit")
                x=start+j*step
                body += [rect(x,y,step-7,108,"white"),label(x+13,y+63,"No eligible parent",22,MUTED)]
        body.append(label(36,619,"Each absence stays in the ledger. No replacement, copper trial or portable measurement was assigned to these slots.",22,MUTED))
        return canvas(width,662,title,body)
    body += [label(37,108,"No saved revision qualified for the copper comparison. The published drawing provides context only.",24,MUTED),
             rect(34,150,575,54,INK),label(53,186,"Published original",25,"white",True),
             rect(34,212,575,448,"white"),artwork(sheet.arts["human"],0,56,229,528,355),
             label(56,632,sheet.human_note(),22,INK,True)]
    for j,p in enumerate(PARENTS):
        y=150+175*j
        row=sheet.roster[p]
        if row["scheduled"]=="anchor hold":
            reason1="Mounting points moved"
            reason2="Excluded before editing.   "+row["moved_refs"].replace(" ",", ")
        elif row["source_status"]=="no measured fit loss":
            reason1="No measured loss on the starting route"
            reason2="The deterministic revision requires that measurement."
        elif row["source_status"]=="placement DRC":
            reason1="Placement failed the design-rule check"
            reason2="No routed drawing was available for editing."
        else:
            reason1=sheet.unavailable(p)
            reason2=row.get("primary_hold") or "No eligible saved drawing."
        body += [rect(638,y,344,159,COLORS[p]),label(657,y+91,display_name(p),27,"white",True),
                 rect(989,y,width-1025,159,"white"),label(1009,y+64,reason1,27,INK,True),
                 label(1009,y+113,reason2,22,MUTED)]
    body.append(label(37,721,"An excluded revision gets no copper edits, no portable recommendation and no numerical award.",23,MUTED))
    return canvas(width,766,title,body)


def hero(sheet):
    if sheet.empty:
        return exclusion_sheet(sheet)
    width, col = 2894, 568
    title = sheet.title + ("   ·   Primary comparison held" if sheet.no_pair else "   ·   Copper loss")
    body = [label(34, 59, title, 43, INK, True),
            label(35, 101, "No common field comparison. Saved drawings are examples only." if sheet.no_pair else "Each menu shows its lowest separated drawing or a labelled example when the tests do not resolve one.", 24, MUTED),
            label(width - 35, 57, "Field grids    " + sheet.grids, 22, MUTED, True, True),
            label(width - 35, 99, sheet.probe, 21, MUTED, False, True)]
    items = (("Published original","human",INK),("Literal Astra retry","Astra",COLORS["retry"]),
             ("Astra + edits","retry",COLORS["retry"]),("R20 + controls","R20",COLORS["hybrid"]),
             ("Aided + edits","R21",COLORS["capacity2"]))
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
            body.append(label(x + col - 25, 169, f"= col. {same + 1}", 19, "white", True, True))
        if group == "human":
            subtitle = sheet.human_note()
        elif group == "Astra":
            subtitle = "From shared fit" if sheet.roster[arm].get("parent_file") else "No shared starting route"
        else:
            subtitle = display_name(arm) + "   ·   " + {"leader": "loss leader", "sole option": "only drawing",
                                                       "example": "example only"}[selection]
        body.append(label(x + 15, 230, subtitle, 22, color, True))
        body.append(artwork(sheet.arts[arm], i, x + 10, 252, col - 28, 422))
        if sheet.no_pair:
            continue
        for j, (key, desc) in enumerate(AXES):
            y = 699 + j * 47
            text = sheet.text(arm, key)
            body += [rect(x, y, col - 8, 44, "#d9eeeb" if not j else "white"),
                     label(x + 13, y + 30, desc, 21, INK, not j),
                     label(x + col - 22, y + 30, text, 21 if len(text) <= 22 else 18, INK, True, True)]
    note = ("R20 includes the deterministic revision with three existing edits. Both Astra branches include those edits and a local supply option. "
            "Aided also receives the routed diagnosis from R21.")
    if sheet.no_pair:
        body += [label(34,745,note,22,MUTED),label(34,786,"The contact and field sensitivity panels use separate numerical supports. They do not change this result.",22,MUTED)]
        return canvas(width,831,title,body)
    for j, line in enumerate((
        note,
        "Loss leaders require separation against every distinct rival in PEEC and four finite-volume checks. Examples follow a fixed order. Each metric has its own comparison.",
        "Intervals show the matched field grids for PEEC, a charge model and board heat. Sense and mutual inductance use magnitudes. Receiver C is clamped.",
        "Human uses the original fill. The † symbol marks a range with incomplete cross-checks. No win is awarded. See the full menu for other objectives.")):
        body.append(label(34, 1161 + 31*j, line, 21, MUTED))
    return canvas(width, 1288, title, body)


def full_menu(sheet):
    if sheet.empty:
        return exclusion_sheet(sheet,matrix=True)
    width, start, column = 2792, 524, 745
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
            tag = ("Routed", "Combined", "Balanced", "Guarded", "Local supply")[j]
            body += [rect(x, y, column - 11, 366, "white"),
                     label(x + 15, y + 32, tag, 21, INK, True)]
            if arm not in sheet.arts:
                body.append(label(x + 18, y + 186, sheet.unavailable(arm), 24, MUTED))
                continue
            if t["alias"]:
                description = "Same as " + short(t["alias"])
            elif t.get("local_net"):
                description = f'{t["local_net"]} on {t["local_layer"]}   ·   {float(t["new_planar_mm2"]):.2f} mm² added'
            elif t.get("guard_profile") == "return-widths":
                description = "Return widths only   ·   charge withheld"
            elif j:
                description = edit_counts(t)
            else:
                description = "Before copper edits"
            body += [label(x + column - 25, y + 31, description, 18, MUTED, False, True),
                     artwork(sheet.arts[arm], n * 5 + j, x + 9, y + 53, column - 29, 302)]
    body += [label(34, 619, "Pooled leaders", 32, INK, True),
             label(34, 652, "Lowest separated option per metric", 22, MUTED)]
    for j, (key, title1) in enumerate(AXES):
        y = 674 + 55 * j
        text = sheet.leader("joint", key)
        led = sheet.winners["joint", key]["status"] == "separated"
        body += [rect(31, y, start - 44, 51, BRIGHT if led else "white"),
                 label(45, y + 34, title1, 22, INK),
                 label(start - 30, y + 34, text, 22, GREEN if led else MUTED, True, True)]
    for j, line in enumerate(("C = combined    ·    B = balanced", "G = guarded    ·    L = local supply", "* One drawing under several labels",
                              "Human is a separate reference.", "An empty proposal stays empty.", "A held forecast earns no credit.",
                              "The figures use saved copper.")):
        body.append(label(34, 1207 + j * 37, line, 21, MUTED))
    if sheet.no_pair:
        body.append(label(34,2146,"The primary comparison lacks a common field pair. See the separate sensitivity checks for supported DC results.",24,MUTED))
        return canvas(width,2190,title,body)
    step, left = 267, 353
    body.append(label(31, 2149, "Measured ranges", 29, INK, True))
    for j, (_, title2) in enumerate(AXES):
        body.append(label(left + step * (j + 1) - 12, 2148, title2, 22, INK, True, True))
    y = 2174
    for i, arm in enumerate(("human", *ARMS)):
        if i in (1, 6, 11):
            y += 9
        parent = next((p for p in PARENTS if arm.startswith(p)), "human")
        body += [rect(30, y, left - 34, 47, COLORS.get(parent, INK)),
                 label(45, y + 32, display_name(arm), 23, "white", True)]
        if sheet.roster[arm]["usable"] != "True":
            body.append(label(left + 20, y + 31, sheet.unavailable(arm), 21, MUTED))
        else:
            for k, (axis, _) in enumerate(AXES):
                x = left + step * k
                winner = arm in sheet.winners["joint", axis]["leaders"].split()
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
    title = "Copper choices across three routed families"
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
            for n, desc in enumerate(("Pooled leader", "Pool vs human")):
                body += [rect(168, y, start - 171, 49, "white"), label(185, y + 34, desc, 22, INK, True)]
                for j, (axis, _) in enumerate(AXES):
                    if n == 0:
                        text = sheet.leader("joint", axis)
                        win = sheet.winners["joint", axis]["status"] == "separated"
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
        "C = combined. B = balanced. G = guarded. L = local. An asterisk marks one layout under several labels. A leader must beat all distinct generated rivals on every required check.",
        "The pool includes all eligible parents and edits. The comparator uses each method's lowest generated interval, which can come from different layouts. It uses the human fill as saved.",
        "No pair means at least one side lacks a qualified drawing. Unopposed means just one distinct drawing qualified. Different seeds share the same circuit.",
        "Mixed means the methods differ. Held means incomplete support. Unresolved means no unique leader. Rise check varies contact and heat deposition.",
    ):
        y += 32
        body.append(label(32, y, line, 21, MUTED))
    return canvas(width, y + 36, title, body)


def effects(roster, data, boards=BOARDS, *, siblings=False):
    """All eligible comparisons on each eligible routed parent, in assignment order."""
    title = "How does a local supply pour compare with each control?" if siblings else "What changed after adding copper?"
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
            body += [rect(30, y, 294, 112 if siblings else 150, COLORS[parent]),
                     label(50, y + 46, name, 24, "white", True),
                     label(50, y + 84, f"Seed {seed}", 21, "white")]
            c, a, g, l = FAMILIES[parent][1:]
            pairs = (((c,l,"Local vs combined"), (a,l,"Local vs balanced"), (g,l,"Local vs guarded"))
                     if siblings else ((parent,c,"Combined vs parent"), (parent,a,"Balanced vs parent"),
                                       (parent,g,"Guarded vs parent"), (parent,l,"Local vs parent")))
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



def opportunities(menus):
    """Keep equal sibling budgets and legacy controls separate from pooling."""
    title="Matched revisions and pooled opportunities"
    width,start,step=2360,618,190
    comparisons=(("R21_raw","Astra","Aided vs literal"),
                 ("R21","retry","Aided vs Astra, four edits each"),
                 ("R21","hybrid","Aided vs R20, four edits each"),
                 ("R21","R20","Aided vs R20 with prior edits"),
                 ("R21","human","Aided vs human"),
                 ("joint","joint_prior_edits","Pool with vs without local"),
                 ("joint","human","Pool vs human"))
    rows={(r["board"],int(r["seed"]),r["left"],r["right"],r["axis"].partition("/")[0]):r for r in menus}
    body=[label(32,60,title,43,INK,True),
          label(33,105,"Read the first family against the second. The counts give distinct layouts on each side and shared layouts.",24,MUTED)]
    y=145
    palette={"lower":(BRIGHT,GREEN),"higher":("#ffe8d9","#893904"),"mixed":("#fbf0c8","#70470c")}
    for b in BOARDS:
        for seed in SEEDS:
            body += [label(33,y+34,TITLE[b]+"   /   "+str(seed),28,INK,True),
                     label(start-15,y+33,"L · R · Shared",19,MUTED,True,True)]
            for j,(_,desc) in enumerate(AXES):
                body.append(label(start+(j+1)*step-12,y+34,desc,20,INK,True,True))
            y+=51
            for left,right,caption in comparisons:
                key=rows[b,seed,left,right,"dc_W"]
                count=" · ".join(key[k] for k in ("left_distinct","right_distinct","shared"))
                body += [rect(30,y,start-34,39,"white"),label(43,y+28,caption,21,INK),
                         label(start-16,y+27,count,20,MUTED,True,True)]
                for j,(axis,_) in enumerate(AXES):
                    sign=rows[b,seed,left,right,axis]["independent"]
                    color,ink=palette.get(sign,("white",MUTED))
                    text="Held" if sign=="missing" else sign.capitalize()
                    x=start+j*step
                    body += [rect(x,y,step-4,39,color),label(x+step-12,y+27,text,21,ink,sign in palette,True)]
                y+=42
            y+=16
    for line in (
        "Aided and Astra are two literal revisions. R20 is a deterministic revision. Existing edits are combined, balanced and guarded. Local adds an internal supply pour.",
        "Each method compares the lowest interval on each side. Different layouts can set those limits. Sole drawings, overlaps and incomplete checks receive no single-layout award.",
        "The pool adds options. Its advantage over a subset shows extra opportunity. It does not measure what a user would pick in advance.",
        "The first row compares unedited revisions. The next two keep edit budgets equal. The human drawing is repeated for context on the same circuit.",
    ):
        y+=32
        body.append(label(32,y,line,21,MUTED))
    return canvas(width,y+38,title,body)


def refined_hero(sheet, loss, individual, groups, *, contact_only=False):
    """Illustrate the contact-refined diagnostic without changing the primary roster."""
    def selected(row):
        return row["board"]==sheet.board and int(row["seed"])==sheet.seed
    rows={r["arm"]:r for r in loss if selected(r)}
    options={r["group"]:r for r in individual if selected(r)}
    pairs={(r["left"],r["right"]):r for r in groups if selected(r)}
    eligible=[r for r in rows.values() if r["arm"]!="human" and r["eligible"]=="True"]
    if not any(r.get("contact_mm") and (contact_only or r["status"]=="complete") for r in eligible):
        return None
    specs=(("Original","human",INK),("Astra + edits","retry",COLORS["retry"]),
           ("R20 + controls","R20",COLORS["hybrid"]),("Aided + edits","R21",COLORS["capacity2"]),
           ("All revisions","joint",DEEP))
    width,step=2720,532
    title=sheet.title+("    ·    Finite-volume sensitivity" if contact_only else "    ·    Contact sensitivity")
    scopes={r["scope"] for r in eligible}
    status=("Automatic layouts only. No common field support for a human comparison." if "all" in scopes else
            "The human comparison requires the same two field grids and contact grids.")
    if contact_only:
        status="FV only. This screen cannot establish a field-confirmed winner."
    body=[label(36,58,title,43,INK,True),
          label(width-35,55,"SUPPLEMENTAL    /    PRIMARY RESULTS UNCHANGED",25,"#814624",True,True),
          label(37,104,"DC loss in µW. The finite-volume check uses a finer coarse pitch. "+status,25,MUTED)]
    levels=(("peec","Field"),("land","Land"),("wall","Wall"),
            ("overlay_land","Grid-rounded land"),("overlay_wall","Grid-rounded wall"))
    if contact_only:
        levels=levels[1:]
    seen={}
    for j,(caption,group,color) in enumerate(specs):
        x=32+step*j
        q=options[group]
        arm=q["illustration"] if group!="human" else "human"
        body+=[rect(x,146,step-7,53,color),label(x+15,182,caption,29,"white",True),
               rect(x,203,step-7,753,"white")]
        if not arm:
            body.append(label(x+19,286,"No eligible drawing",23,MUTED,True))
            continue
        item=rows[arm]
        check(item["job"]==sheet.roster[arm]["job"] and item["saved"]==sheet.roster[arm]["saved"],
              "different comparison sheet")
        first=seen.setdefault(item["physical"],j)
        if first!=j:
            body.append(label(x+step-18,180,f"= col. {first+1}",19,"white",True,True))
        note=display_name(arm)
        if group!="human":
            note+="   ·   "+{"example":"example only","leader":"separated","sole option":"sole option"}[q["display"]]
        body.append(label(x+16,241,note,22,color,True))
        body.append(artwork(sheet.arts[arm],j,x+12,263,step-31,382))
        for i,(tag,name) in enumerate(levels):
            y=666+i*47
            bounds=[item.get(tag+s) for s in ("_low_uW","_high_uW")]
            val="Held" if not all(bounds) else f"{float(bounds[0]):.6g} to {float(bounds[1]):.6g}"
            body+=[rect(x,y,step-7,43,"#e3eeed" if not i else "#f3f8f8"),
                   label(x+14,y+30,name,20,INK,not i),
                   label(x+step-20,y+30,val,20 if len(val)<23 else 17,INK,True,True)]
        stamp=(f'Field {item["paired_mm"]}   ·   FV {item["contact_mm"]} mm'
               if item["status"]=="complete" else "Incomplete support")
        if contact_only:
            stamp=f'FV pitches    {item["contact_mm"]} mm' if item.get("contact_mm") else "Incomplete support"
            body.append(label(x+14,884,"No PEEC test in this comparison",19,MUTED))
        body.append(label(x+14,932,stamp,19,MUTED))
    banners=(("R21","retry","Aided vs literal with four edits each"),("R21","R20","Aided vs previous release"),
             ("joint","human","Pooled vs original"))
    for j,(left,right,text) in enumerate(banners):
        x=32+888*j
        row=pairs[left,right]
        sign=row["same_drawing"]
        tag={"missing":"Held","no pair":"No pair","varies by method":"Method-dependent"}.get(sign,sign.capitalize())
        ink=GREEN if sign=="lower" else "#944619" if sign=="higher" else INK
        body+=[rect(x,975,875,61,"white"),label(x+15,1014,text,22,INK,True),
               label(x+856,1015,tag,23,ink,True,True)]
    for i,line in enumerate((
        "Only the finite-volume coarse grid changes. The fine samples are reused. A nanometre overlay and a finished-wall via model test contact sensitivity.",
        "A separated drawing beats every rival in its menu on every displayed check. Where no drawing separates, the fixed example carries no award.",
        "A direction below the drawings requires one drawing to clear every opposing drawing on the shown methods. A pooled minimum alone cannot do that.",
        "The illustrated drawings are retrospective examples. A held portable screen makes no selection. The original saved fill remains the human reference.",
    )):
        body.append(label(36,1083+i*32,line,21,MUTED))
    return canvas(width,1214,title,body)


def dc_effects(trials, primary, refined, contact):
    """Do not let a missing field confirmation look like a filled primary cell."""
    title="How much did each edit change copper loss?"
    width=2496
    body=[label(37,62,title,44,INK,True),
          label(38,110,"Each row compares a saved drawing with the same routed parent. A negative range saves power. Every percentage uses the starting loss for that method.",23,MUTED)]
    chosen=[r for r in trials if r["arm"] in PARENTS and r["usable"]=="True"]
    start,step=745,425
    x0=411
    y=148
    body+=[rect(30,y,width-60,56,DEEP),label(48,y+38,"Routed revision",25,"white",True),
           label(x0+15,y+38,"Comparison",25,"white",True)]
    for j,name in enumerate(("Combined","Balanced","Guarded","Local supply")):
        body.append(label(start+(j+1)*step-18,y+38,name,25,"white",True,True))
    y+=64
    def keys(rows):
        return {(r["board"],r["seed"],r["before"],r["after"]):r for r in rows
                if r.get("axis","dc_W")=="dc_W"}
    source=[("Primary",keys(primary)),("Field + refined FV",keys(refined)),("Refined FV only",keys(contact))]
    for item in chosen:
        b,s,a=item["board"],item["seed"],item["arm"]
        body+=[rect(30,y,x0-34,145,"white"),label(45,y+47,TITLE[b]+"   /   "+s,26,INK,True),
               label(45,y+99,display_name(a),25,COLORS[a],True)]
        for idx,(method,lookup) in enumerate(source):
            body+=[rect(x0,y,start-x0-5,45,"white"),
                   label(x0+15,y+31,method,22,INK if not idx else MUTED,not idx)]
            for j,suffix in enumerate(("combined","balanced","guarded","local")):
                x=start+step*j
                value=lookup[b,s,a,a+suffix]
                sign=value["independent" if not idx else "supplemental"]
                ink,paper=MUTED,"white"
                if value["dc_change_pct_low"]:
                    low,high=(float(value["dc_change_pct_"+side]) for side in ("low","high"))
                    result=f"{low:+.3g} to {high:+.3g} %"
                    if sign=="lower": ink,paper=GREEN,BRIGHT
                    elif sign=="higher": ink,paper="#913e0b","#ffe8d9"
                    else: result=sign.capitalize()+"    "+result
                else:
                    result={"missing":"Held","no pair":"No pair","same":"Same copper"}.get(sign,sign.capitalize())
                body+=[rect(x,y,step-5,45,paper),
                       label(x+step-16,y+31,result,18 if len(result)>31 else 22,ink,sign in {"lower","higher"},True)]
            y+=50
        y+=13
    for text in (
        f"{len(chosen)} of {len(PARENTS)*len(BOARDS)*len(SEEDS)} assigned revisions reached editing. A held parent does not receive a replacement. See the full matrix for exclusions.",
        "The primary comparison retains its original meshes and support rules. Both lower rows are supplemental. FV denotes the independent finite-volume model.",
        "Field + refined FV requires the same PEEC grids and every contact check. Refined FV only uses the four contact variants alone, without field confirmation.",
        "Green or orange requires separated intervals on every included check. Mixed indicates disagreement or partial overlap. A held result has no direction.",
    ):
        y+=34
        body.append(label(35,y,text,22,MUTED))
    return canvas(width,y+43,title,body)


def return_plate(data, trials):
    """One row per model family. Preserve unsupported primary contacts."""
    width=2376
    title="What did the ground return cost?"
    body=[
        label(38,65,title,44,INK,True),
        label(39,110,"Local supply pour minus its own routed parent. Each interval shows a loss change in µW. Green decreases and orange increases exclude zero.",24,MUTED)]
    chosen=[r for r in trials if r["arm"].endswith("local") and r["usable"]=="True"]
    groups=(("Field","primary","peec"),("FV","primary",None),("FV refined","refined",None))
    titles=("Supply","GND","Other loaded rails","Total","GND offset")
    y=146
    start,step=618,341
    body+=[rect(32,y,width-64,50,DEEP),label(50,y+34,"Start and revision",23,"white",True),
           label(427,y+34,"Method",23,"white",True)]
    for j,caption in enumerate(titles):
        body.append(label(start+(j+1)*step-12,y+34,caption,23,"white",True,True))
    y+=58
    for item in chosen:
        name=item["board"],item["seed"],item["parent"]
        g=[r for r in data if (r["board"],r["seed"],r["family"])==name]
        check(len(g)==9,"incomplete rail register")
        body+=[rect(32,y,375,145,"white"),
               label(48,y+37,TITLE[name[0]]+"   /   "+name[1],26,INK,True),
               label(48,y+78,display_name(name[2]),24,COLORS[name[2]],True),
               label(48,y+118,item["local_net"]+"   ·   "+item["local_layer"],22,MUTED)]
        for tag,role,m in groups:
            rows=[r for r in g if r["study"]==role and (r["method"]=="peec")==bool(m)]
            usable=sum(r["status"]=="complete" for r in rows)
            body += [rect(413,y,198,45,"white"),
                     label(425,y+30,tag+(f"   {usable}/4" if not m else ""),20,INK,True)]
            for j,k in enumerate(("supply","return","other","total","offset")):
                x=start+step*j
                color,ink="white",MUTED
                if usable!=len(rows):
                    text="Held"
                elif k=="offset" and not all(r.get("offset_pct_low") for r in rows):
                    text="No clear saving"
                else:
                    a,b=("offset_pct_low","offset_pct_high") if k=="offset" else (k+"_low_uW",k+"_high_uW")
                    lo,hi=min(float(r[a]) for r in rows),max(float(r[b]) for r in rows)
                    text=f"{lo:+.4g} to {hi:+.4g}"+(" %" if k=="offset" else "")
                    if k!="offset":
                        if hi<0:
                            color,ink=BRIGHT,GREEN
                        elif lo>0:
                            color,ink="#ffe8d9","#863808"
                body += [rect(x,y,step-5,45,color),label(x+step-15,y+30,text,18 if len(text)>22 else 21,ink,k=="total",True)]
            y+=50
        y+=12
    excluded=sum(r["arm"].endswith("local") for r in trials)-len(chosen)
    for line in (
        f"{len(chosen)} eligible interventions from {len(chosen)+excluded} assigned. Held or unavailable parents never receive substituted edits. Each intervention adds one internal pour.",
        "Field uses the two shared PEEC meshes. FV combines four finite-volume contact and overlay variants. Refined FV replaces only the coarse mesh and remains supplemental.",
        "A complete method shows the widest change across its checks. Overlap with zero leaves the direction open. See the tables for each grid, phase and individual net.",
        "GND offset divides the matched increase in GND loss by the matched supply saving. It is shown only when the supply loss ranges separate on every variant in that row.",
        "The total includes all loaded nets. The endpoints of the component ranges can occur at different pitches, so adding their endpoints can overstate the total range.",
    ):
        y+=34
        body.append(label(34,y,line,21,MUTED))
    return canvas(width,y+45,title,body)


def targeted_socket(sheet, records):
    """The smaller preselected Socket groups share PEEC grids with the original."""
    from copper_targeted21 import GROUPS
    data = [r for r in records if r["board"] == "socket" and int(r["seed"]) == sheet.seed
            and r["scope"] == "paired"]
    check(data and len(set(r["study"] for r in data)) == 1, "unknown supplemental study")
    study = data[0]["study"]
    _, _, _, roles = GROUPS[study, str(sheet.seed)]
    lookup = {(r["before"],r["after"],r["axis"].partition("/")[0]):r for r in data}
    pitch = " / ".join(data[0]["peec_mm"].split())
    grid = " / ".join(data[0]["fv_mm"].split())
    step = 540 if len(roles) > 3 else 658
    width = 60 + len(roles)*step
    title = f"Socket    /    {sheet.seed}    ·    Matched subsets"
    body = [label(32,57,title,40,INK,True),
            label(width-34,55,"SUPPLEMENTAL    /    COMBINED EDITS ONLY",23,"#814624",True,True),
            label(33,102,f"Field grids    {pitch} mm      ·      Refined finite-volume grids    {grid} mm      ·      " + sheet.probe,23,MUTED)]
    specs = (("dc_W","peec","Field loss    µW"),("dc_W","land","FV land    µW"),
             ("dc_W","wall","FV wall    µW"),("max_drop_V","peec","Peak drop    µV"),
             ("sense_V","peec","Sense    µV"),("loop_H","peec","Loop    nH"),
             ("copper_mutual_H","peec","Mutual    pH"),("victim_F","panel","Receiver    fF"),
             ("thermal_rise_K","steady","Board rise    K"),
             ("heat_sensitivity","area","Area check    K"))
    for i, arm in enumerate(roles):
        parent = arm.removesuffix("combined")
        x = 32 + i*step
        ink = COLORS.get(parent, INK)
        origin = arm == "human"
        side = "before" if origin else "after"
        peer = roles[1] if origin else arm
        dc = lookup["human",peer,"dc_W"]
        status = dc["supplemental"]
        background = BRIGHT if status == "lower" else "#f9e7db" if status == "higher" else "#eef2f3"
        if origin:
            background = "#e0ebef"
        sign = {"mixed":"Mixed","missing":"Held"}.get(status,status.capitalize())
        note = "Original fill   ·   reference" if origin else sign + " DC loss vs original"
        check(dc[side+"_job"] == sheet.roster[arm]["job"] and dc[side+"_file"] == sheet.roster[arm]["saved"],
              "different targeted drawing")
        body += [rect(x,134,step-7,53,ink), label(x+16,171,display_name(arm),28,"white",True),
                 rect(x,190,step-7,431,"white"), label(x+16,225,dc[side+"_job"][:18],20,MUTED),
                 artwork(sheet.arts[arm],i,x+12,249,step-31,356),
                 rect(x,626,step-7,53,background),label(x+16,662,note,23,INK,True)]
        for j,(axis,model,name) in enumerate(specs):
            record = lookup["human",peer,axis]
            lo, hi = (record.get(model + "_" + side + "_" + k) for k in ("low", "high"))
            scale = 1000 if axis == "victim_F" else 1
            value = f"{float(lo)*scale:.5g} to {float(hi)*scale:.5g}" if lo and hi else "Held"
            y = 685 + 46*j
            body += [rect(x,y,step-7,43,"white" if j%2 else "#edf4f4"),
                     label(x+15,y+29,name,21,INK,j==0),
                     label(x+step-20,y+29,value,21 if len(value)<23 else 18,INK,True,True)]
        note = "Published design" if origin else "Starting revision"
        if arm != parent:
            effect = lookup[parent,arm,"dc_W"]
            if effect["change_pct_low"]:
                lo, hi = (float(effect["change_pct_"+k]) for k in ("low","high"))
                note = f"vs revision    {lo:+.3g} to {hi:+.3g} %"
            else:
                note = "vs revision    " + effect["supplemental"]
        body += [rect(x,1152,step-7,59,ink),label(x+16,1191,note,23,"white",True)]
    for i,line in enumerate((
        "The final row gives the change in DC loss against the same routed parent. Direction requires separation on each field and contact check.",
        "The original, each starting revision and its combined edit share these grids. Only this subset has those comparisons. Other options keep their holds.",
        "Drop, sense and inductance show field results. Receiver capacitance uses the panel model. The area check changes the thermal contact assumption.",
        "The human reference uses the original fill. A limited comparison cannot resolve the full menu. No result here replaces the primary grade.",
    )):
        body.append(label(34,1255+31*i,line,20,MUTED))
    return canvas(width,1389,title,body)


def socket_roles(loss, pairs):
    """Compare unchanged roles across revisions, without combining the four FV tests."""
    from copper_roles21 import ROLES
    values={(int(r["seed"]),r["arm"]):r for r in loss if r["board"]=="socket"}
    votes={(int(r["seed"]),r["before"],r["after"]):r["supplemental"]
           for r in pairs if r["board"]=="socket"}
    title="Socket    /    Same edits on three routed revisions"
    width=2552
    body=[label(33,59,title,43,INK,True),
          label(width-34,56,"SUPPLEMENTAL    /    FINITE VOLUME ONLY",24,"#814624",True,True),
          label(34,104,"Copper loss in µW. The upper line uses via lands, the lower uses the plated walls. Every role starts from its own unedited revision.",23,MUTED)]
    def direction(seed,a,b):
        if (seed,b,a) in votes:
            return votes[seed,b,a]
        result=votes[seed,a,b]
        return {"higher":"lower","lower":"higher"}.get(result,result)
    def interval(row,model):
        nums=(float(row[model+"_"+s+"_uW"]) for s in ("low","high"))
        return " to ".join(f"{n:.2f}" for n in nums)
    x=(33,377,807,1237,1667,2097,2523)
    y=142
    for s in SEEDS:
        ref=values[s,"human"]
        check(ref["eligible"]=="True" and ref["source"]=="as saved" and ref["contact_mm"],
              "unavailable Socket reference")
        support={ (r["contact_mm"],r["phases"],r["load_sha256"]) for (seed,_),r in values.items() if seed==s}
        check(len(support)==1 and len([k for k in values if k[0]==s])==16, "unequal contact sensitivity")
        note=f'Original fill     Land   {interval(ref,"land")}     ·     Wall   {interval(ref,"wall")}    µW'
        body += [label(34,y+29,"Start    "+str(s),28,INK,True),label(385,y+29,note,22,MUTED,True),
                 label(width-33,y+29,"FV pitches   "+" / ".join(ref["contact_mm"].split())+" mm",21,MUTED,True,True)]
        y+=49
        for j,h in enumerate(("Edit","Astra retry","Aided retry","R20 revision","Aided vs Astra","Aided vs R20")):
            color=COLORS[PARENTS[j-1]] if j in (1,2,3) else DEEP
            body.extend([rect(x[j],y,x[j+1]-x[j]-5,50,color),label(x[j]+14,y+34,h,23,"white",True)])
        y+=55
        for suffix,caption in zip(("",*ROLES),("No edit","Combined","Balanced","Guarded","Local supply"),strict=True):
            roles=[p+suffix for p in PARENTS]
            body.extend([rect(x[0],y,x[1]-x[0]-5,73,"white"),
                         label(x[0]+14,y+45,caption,23,INK,True)])
            for j,a in enumerate(roles,1):
                v=values[s,a]
                leader=all(direction(s,a,b)=="lower" for b in roles if a!=b)
                ink,paper=(GREEN,BRIGHT) if leader else (INK,"white")
                body.append(rect(x[j],y,x[j+1]-x[j]-5,73,paper))
                for idx,model in enumerate(("land","wall")):
                    yy=y+28+31*idx
                    body.extend([label(x[j]+14,yy,model.title(),20,MUTED),
                                 label(x[j+1]-23,yy,interval(v,model),22,ink,leader,True)])
            for j,b in enumerate((roles[0],roles[2]),4):
                verdict=direction(s,roles[1],b)
                ink={"lower":GREEN,"higher":"#964617"}.get(verdict,MUTED)
                body.extend([rect(x[j],y,x[j+1]-x[j]-5,73,"white"),
                             label(x[j]+14,y+45,verdict.capitalize(),24,ink,True)])
            y+=78
        y+=27
    for i,line in enumerate((
        "Green shading requires the lowest separated interval within that row under each contact rule and both one-nanometre overlays. The same role is compared in each column.",
        "The local option on the R20 revision is an equal-budget R21 experiment. The prior R20 release retains only the three earlier options. The human reference repeats across starts.",
        "No common field grids support all these layouts. The combined-only panels have separate, narrower field comparisons. No full-menu decision follows from this diagnostic.",
    )):
        body.append(label(34,y+23+33*i,line,21,MUTED))
    return canvas(width,y+126,title,body)


def matched_effects(records):
    """Show all edits versus their direct parent on uniform support within each panel."""
    lookup = {(r["board"],r["seed"],r["before"],r["after"],r["axis"].partition("/")[0]):r
              for r in records if r["study"].startswith("edit-")}
    width=2496
    title="How did copper edits affect the other probes?"
    body=[label(35,57,title,43,INK,True),
          label(width-35,55,"SUPPLEMENTAL    /    MATCHED SUPPORT",24,"#814624",True,True),
          label(35,103,"Each edit is compared with its own routed revision. Lower and higher describe the named quantity. Mixed means the methods disagree.",23,MUTED)]
    styles={"lower":(BRIGHT,GREEN,"Lower"),"higher":("#fee6d8","#964617","Higher"),
            "overlap":("#f0f3f5",MUTED,"Overlap"),"mixed":("#f3eeda","#7b6122","Mixed"),
            "missing":("#efecf1","#655a6b","Held"),"same":("#f0f3f5",MUTED,"Same")}
    columns=(("dc_W","DC loss"),("max_drop_V","Peak drop"),("sense_V","Sense"),
             ("loop_H","Loop L"),("copper_mutual_H","Mutual L"),("concentration_A_mm2","Crowding"),
             ("victim_F","Receiver C"),("heat_sensitivity","Area heat"))
    def block(board, starts, x, y, w, axes):
        first=408
        step=(w-first)/len(axes)
        body.extend([rect(x,y,w,46,DEEP),label(x+13,y+32,"Revision    /    edit",22,"white",True)])
        for j,(_,caption) in enumerate(axes):
            body.append(label(x+first+step*j+12,y+32,caption,21,"white",True))
        y+=51
        for seed,arm in starts:
            for i,(suffix,name) in enumerate((("combined","Combined"),("balanced","Balanced"),
                                               ("guarded","Guarded"),("local","Local supply"))):
                body.extend([rect(x,y,first-5,43,"white"),label(x+12,y+30,str(seed)+"   "+ORIGIN[arm],21,COLORS[arm],True),
                             label(x+first-17,y+30,name,21,INK,not i or i==3,True)])
                for j,(axis,_) in enumerate(axes):
                    record=lookup[board,str(seed),arm,arm+suffix,axis]
                    paper,ink,text=styles[record["supplemental"]]
                    if axis=="dc_W" and record["change_pct_low"] and record["supplemental"] in {"lower","higher"}:
                        low,high=(float(record["change_pct_"+s]) for s in ("low","high"))
                        text=f"{low:+.3g} to {high:+.3g} %"
                    left=x+first+j*step
                    body.extend([rect(left,y,step-4,43,paper),label(left+12,y+30,text,19 if len(text)>11 else 21,ink,True)])
                y+=47
            y+=10
        return y
    body.append(label(35,164,"Video     /     Field model and four FV checks for DC quantities     ·     Automated layouts only",26,DEEP,True))
    y=block("video",[(41843,"hybrid"),(79357,"retry"),(79357,"hybrid")],32,185,width-64,columns)
    for i,s in enumerate(SEEDS):
        x=32+i*1226
        body.append(label(x+3,y+44,"Socket     /     "+str(s)+"     ·     Four FV checks only",26,DEEP,True))
        bottom=block("socket",[(s,p) for p in PARENTS],x,y+66,1206,columns[:3])
    for j,line in enumerate((
        "DC loss changes span every included method. A signed percentage requires nonoverlapping ranges on each method. FV denotes the independent finite-volume checks.",
        "Video uses two common field grids for automated layouts. Charge requires both panel and coverage tests. Area heat compares board rise under a separate contact assumption.",
        "Socket has no common field grids for all edits. Its rows compare DC quantities only. A separate subset tests some combined edits against the human design.",
        "No row changes the primary comparisons. The direction of one metric alone does not establish the preferred design.",
    )):
        body.append(label(35,bottom+34+j*32,line,21,MUTED))
    return canvas(width,bottom+164,title,body)


def index(folder):
    def view(stem,caption):
        return (f'<a class="view" href="{stem}.png"><img loading="lazy" src="{stem}.png" alt="{caption}">'
                f'<span>{caption}</span></a>')
    cards="".join(view(stem,caption) for stem,caption in
                  (("copper-dc","Loss changes and supplemental support"),
                   ("copper-returns","Supply, ground and total loss changes"),
                   ("copper-probes","Other probes on matched support"),
                   ("copper-socket-roles","Socket revisions under equal edits"),
                   ("copper-directions","Primary comparisons and human reference"),
                   ("copper-opportunities","Equal budgets and legacy comparisons"),
                   ("copper-effects","Each edit against the same parent"),
                   ("copper-trades","Local supply against each control")))
    panels=[]
    for b in BOARDS:
        panels.append(f'<h2>{TITLE[b]}</h2><div class="grid">')
        for seed in SEEDS:
            for suffix,phrase in (("-loss","Loss comparison"),("","All fifteen slots")):
                panels.append(view(f"{b}-{seed}"+suffix,f"{phrase} · {seed}"))
        panels.append("</div>")
        extra=sorted(folder.glob(b+"-*-refined-loss.png"))
        if extra:
            panels.append('<h3>Supplemental contact sensitivity</h3><div class="grid">'+
                          "".join(view(f.stem,"Refined loss · "+f.stem.split("-")[1]) for f in extra)+"</div>")
        fv=sorted(folder.glob(b+"-*-contact-only.png"))
        if fv:
            panels.append('<h3>Finite-volume tests only</h3><div class="grid">'+
                          "".join(view(f.stem,"FV only · "+f.stem.split("-")[1]) for f in fv)+"</div>")
        views=sorted(folder.glob(b+"-*-combined-pair.png"))
        if views:
            panels.append('<h3>Matched field subsets</h3><div class="grid">'+
                          "".join(view(f.stem,"Combined edits · "+f.stem.split("-")[1]) for f in views)+"</div>")
        maps=sorted(folder.glob(b+"-*-layers.png"))
        if maps:
            panels.append('<div class="grid">'+"".join(view(f.stem,f.stem.replace("-"," ")) for f in maps)+"</div>")
    files="".join(f'<a href="{f.name}">{f.name}</a> ' for f in sorted(folder.glob("*.csv")))
    return """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>R21 copper review</title><style>
body{background:#f3f6f6;color:#193440;font:17px/1.55 system-ui;margin:32px auto;max-width:1300px;padding:0 20px}
h1{font-size:2.5rem;letter-spacing:-.04em;line-height:1.1}h2{margin-top:2.1rem}p{max-width:940px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(455px,100%),1fr));gap:18px}
.view{display:flex;flex-direction:column;justify-content:space-between;background:white;padding:12px;text-decoration:none;border:1px solid #d2e1e1}
.view img{width:100%;height:330px;object-fit:contain}.view span{padding:10px 8px 2px;font-weight:650}
a{color:#005d61}a:hover{color:#994615}small{font-weight:700;letter-spacing:.08em}nav a{display:inline-block;margin:6px 16px 6px 0}
</style><body><small>R21 &nbsp; / &nbsp; SAVED COPPER</small>
<h1>What changed after routing?</h1>
<p>Four circuits, two starts each. Each routed revision receives the same four edit requests when eligible.
Astra retries use the ordinary feedback. Aided retries also receive a physical diagnosis. R20 is the deterministic revision.
The human original is a shared reference across both starts. Layouts with displaced mounting hardware are diagnostics only and earn no credit.</p>
<p>Open an image for full detail. The pooled minimum shows the opportunity across all branches.
A single layout leads only if every required method separates it from every distinct rival. The
decision tables record the earlier portable screens. A held screen makes no selection.</p>
<div class="grid">"""+cards+"""</div>
<h2>Saved layouts</h2>
<p>The loss comparison distinguishes the literal retry, each Astra branch with all edits and the R20 branch with its three prior edits.
The full matrix includes the fourth edit on R20 as an equal-budget control. The layer views show the actual saved supply and return changes.
Each missing or failed option retains its slot.</p>"""+"".join(panels)+"""<h2>Evidence</h2>
<p>Ranges are numerical sensitivities at the prescribed probes. No circuit performance, manufacturing or safety approval follows from these tests.</p>
<nav>"""+files+"""</nav></body></html>"""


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
    refined = [csv_rows(folder / ("copper-refined-"+key+".csv")) for key in ("loss","leaders","menus")]
    contacts = [refined[0]] + [csv_rows(folder / ("copper-contact-only-"+key+".csv")) for key in ("leaders","menus")]
    matched = csv_rows(folder / "copper-targeted.csv")
    sheets = {}
    for board in BOARDS:
        for seed in SEEDS:
            sheet = Sheet(args.exports, rows, data, winners, board, seed)
            sheet.human_comparison = {r["axis"].partition("/")[0]: r["independent"] for r in menus
                                      if (r["board"], int(r["seed"]), r["left"], r["right"]) ==
                                      (board, seed, "joint", "human")}
            check(len(sheet.human_comparison) == 15, "missing human tests")
            sheets[board, seed] = sheet
            paint(hero(sheet), folder / f"{board}-{seed}-loss.svg")
            paint(full_menu(sheet), folder / f"{board}-{seed}.svg")
            if board == "socket":
                paint(targeted_socket(sheet, matched), folder / f"{board}-{seed}-combined-pair.svg")
            view = refined_hero(sheet,*refined)
            if view:
                paint(view, folder / f"{board}-{seed}-refined-loss.svg")
            fv = refined_hero(sheet,*contacts,contact_only=True)
            if fv:
                paint(fv, folder / f"{board}-{seed}-contact-only.svg")
    paint(socket_roles(refined[0],csv_rows(folder / "copper-contact-only-pairs.csv")),
          folder / "copper-socket-roles.svg")
    paint(matched_effects(matched), folder / "copper-probes.svg")
    paint(overview(sheets), folder / "copper-directions.svg")
    paint(opportunities(menus), folder / "copper-opportunities.svg")
    paint(effects(rows, data), folder / "copper-effects.svg")
    paint(effects(rows, data, siblings=True), folder / "copper-trades.svg")
    paint(dc_effects(rows, data, csv_rows(folder / "copper-refined-pairs.csv"),
                     csv_rows(folder / "copper-contact-only-pairs.csv")), folder / "copper-dc.svg")
    paint(return_plate(csv_rows(folder / "copper-returns.csv"), rows), folder / "copper-returns.svg")
    (folder / "index.html").write_text(index(folder), encoding="utf-8")


if __name__ == "__main__":
    main()
