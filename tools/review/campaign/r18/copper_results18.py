# SPDX-License-Identifier: GPL-3.0-or-later
"""Score only the registered edit studies after the prospective portfolios are sealed."""

from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
import sys

from copper18 import (ARMS, BOARDS, HERE, PARENTS, PLAN, ROLES, SEEDS, TREATMENT,
                      bundle, check, digest, read, stamp)
from portfolio18 import packet, registered

sys.path[:0] = [str(HERE.parent / d) for d in ("r14", "r15", "r16", "r17")]
from assess15 import direct, eligible, paired, probes, write
from ablate15 import heat, thermal
from proof15 import verify
from copper_results import axis_table, csv_rows, signed_field
from compare14 import envelope

# Final original registration and pre-field export hashes.
REGISTRATION = "e98aad885464027873ee9f67094c4cae790a77c3af8eaf25e8385ecca379f194"
SEALS = "63d3de3498688f5e472a87614180de1dbd4cc2ba89fffb0111e08c72faf50ad3"
COPPER = ("r17combined", "r17balanced", "r18combined", "r18balanced")
PARENT = dict(r17combined="hybrid", r17balanced="hybrid",
              r18combined="capacity2", r18balanced="capacity2")
OWN = tuple((PARENT[a], a) for a in COPPER)
VERSIONS = (("r17combined", "r18combined"), ("r17balanced", "r18balanced"))
SIBLINGS = (("r17combined", "r17balanced"), ("r18combined", "r18balanced"))
ORIGINAL = tuple(("fit", a) for a in COPPER)
COMPARISONS = OWN + VERSIONS + SIBLINGS + ORIGINAL
UNITS = {"dc_W": "uW", "max_drop_V": "uV", "sense_V": "uV", "loop_H": "nH",
         "copper_mutual_H": "pH", "loop_area_mm2": "mm2", "shared_ohm": "uohm",
         "concentration_A_mm2": "A/mm2", "thermal_rise_K": "K", "heat_sensitivity": "K"}


def key(r):
    return r["seed"], r["arm"]


def ledger(root, board):
    """Require all prospective receipts before any study is read."""
    base = root / "copper/full"
    local = root / "copper/portfolios"
    check(stamp(base / "registration.json") == REGISTRATION and
          stamp(local / "seals.json") == SEALS, "different registered experiment")
    records, submissions, token = registered(root, board)
    check(read(base / "registration.json")[board + ".registration.json"] == token,
          "changed registration")
    slots = {}
    for seed in SEEDS:
        path = local / f"{board}-{seed}"
        check(read(local / "seals.json")[path.name] == stamp(path / "seal.json"), "unsealed case")
        seal = read(path / "seal.json")
        check(seal["seed"] == seed and seal["board"] == board and "binding" in seal["hashes"]
              and all(stamp(path / (tag + ".json")) == value for tag, value in seal["hashes"].items()),
              "modified prospective measurement")
        binding = read(path / "binding.json")
        check(binding["registration_sha256"] == token and binding["wheel"] == TREATMENT
              and all(binding[k + "_sha256"] == stamp(path / (k + ".json"))
                      for k in ("portfolio", "proof", "aliases", "charge")), "portfolio binding")
        mapping = read(path / "aliases.json")
        check(set(read(path / "portfolio.json")["boards"]) == set(mapping.values()), "missing choices")
        for item in read(path / "proof.json"):
            slots[seed, item["name"]] = dict(item, representative=mapping.get(item["name"]))
    rows = {key(r): r for r in records}
    check(set(rows) == set(slots) == {(s, a) for s in SEEDS for a in ARMS}, "missing assignments")
    return rows, submissions, slots


