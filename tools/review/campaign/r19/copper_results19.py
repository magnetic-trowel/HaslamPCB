# SPDX-License-Identifier: GPL-3.0-or-later
"""Match the complete copper cohorts, retaining unavailable roles and original human fills."""

from argparse import ArgumentParser
from collections import Counter
from math import isfinite
from pathlib import Path
import sys

from copper19 import (ARMS, BOARDS, HERE, INPUTS, PARENTS, PLAN, ROLES, SEEDS, TREATMENT,
                      bundle, check, digest, identity, packet, read, stamp, verify_plan)
from portfolio19 import registered

sys.path[:0] = [str(HERE.parent / d) for d in ("r14", "r15", "r16", "r17", "r18")]
from assess15 import direct, eligible, fields, paired, probes, reference, write
from ablate15 import heat, thermal
from proof15 import verify
from copper_results import axis_table, csv_rows, signed_field
from copper_results18 import UNITS, distinct_counts
from compare14 import common_volumes, direction, envelope, support

REGISTRATION = "9035a926e5d2fdb99c30177c330f11bf08472fb6ed2832c297a72112f15dbabe"
BINDINGS = "122f1b9b890b6355878930abd22e0187b0581d630b9873e3c6bb7633608174e1"
COPPER = tuple(k for k in ARMS if k not in PARENTS)
OWN = tuple((p, p + r) for p in PARENTS for r in ROLES)
SIBLINGS = tuple((p + "combined", p + "balanced") for p in PARENTS)
BASES = tuple(("human", k) for k in ARMS)
COMPARISONS = OWN + SIBLINGS + BASES
FAMILIES = {k: (k, k + "combined", k + "balanced") for k in PARENTS}
POOLS = {"human": ("human",), "Astra": ("retry",),
         "R18": ("fit", *FAMILIES["capacity2"]), "R19": ARMS,
         "all": ("human", *ARMS), **FAMILIES}
MENU_PAIRS = (("R19", "R18"), ("R19", "human"), ("R19", "Astra"),
              ("R18", "human"), ("R18", "Astra"), ("R18", "retry"),
              *(("R19", name) for name in FAMILIES),
              *((name, "human") for name in FAMILIES),
              *((name, "retry") for name in FAMILIES if name != "retry"),
              ("hybrid", "fit"), ("capacity2", "fit"), ("capacity2", "hybrid"))


def usable(r):
    return eligible(r) or reference(r)


def key(r):
    return r["seed"], r["arm"]


def ledger(root, board):
    """Require the four registrations and eight prepared menus before reading studies."""
    base = root / "copper/full"
    local = root / "copper/portfolios"
    check(stamp(base / "registration.json") == REGISTRATION and
          stamp(local / "bindings.json") == BINDINGS, "different registered experiment")
    records, submissions, token = registered(root, board)
    check(read(base / "registration.json")[board + ".registration.json"] == token,
          "changed registration")
    slots = {}
    for seed in SEEDS:
        path = local / f"{board}-{seed}"
        check(read(local / "bindings.json")[path.name] == stamp(path / "binding.json"),
              "different prepared menu")
        binding = read(path / "binding.json")
        check(binding["board"] == board and binding["seed"] == seed
              and binding["registration_sha256"] == token and binding["wheel"] == TREATMENT
              and all(binding[k + "_sha256"] == stamp(path / (k + ".json"))
                      for k in ("portfolio", "proof", "aliases", "charge")), "portfolio binding")
        mapping = read(path / "aliases.json")
        check(set(read(path / "portfolio.json")["boards"]) == set(mapping.values()), "missing choices")
        for item in read(path / "proof.json"):
            slots[seed, item["name"]] = dict(item, representative=mapping.get(item["name"]))
    rows = {key(r): r for r in records}
    check(set(rows) == set(slots) == {(s, a) for s in SEEDS for a in ARMS}, "missing assignments")
    return rows, submissions, slots


