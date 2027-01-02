# SPDX-License-Identifier: GPL-3.0-or-later
"""Separate, post-freeze width-only trials. Keep unchanged primary refusals and exact grids."""
from argparse import ArgumentParser
from collections import Counter
from math import ceil, floor
from pathlib import Path

from copper20 import BOARDS, PARENTS, PLAN, SEEDS, WHEELS, bundle, check, read, stamp
from copper_results20 import assessments, cohort, key, ledger, native_checks, write
from copper_readback20 import physical_pairs
from copper_return20 import GENERATOR, audit, branch, intended, setup, slate
from copper_visual20 import AXES, BRIGHT, COLORS, DEEP, GREEN, INK, MUTED, TITLE, canvas, display_name, label, paint, rect

REGISTRATIONS = {"indicators": "c0962bcbc6b4c9a83e3b162e4366639c40c148a02caef7532b3797e39d2376a2"}


def supplementary(root, board, slots):
    rows, offers, token = slate(root, board)
    folder = root / "copper/return"
    registration = folder / (board + ".registration.json")
    study = "independent-return-edit-" + board
    manifest = folder / (board + ".json")
    check(stamp(registration) == REGISTRATIONS[board] and read(manifest) == offers
          and read(registration) == dict(board=board, rows=rows, wheels=WHEELS, return_wheel=GENERATOR,
                                         primary_registration_sha256=token, fieldplan_sha256=PLAN,
                                         manifest_sha256=stamp(manifest)), "changed supplementary controls")
    seats = read(root / "clean" / study / "manifest.json")["rows"]
    assignments = {key(row): row for row in rows}
    for item in offers:
        seat, = [r for r in seats if key(r) == key(item)]
        job = seat["job"]
        check(seat["lock"]["files"] == bundle(Path(item["file"])), "changed submitted control")
        slots[key(item)] = dict(job=job, board_sha256=item["sha256"],
                                native_sha256=stamp(root / "clean" / study / job / "native.json"))
    refs = cohort(root, board, assignments, offers, slots, study_name=study)
    return assignments, refs


def other_metal(before, after, returns):
    """Measure refill changes even on nets without any requested operation."""
    from haslam_review.review.dc import Snapshot
    import shapely as sh
    from collections import defaultdict
    def surfaces(path):
        by_net = defaultdict(list)
        snap = Snapshot(path)
        for layer, patterns in snap._shapes.items():
            for net, metal, _ in patterns:
                if net not in returns:
                    by_net[layer, net].append(metal)
        return by_net

    a, b = surfaces(before), surfaces(after)
    return sum(sh.union_all(a[k]).symmetric_difference(sh.union_all(b[k])).area
               for k in set(a) | set(b))


def attempts(root, board, original):
    for seed in SEEDS:
        for arm in PARENTS:
            guarded = original[seed, arm + "guarded"]
            parent = original[seed, arm]
            row = dict(board=board, seed=seed, family=arm, primary=guarded["status"],
                       previous_hold=guarded.get("guard_hold"), parent=parent.get("sha256"),
                       sensitivity="not attempted", child=None, reference=None, resized=None,
                       refusal=None, assignment=None, forecast=None, invalid_sign=None, other_metal_mm2=None)
            if intended(guarded):
                work = branch(root, board, seed, arm)
                src = root / "copper/jobs" / f"{board}-{seed}" / arm
                input_slots = read(src / "selected.json")
                result = read(work / "selected.json")
                call = read(work / "direct.run.json")
                output = read(work / "direct.json")
                check(result["previous_sha256"] == stamp(src / "selected.json")
                      and result["previous_hold"] == guarded["guard_hold"]
                      and result["parent_sha256"] == output["parent_sha256"] == parent["sha256"]
                      and call["binding"]["wheel"] == GENERATOR and call["output"] == stamp(work / "direct.json")
                      and all(stamp(src / n) == stamp(work / n) for n in
                              ("board.kicad_pcb", "loads.json", "checks.json", "charge.json")), "wrong inputs")
                row.update(assignment=stamp(work / "selected.json"), sensitivity=result["status"],
                           child=result.get("sha256"), refusal=result.get("guard_hold") or
                           " ".join(result.get("native_holds", ())))
                if (work / "batch/batch.json").exists():
                    info = audit(work, parent, input_slots)
                    check(read(work / "repeat/batch.json") == output == read(work / "replay.json"),
                          "different dry replay")
                    if info:
                        trial, = [r for r in output["trials"] if r["role"] == "guarded"]
                        changed = other_metal(src / "board.kicad_pcb",
                                              work / "batch/guarded/board.kicad_pcb", trial["nets"])
                        row.update(reference=" ".join(trial["nets"]), resized=trial["counts"]["resize"],
                                   other_metal_mm2=changed,
                                   forecast=info["status"], invalid_sign=" | ".join(info["invalid_sign"]))
                else:
                    check(not output["trials"] and output["status"] == "held", "lost proposals")
            yield row