def cohort(root, board, submissions, slots):
    """Join all admitted labels, including exact aliases, by slot and native job."""
    if not submissions:
        return {}
    work = root / "grade"
    study = work / ("edit-" + board)
    expected = {(q["seed"], q["arm"]): q for q in submissions}
    plan = read(work / "plan/fieldplan.json")
    manifest = read(study / "manifest.json")
    judge = packet(study / "judgments.json")
    check(stamp(work / "plan/fieldplan.json") == PLAN and plan["sources"] ==
          digest(read(HERE / "sources18.json")) and judge["fieldplan"] == plan["sha256"]
          and judge["file"] == stamp(work / "ref12/rate12.py") and judge["manifest"] ==
          digest(manifest["rows"]) == manifest["manifest_sha256"] ==
          read(study / "history/native/0000.json")["manifest"], "changed reference program or cohort")
    entries = [m for m in manifest["rows"] if m["arm"] != "human"]
    by_slot = {key(m): m for m in entries}
    check(set(expected) == set(by_slot) and len(entries) == len(expected), "unregistered native count")
    records = [m for m in judge["records"] if m["arm"] != "human"]
    out = {}
    for row in records:
        k = key(row)
        seat = by_slot[k]
        native_path = study / row["job"] / "native.json"
        candidate = packet(native_path)
        result = candidate["result"]
        check(k not in out and seat["chosen"] and seat["id"] == "automatic"
              and all(seat[a] == row[a] for a in ("seed", "arm", "job", "case", "board", "chosen", "id"))
              and seat["case"] == plan["boards"][board]["case"] and seat["lock"]["files"] ==
              bundle(Path(expected[k]["file"])) and digest(seat["lock"]["files"]) == row["artifact_sha"]
              and row["file_sha"] == expected[k]["sha256"] == slots[k]["board_sha256"]
              and stamp(native_path) == slots[k]["native_sha256"] and candidate["code"] == plan["native"]
              and candidate["job"] == slots[k]["job"] == row["job"]
              and row["strict"] == result["strict"] and row["issues"] == result["issues"],
              "measurement disagrees with native identity")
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
        if values and eligible(r):
            check(source["pitches"] == paired(r)["probe_mm"]
                  and (*source["pitches"], values["low"], values["high"]) == r["aux"],
                  "different secondary heat measurement")
            r["contact"] = "area-split" if source["includes_split"] else "area"
        else:
            check("aux" not in r, "unsupported secondary thermal result")


def verdict(before, after, section, axis, same=False):
    if not (eligible(before) and eligible(after)):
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
    if eligible(reference):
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


def assessments(board, seed, assignments, refs):
    mapping = axis_table(read(HERE / "sources18.json")[board])
    axes = probes(board, HERE, 18) + [("aux", "heat_sensitivity")]
    for old, new in COMPARISONS:
        x, y = [refs.get((seed, name)) for name in (old, new)]
        before, after = [assignments[seed, name] for name in (old, new)]
        base = dict(board=board, seed=seed, before=old, after=new)
        for k, r, info in (("before", x, before), ("after", y, after)):
            target = r or {}
            base.update({k + "_file": target.get("file_sha"), k + "_job": target.get("job"),
                         k + "_status": info["status"], k + "_strict": eligible(r),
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
            yield row


def trials(root, board, seed, assignments, refs, slots):
    """Expose the entire roster, explicit native holds and unused aliases."""
    for name in ARMS:
        assignment, record, gate = assignments[seed, name], refs.get((seed, name)), slots[seed, name]
        parent = assignment.get("parent", "fit" if name in PARENTS else "")
        row = dict(board=board, seed=seed, arm=name, parent=parent, scheduled=assignment["status"],
                   parent_file=assignment.get("parent_sha256"), saved=assignment.get("sha256"),
                   physical=assignment.get("physical_sha256"), native=gate["status"], strict=eligible(record),
                   artifact=(record or {}).get("artifact_sha"), job=(record or {}).get("job"),
                   alias=assignment.get("alias"), representative=gate.get("representative"))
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


def summarize(root):
    for board in BOARDS:
        assignments, submissions, slots = ledger(root, board)
        refs = cohort(root, board, submissions, slots)
        for seed in SEEDS:
            yield list(trials(root, board, seed, assignments, refs, slots)), list(
                assessments(board, seed, assignments, refs))


def distinct_counts(rows, comparisons, axis):
    """Collapse repeated physical pairs only after confirming their verdicts agree."""
    decisions = {}
    for row in rows:
        if ((row["before"], row["after"]) not in comparisons
                or row["axis"].partition("/")[0] != axis):
            continue
        pair = row["board"], row["before_physical"], row["after_physical"], row["axis"]
        if not all(pair) or row["independent"] == "no pair":
            pair += row["seed"], row["before"], row["after"]
        check(decisions.setdefault(pair, row["independent"]) == row["independent"],
              "duplicate drawings disagree")
    return Counter(decisions.values())


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    rows, checks = [], []
    for roster, fields in summarize(args.root.resolve()):
        rows.extend(roster)
        checks.extend(fields)
    check(len(rows) == len(BOARDS) * len(SEEDS) * len(ARMS), "incomplete roster")
    write(args.out / "copper-trials.csv", rows)
    write(args.out / "copper-fields.csv", checks)
    print("slots", len(rows), "strict", sum(r["strict"] for r in rows),
          "unique strict", len({r["physical"] for r in rows if r["strict"]}))
    for old, new in COMPARISONS:
        group = [r for r in checks if (r["before"], r["after"]) == (old, new)]
        print(old, "to", new, Counter(r["independent"] for r in group if r["axis"] == "dc_W"))
    for name, comparisons in (("edit vs own parent", OWN), ("balanced vs combined", SIBLINGS)):
        for axis in ("dc_W", "max_drop_V", "sense_V", "concentration_A_mm2", "loop_H",
                     "copper_mutual_H", "victim_F", "thermal_rise_K", "heat_sensitivity"):
            print(name, axis, distinct_counts(checks, comparisons, axis))


if __name__ == "__main__":
    main()