def cohort(root, board, assignments, submissions, slots, study_name=None):
    """Join all admitted labels, including exact aliases, by slot and native job."""
    work = root / "clean"
    study = work / (study_name or ("edit-" + board))
    expected = {(q["seed"], q["arm"]): q for q in submissions}
    plan = read(work / "plan/fieldplan.json")
    manifest = read(study / "manifest.json")
    judge = packet(study / "judgments.json")
    check(stamp(work / "plan/fieldplan.json") == PLAN and plan["sources"] ==
          digest(read(HERE / "sources19.json")) and judge["fieldplan"] == plan["sha256"]
          and judge["file"] == stamp(work / "ref12/rate12.py") and judge["manifest"] ==
          digest(manifest["rows"]) == manifest["manifest_sha256"] ==
          read(study / "history/native/0000.json")["manifest"], "changed reference program or cohort")
    controls = [r for r in read(work / "plan/humans.json") if r["board"] == board]
    check(len(controls) == len(SEEDS) and {m["seed"] for m in controls} == set(SEEDS), "human slots")
    for m in controls:
        job, = [v["job"] for v in manifest["rows"] if key(v) == key(m)]
        path = Path(m["file"])
        check(m["arm"] == "human" and bundle(path) == m["files"], "different human design")
        expected[key(m)] = dict(file=str(path), sha256=stamp(path))
        slots[key(m)] = dict(status="published", board_sha256=stamp(path),
                             native_sha256=stamp(study / job / "native.json"), job=job)
        assignments[key(m)] = dict(status="published", sha256=stamp(path), physical_sha256=identity(path))
    entries = manifest["rows"]
    by_slot = {key(m): m for m in entries}
    check(set(expected) == set(by_slot) and len(entries) == len(expected), "unregistered native count")
    records = judge["records"]
    out = {}
    for row in records:
        k = key(row)
        seat = by_slot[k]
        native_path = study / row["job"] / "native.json"
        candidate = packet(native_path)
        result = candidate["result"]
        check(k not in out and seat["chosen"] and seat["id"] == ("published" if row["arm"] == "human" else "automatic")
              and all(seat[a] == row[a] for a in ("seed", "arm", "job", "case", "board", "chosen", "id"))
              and seat["case"] == plan["boards"][board]["case"] and seat["lock"]["files"] ==
              bundle(Path(expected[k]["file"])) and digest(seat["lock"]["files"]) == row["artifact_sha"]
              and row["file_sha"] == expected[k]["sha256"] == slots[k]["board_sha256"]
              and stamp(native_path) == slots[k]["native_sha256"] and candidate["code"] == plan["native"]
              and candidate["job"] == slots[k]["job"] == row["job"]
              and row["strict"] == result["strict"] and row["issues"] == result["issues"]
              and row["changed_fill"] == bool(result["changed_fill_mm2"])
              and row["submitted_clean"] == result["submitted_clean"]
              and row["mechanical"] == result["geometry"]["feasible_2d"],
              "measurement disagrees with native identity")
        row["refill_clean"] = result["refill_clean"]
        if row["arm"] in PARENTS:
            check(assignments[k]["primary"]["strict"] == row["strict"], "changed parent gate")
        row["physical"] = assignments[k].get("physical_sha256")
        out[k] = row
    check(set(expected) == set(out), "lost assignments")
    read_heat(study, judge, records)
    return out


def read_heat(study, judge, records):
    proof = packet(study / "balance-split.json")
    check(proof["primary"] == judge["manifest"] and proof["program"] ==
          stamp(study.parent / "ref12/split_balance12.py") and proof["preceding_summary"] ==
          stamp(study / "balance.json"), "different thermal analysis")
    heat(study, records)
    for r in records:
        extra, = [v for v in proof["records"] if key(v) == key(r) and v["job"] == r["job"]]
        check(extra["artifact"] == r["artifact_sha"] and extra["strict"] == r["strict"]
              and extra["board"] == r["board"], "wrong thermal case")
        source = extra["scopes"].get("paired", {})
        values = source.get("secondary")
        if values and usable(r):
            check(source["pitches"] == paired(r)["probe_mm"]
                  and (*source["pitches"], values["low"], values["high"]) == r["aux"],
                  "different secondary heat measurement")
            r["contact"] = "area-split" if source["includes_split"] else "area"
        else:
            check("aux" not in r, "unsupported secondary thermal result")


def verdict(before, after, section, axis, same=False):
    if not (usable(before) and usable(after)):
        return "no pair"
    check(before["case"] == after["case"], "different operating cases")
    if same or before["artifact_sha"] == after["artifact_sha"]:
        return "same"
    sign = (thermal([after], [before]) if section == "aux" else direct(after, before, section, axis))
    if sign in ("lower", "higher"):
        better, worse = (after, before) if sign == "lower" else (before, after)
        if section == "aux":
            check(better["aux"][:2] == worse["aux"][:2] and better["aux"][3] < worse["aux"][2],
                  "unsupported heat separation")
        else:
            if not __debug__:
                raise RuntimeError("independent confirmation requires assertions")
            verify(section, axis, [better], [worse])
    return sign