def percent(low, high):
    """Outward rounding keeps signed changes below displayed precision from implying certainty."""
    if low is None:
        return "—"
    return f"{floor(low * 100) / 100:+.2f} to {ceil(high * 100) / 100:+.2f}%"


def visual(log, rows):
    title = "Return widths after a charge sign hold"
    width, start, step = 2740, 968, 192
    attempted = [r for r in log if r["sensitivity"] != "not attempted"]
    body = [label(33, 58, title, 41, INK, True), label(34, 101,
        "Separate 0.18.4 sensitivity. All primary sign holds remain in the original results. Each row compares the saved return edit with its unedited route.", 24, MUTED)]
    y = 139
    for b in BOARDS:
        cases = [r for r in attempted if r["board"] == b]
        if not cases:
            continue
        body += [label(33, y + 32, TITLE[b], 29, DEEP, True), label(339, y + 32, "Widened tracks", 20, INK, True),
                 label(start - 18, y + 32, "Loss change range", 20, INK, True, True)]
        for j, (_, desc) in enumerate(AXES):
            body.append(label(start + (j + 1) * step - 12, y + 31, desc, 19, INK, True, True))
        y += 48
        for r in cases:
            seed, name = r["seed"], r["family"]
            hits = {v["axis"].partition("/")[0]: v for v in rows
                    if (v["board"], v["seed"], v["before"]) == (b, seed, name)}
            title1 = display_name(name) + (" *" if r.get("alias") else "")
            body += [rect(30, y, 293, 48, COLORS[name]),
                     label(46, y + 33, f"{seed}   {title1}", 20, "white", True)]
            if not hits or not hits["dc_W"]["after_used"]:
                text = "No qualified return edit" if not r["child"] else "Saved edit held"
                body.append(label(339, y + 33, text, 21, MUTED))
            else:
                dc = hits["dc_W"]
                span = percent(dc["dc_change_pct_low"], dc["dc_change_pct_high"])
                body += [rect(328, y, start - 330, 48, "white"),
                         label(339, y + 33, f'{r["reference"]}    × {r["resized"]}', 21, INK),
                         label(start - 17, y + 33, span, 21, INK, False, True)]
                for j, (key, _) in enumerate(AXES):
                    v = hits[key]["independent"]
                    text = {"missing": "Held"}.get(v, v.capitalize())
                    bg, fg = {"lower": (BRIGHT, GREEN), "higher": ("#ffe8d9", "#893904"),
                              "mixed": ("#fbf0c8", "#70470c")}.get(v, ("white", MUTED))
                    x = start + j * step
                    body += [rect(x, y, step - 4, 48, bg),
                             label(x + step - 12, y + 33, text, 20, fg, v in ("lower", "higher"), True)]
            y += 53
        y += 12
    for line in (
        "Only tracks on explicitly declared return nets could widen. No portable charge forecast was issued. The trials table checks other metal after refill.",
        "The loss range spans within-method percentage changes across all five DC models, rounded outward. A small midpoint shift cannot establish a win.",
        "Overlap and mixed mean no confirmed direction. Higher and lower require all methods to separate. Receiver C uses the independent charge models.",
        "An asterisk marks a physical duplicate of the R19 revision and its return edit within the same start. Summary counts use each distinct pair once.",
    ):
        y += 34
        body.append(label(32, y, line, 22, MUTED))
    return canvas(width, y + 38, title, body)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    root = args.root.resolve()
    setup(root)
    rows, log, reports = [], [], []
    for board in BOARDS:
        original, _, slots = ledger(root, board)
        attempts_here = list(attempts(root, board, original))
        log.extend(attempts_here)
        changed = {(r["seed"], r["family"] + "guarded") for r in attempts_here if r["sensitivity"] == "saved"}
        check(bool(changed) == (board in REGISTRATIONS), "missing independent supplementary grade")
        if not changed:
            continue
        assignments, refs = supplementary(root, board, slots)
        reports.extend(native_checks(root, board, refs, "independent-return-edit-" + board))
        for item in attempts_here:
            if item["sensitivity"] == "saved":
                slot = item["seed"], item["family"] + "guarded"
                result = refs[slot]
                check(result["file_sha"] == item["child"], "different saved return trial")
                item.update(artifact=result["artifact_sha"], job=result["job"], strict=result["strict"],
                            physical=assignments[slot]["physical_sha256"], alias=assignments[slot].get("alias"))
        for seed in SEEDS:
            for r in assessments(board, seed, assignments, refs):
                if (seed, r["after"]) in changed and r["before"] in (
                        r["after"][:-7], r["after"][:-7] + "combined", r["after"][:-7] + "balanced"):
                    rows.append(r)
    check(len(log) == len(BOARDS) * len(SEEDS) * len(PARENTS)
          and len(rows) == 45 * sum(r["sensitivity"] == "saved" for r in log), "incomplete return ledger")
    args.out.mkdir(exist_ok=True, parents=True)
    write(args.out / "return-trials.csv", log)
    write(args.out / "return-fields.csv", rows)
    write(args.out / "return-checks.csv", reports)
    paint(visual(log, rows), args.out / "return-widths.svg")
    diagnostic = ""
    if (args.out / "portable-signs.csv").is_file():
        diagnostic = """<h2>Why did the original screen hold?</h2>
<p>The <a href="portable-signs.csv">signed coefficients</a> come from the frozen portable 0.18.0 screen on the two original Indicators fits.
Copy zero is the saved fit. The next three copies are projected overlays. The receiver changes from a negative coefficient on the coarse grid to a positive one on the fine grid.
Other clamped conductors still fail the sign check. An invalid charge balance also withholds the world and reference outputs even when both are positive. These readings earn no credit.</p>"""
    (args.out / "index.html").write_text("""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>R20 · Return tracks after unresolved charge</title>
<style>body{font:18px/1.5 system-ui,sans-serif;margin:auto;max-width:1500px;padding:2em;background:#edf3f3;color:#12323b}
h1{line-height:1.1}a{color:#00604a}img{display:block;width:100%}p{max-width:80ch}nav{margin:1em auto;display:flex;gap:1.4em;flex-wrap:wrap}</style>
<h1>When the charge screen could not resolve a sign</h1>
<p>This separate test uses version 0.18.4 on the original sign holds. It can widen tracks on an explicitly declared return.
The source and receiver are excluded. The editor withholds the prediction. No alternative enters the primary menus.</p>
<p>Each percentage span compares loss on the new saved drawing with the original parent, across all five required models.
Only full separation supports lower or higher. Overlap or mixed signs leave the direction unconfirmed.</p>
<nav><a href="return-trials.csv">Attempts and holds</a><a href="return-fields.csv">Measured intervals</a>
<a href="return-checks.csv">Native checks</a>
<a href="return-widths.svg">Vector</a><a href="return-widths.png">PNG</a></nav>
<a href="return-widths.svg"><img src="return-widths.png" alt="Directions and loss bounds for each attempted return-only alternative"></a>
<p>The intervals table also compares each saved return trial with its original combined and balanced alternatives. The other-metal column in the assignments checks the saved fill outside the edited returns.</p>
""" + diagnostic + "</html>\n", encoding="utf-8")
    print(Counter(r["sensitivity"] for r in log))
    for axis, _ in AXES:
        pairs = physical_pairs(v for v in rows if v["before"] in PARENTS and v["axis"].partition("/")[0] == axis)
        print(axis, Counter(v["independent"] for v in pairs))


if __name__ == "__main__":
    main()