def ranges(row, label, reference, section, axis, method, scale):
    """Retain every method's intervals. The drawing displays a single named method."""
    bounds, signed = ("", ""), ("", "")
    if usable(reference):
        if section == "aux":
            bounds = reference["aux"][2:] if "aux" in reference else bounds
            row[label + "_contact"] = reference.get("contact")
        else:
            for name, (low, _, high, samples) in envelope([reference], section, axis).items():
                pair = low * scale, high * scale
                row[name + "_" + label + "_low"], row[name + "_" + label + "_high"] = pair
                row[name + "_" + label + "_samples"] = samples
                if name == method:
                    bounds = pair
            signed = signed_field(reference, axis, scale)
    row["shown_" + label + "_low"], row["shown_" + label + "_high"] = bounds
    row["signed_" + label + "_low"], row["signed_" + label + "_high"] = signed


def dc_change(row):
    """Bound relative loss changes within each matched model, then take the union's span."""
    if row["axis"] != "dc_W" or row["independent"] in ("no pair", "same", "missing"):
        return None, None
    bounds = []
    for method in ("peec", "wall", "land", "overlay_wall", "overlay_land"):
        before, after = [(row[f"{method}_{side}_low"], row[f"{method}_{side}_high"])
                         for side in ("before", "after")]
        if before[0] <= 0 or after[0] < 0:
            return None, None
        bounds.append((100 * (after[0] / before[1] - 1), 100 * (after[1] / before[0] - 1)))
    return min(p[0] for p in bounds), max(p[1] for p in bounds)


def assessments(board, seed, assignments, refs):
    mapping = axis_table(read(HERE / "sources19.json")[board])
    axes = probes(board, HERE, 19) + [("aux", "heat_sensitivity")]
    for old, new in COMPARISONS:
        x, y = [refs.get((seed, name)) for name in (old, new)]
        before, after = [assignments[seed, name] for name in (old, new)]
        base = dict(board=board, seed=seed, before=old, after=new)
        for k, r, info in (("before", x, before), ("after", y, after)):
            target = r or {}
            base.update({k + "_file": target.get("file_sha"), k + "_job": target.get("job"),
                         k + "_status": info["status"], k + "_strict": eligible(r), k + "_used": usable(r),
                         k + "_physical": info.get("physical_sha256"), k + "_artifact": target.get("artifact_sha"),
                         k + "_paired_mm": " ".join(map(str, paired(target).get("probe_mm") or ())),
                         k + "_fv_mm": " ".join(map(str, target.get("fv_mm") or ()))})
        same = bool(base["before_physical"] and base["before_physical"] == base["after_physical"])
        for section, axis in axes:
            _, method, scale = mapping[axis]
            row = dict(base, section=section, axis=axis, shown_method=method, field_scale=scale,
                       unit="pF" if section == "electric" else UNITS[axis.partition("/")[0]],
                       independent=verdict(x, y, section, axis, same))
            ranges(row, "before", x, section, axis, method, scale)
            ranges(row, "after", y, section, axis, method, scale)
            row["dc_change_pct_low"], row["dc_change_pct_high"] = dc_change(row)
            yield row


def menu_log(folder, original):
    """Audit the four staged alternatives without running either editor command again."""
    batch = read(folder / "batch/batch.json")
    check(batch["parent_sha256"] == original and digest(read(folder / "batch/report.json")) ==
          batch["report_sha256"] and all(stamp(folder / "batch" / k) == stamp(folder / "repeat" / k)
                                        for k in ("batch.json", "report.json")), "different edit replay")
    info = dict(proposals=len(batch["trials"]))
    for name, seed, args in (
        ("direct", 7, ["--assist", "--stage", "batch", "--pitch", "auto", "--refine", *INPUTS]),
        ("replay", 41, ["--report", "batch/report.json", "--variant", "all", "--stage", "repeat"]),
    ):
        log = folder / (name + ".run.json")
        data = read(log)
        binding = dict(wheel=TREATMENT, args=["haslam_review.review", "board.kicad_pcb", *args], hash_seed=seed)
        output = folder / (name + ".json")
        check(data["binding"] == binding and data["output"] == stamp(output)
              and data["status"] in (0, 1) and read(output) == batch, "wrong menu command or result")
        elapsed = data["wall_s"]
        check(isfinite(elapsed) and elapsed >= 0, "invalid runtime")
        info[name + "_s"] = elapsed
        info[name + "_log_sha256"] = stamp(log)
    for trial in batch["trials"]:
        first, second = [folder / path / trial["role"] for path in ("batch", "repeat")]
        ticket = read(first / "receipt.json")
        check(ticket["parent_sha256"] == original and ticket["variant"] == trial["id"]
              and digest(ticket) == trial["receipt_sha256"]
              and stamp(first / "receipt.json") == stamp(second / "receipt.json"), "different edit receipt")
        for name, expected in ticket["files"].items():
            actual = first / name
            if name == "board.kicad_pcb" and (first / "dry.kicad_pcb").is_file():
                actual = first / "dry.kicad_pcb"
            check(stamp(actual) == stamp(second / name) == expected, "changed dry edit file")
    return info


def trials(root, board, seed, assignments, refs, slots):
    """Expose the entire roster, explicit native holds and unused aliases."""
    for name in ("human", *ARMS):
        assignment, record, gate = assignments[seed, name], refs.get((seed, name)), slots[seed, name]
        origin = "fit" if name in PARENTS[1:] else ""
        if name == "fit" or (name == "retry" and not assignments[seed, "fit"].get("sha256")):
            origin = "blank"
        parent = assignment.get("parent", origin)
        reason = assignment.get("runner_status") or assignment.get("reason")
        status = reason if reason in ("measured", "no candidate", "placement DRC", "route DRC", "failed",
                                     "no measured fit loss", "not routed", "not assigned") else None
        row = dict(board=board, seed=seed, arm=name, parent=parent, scheduled=assignment["status"],
                   source_status=status, source_result=assignment.get("source_result"),
                   source_skip=assignment.get("source_skip"),
                   parent_file=assignments.get((seed, parent), {}).get("sha256"), saved=assignment.get("sha256"),
                   physical=assignment.get("physical_sha256"), native=gate["status"], strict=eligible(record), usable=usable(record),
                   submitted_clean=(record or {}).get("submitted_clean"), refill_clean=(record or {}).get("refill_clean"),
                   mechanical=(record or {}).get("mechanical"), changed_fill=(record or {}).get("changed_fill"),
                   artifact=(record or {}).get("artifact_sha"), job=(record or {}).get("job"),
                   alias=assignment.get("alias"), representative=gate.get("representative"))
        if name in PARENTS and assignment["status"] == "saved":
            files = root / "copper/jobs" / f"{board}-{seed}" / name
            row.update(menu_log(files, assignment["sha256"]))
        if name in COPPER and assignment["status"] == "saved":
            files = root / "copper/jobs" / f"{board}-{seed}" / parent
            role = assignment["role"]
            before = assignments[seed, parent]
            saved = files / "batch" / role
            repeated = files / "repeat" / role
            ticket = read(saved / "receipt.json")
            batch = read(files / "batch/batch.json")
            trial, = [r for r in batch["trials"] if r["role"] == role]
            check(ticket["parent_sha256"] == assignment["parent_sha256"] == before["sha256"]
                  and digest(ticket["routes"]) == assignment["route_sha256"]
                  and stamp(saved / "receipt.json") == stamp(repeated / "receipt.json")
                  and digest(ticket) == trial["receipt_sha256"] == assignment["receipt_sha256"]
                  and stamp(saved / "dry.kicad_pcb") == assignment["staged_sha256"]
                  and all(stamp(repeated / file) == h for file, h in ticket["files"].items())
                  and digest(batch) == assignment["batch_sha256"] == digest(read(files / "repeat/batch.json"))
                  and digest(read(files / "batch/report.json")) == batch["report_sha256"]
                  and all(stamp(saved / (label + ".json")) == q["sha256"]
                          for label, q in assignment["native"].items()), "changed edit or replay")
            row.update(staged=assignment["staged_sha256"], route=assignment["route_sha256"],
                       variant=trial["id"], version=read(files / "batch/report.json")["solver_version"],
                       warnings=sum(assignment["native"]["drc"]["native"]["warnings"].values()),
                       parent_warnings=sum(before["warnings"].values()),
                       **{k: assignment["counts"].get(k, 0) for k in ("resize", "tracks", "vias", "pours")})
        yield row


def raw_ids(options):
    identifiers = {row["physical"] for row in options}
    check(all(identifiers), "unidentified physical design")
    return identifiers


def matching(options, section, axis):
    """The full set must have every required support. Hold unknowns in the pool."""
    if not options:
        return False
    if section == "aux":
        return all("aux" in r for r in options) and len({r["aux"][:2] for r in options}) == 1
    if not all(fields(r, section, axis) for r in options):
        return False
    stamps = {support(paired(r)) for r in options}
    if None in stamps or len(stamps) != 1:
        return False
    return common_volumes(options, section, axis)


def pick(options, section, axis):
    """A winning drawing has to separate from every distinct rival on all methods."""
    if not options:
        return "empty", []
    if not matching(options, section, axis):
        return "missing", []
    identifiers = raw_ids(options)
    if len(identifiers) == 1:
        return "unopposed", []
    leaders = []
    for uid in sorted(identifiers):
        group = [r for r in options if r["physical"] == uid]
        rivals = [r for r in options if r["physical"] != uid]
        decisions = {verdict(rival, r, section, axis) for r in group for rival in rivals}
        check("missing" not in decisions and "no pair" not in decisions, "unexpected support mismatch")
        if decisions == {"lower"}:
            check(not leaders, "contradictory winners")
            leaders = group
    return ("separated", leaders) if leaders else ("unresolved", [])


def illustration(options, winners):
    """Retain a labelled fixed illustration when rivals do not separate."""
    if not options:
        return "", "absent"
    if winners:
        return winners[0]["arm"], "leader"
    if len(raw_ids(options)) == 1:
        return options[0]["arm"], "sole option"
    fallback = next((r for r in options if r["arm"].endswith("combined")), options[0])
    return fallback["arm"], "example"


def compare_pools(left, right, section, axis):
    """Compare best numerical ranges per method, independently of the single-drawing test."""
    if not left or not right:
        return "no pair"
    if raw_ids(left) == raw_ids(right):
        return "same"
    if not matching(left + right, section, axis):
        return "missing"
    if section == "aux":
        return thermal(left, right)
    decision = direction(envelope(left, section, axis), envelope(right, section, axis))
    if decision in ("lower", "higher"):
        if not __debug__:
            raise RuntimeError("independent confirmation requires assertions")
        verify(section, axis, *( (left, right) if decision == "lower" else (right, left)))
    return decision


def opportunities(board, seed, refs):
    choices = {group: [refs[seed, arm] for arm in names if usable(refs.get((seed, arm)))]
               for group, names in POOLS.items()}
    if choices["all"]:
        check(len({row["case"] for row in choices["all"]}) == 1, "mixed operating cases")
    leaders, contrasts = [], []
    for section, axis in probes(board, HERE, 19) + [("aux", "heat_sensitivity")]:
        context = dict(board=board, seed=seed, section=section, axis=axis)
        for group, items in choices.items():
            status, winners = pick(items, section, axis)
            show, reason = illustration(items, winners)
            leaders.append(dict(context, group=group, eligible=len(items), distinct=len(raw_ids(items)),
                                status=status, leaders=" ".join(r["arm"] for r in winners),
                                illustration=show, display=reason))
        for lhs, rhs in MENU_PAIRS:
            x, y = choices[lhs], choices[rhs]
            contrasts.append(dict(context, left=lhs, right=rhs, left_distinct=len(raw_ids(x)),
                                  right_distinct=len(raw_ids(y)), shared=len(raw_ids(x) & raw_ids(y)),
                                  independent=compare_pools(x, y, section, axis)))
    return leaders, contrasts


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    root = args.root.resolve()
    verify_plan(root)
    args.out.mkdir(exist_ok=True, parents=True)
    rows, checks, leaders, contrasts = [], [], [], []
    for board in BOARDS:
        assignments, submissions, slots = ledger(root, board)
        refs = cohort(root, board, assignments, submissions, slots)
        for seed in SEEDS:
            rows.extend(trials(root, board, seed, assignments, refs, slots))
            checks.extend(assessments(board, seed, assignments, refs))
            single, pools = opportunities(board, seed, refs)
            leaders.extend(single)
            contrasts.extend(pools)
    check(len(rows) == len(BOARDS) * len(SEEDS) * (len(ARMS) + 1), "incomplete roster")
    for tag, data in (("trials", rows), ("fields", checks), ("leaders", leaders), ("menus", contrasts)):
        write(args.out / ("copper-" + tag + ".csv"), data)
    print("schedule", Counter((r["scheduled"], r["native"]) for r in rows))
    print("distinct generated", len({r["physical"] for r in rows if r["usable"] and r["arm"] != "human"}))
    for name, comparisons in (("edit vs own parent", OWN), ("balanced vs combined", SIBLINGS)):
        for axis in ("dc_W", "max_drop_V", "sense_V", "concentration_A_mm2", "loop_H",
                     "copper_mutual_H", "victim_F", "thermal_rise_K", "heat_sensitivity"):
            print(name, axis, distinct_counts(checks, comparisons, axis))
    for left, right in MENU_PAIRS:
        print(left, "vs", right, Counter(v["independent"] for v in contrasts
                                         if v["left"] == left and v["right"] == right and v["axis"] == "dc_W"))


if __name__ == "__main__":
    main()
