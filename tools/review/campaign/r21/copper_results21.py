# SPDX-License-Identifier: GPL-3.0-or-later
"""Match the complete copper cohorts, retaining unavailable roles and original human fills."""

from argparse import ArgumentParser
import csv
from collections import Counter
from math import isfinite
from pathlib import Path
import sys

from copper21 import (ARMS, BOARDS, HERE, INPUTS, PARENTS, PLAN, ROLES, SEEDS, TREATMENT,
                      bundle, check, digest, identity, packet, read, stamp, verify_plan)
from portfolio21 import registered
from copper_lock21 import snapshot
from copper_parity21 import records as legacy
from copper_roles21 import COMPARISONS, FAMILIES, MENU_PAIRS, POOLS, OWN, SIBLINGS

sys.path[:0] = [str(HERE.parent / d) for d in ("r13", "r14", "r15", "r16", "r17", "r18", "r19")]
from assess15 import eligible, paired, probes, write
from copper_results import axis_table
from copper_results18 import UNITS, distinct_counts
from copper_results19 import (compare_pools, dc_change, illustration, key, pick, ranges, raw_ids,
                              read_heat, usable, verdict)

def lock():
    return read(HERE / "copper-lock21.json")


COPPER = tuple(k for k in ARMS if k not in PARENTS)


def ledger(root, board):
    """Require the four registrations and eight prepared menus before reading studies."""
    base = root / "copper/full"
    local = root / "copper/portfolios"
    check(stamp(base / "registration.json") == lock()["registration"] and
          stamp(local / "bindings.json") == lock()["bindings"], "different registered experiment")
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
          digest(read(HERE / "sources21.json")) and judge["fieldplan"] == plan["sha256"]
          and judge["file"] == stamp(work / "ref12/rate12.py") and judge["manifest"] ==
          digest(manifest["rows"]) == manifest["manifest_sha256"] ==
          read(study / "history/native/0000.json")["manifest"], "changed reference program or cohort")
    controls = [r for r in read(work / "plan/humans.json") if r["board"] == board]
    check(len(controls) == len(SEEDS) and {m["seed"] for m in controls} == set(SEEDS), "human slots")
    with (work / "anchors.csv").open(encoding="utf-8",newline="") as f:
        anchors = [r for r in csv.DictReader(f) if r["board"]==board and r["arm"]=="human"]
    for m in controls:
        job, = [v["job"] for v in manifest["rows"] if key(v) == key(m)]
        path = Path(m["file"])
        check(m["arm"] == "human" and bundle(path) == m["files"], "different human design")
        expected[key(m)] = dict(file=str(path), sha256=stamp(path))
        slots[key(m)] = dict(status="published", board_sha256=stamp(path),
                             native_sha256=stamp(study / job / "native.json"), job=job)
        fixed = sorted((r for r in anchors if int(r["seed"])==m["seed"]),key=lambda r:r["ref"])
        check(fixed and all(r["sha256"]==stamp(path) and r["anchor_pass"]=="True" and
                            r["changed"]=="False" for r in fixed), "changed human anchors")
        assignments[key(m)] = dict(status="published", sha256=stamp(path), physical_sha256=identity(path),
                                   anchor_pass=True, anchor_sha256=digest(fixed))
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


def assessments(board, seed, assignments, refs):
    mapping = axis_table(read(HERE / "sources21.json")[board])
    axes = probes(board, HERE, 21) + [("aux", "heat_sensitivity")]
    for old, new in COMPARISONS:
        x, y = [refs.get((seed, name)) for name in (old, new)]
        before, after = [assignments[seed, name] for name in (old, new)]
        base = dict(board=board, seed=seed, before=old, after=new)
        for k, r, info in (("before", x, before), ("after", y, after)):
            target = r or {}
            base.update({k + "_file": info.get("sha256"), k + "_job": target.get("job"),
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
            # Retain the model schema even if an entire cohort lacks support.
            for side in ("before", "after"):
                row.setdefault(side + "_contact", "")
                for model in ("peec","panel","coverage","steady","land","wall","overlay_land","overlay_wall"):
                    for label in ("low","high","samples"):
                        row.setdefault(f"{model}_{side}_{label}", "")
            row["dc_change_pct_low"], row["dc_change_pct_high"] = dc_change(row)
            yield row


def menu_log(folder, original):
    """Audit staged alternatives, including empty menus, without running either editor command again."""
    staged = (folder / "batch/batch.json").is_file()
    batch = read(folder / ("batch/batch.json" if staged else "direct.json"))
    check(batch["parent_sha256"] == original, "changed parent")
    info = dict(proposals=len(batch["trials"]))
    if staged:
        check(digest(read(folder / "batch/report.json")) == batch["report_sha256"]
              and all(stamp(folder / "batch" / k) == stamp(folder / "repeat" / k)
                      for k in ("batch.json", "report.json")), "different edit replay")
    else:
        check(batch["status"] == "held" and not batch["trials"] and batch["holds"]["parent"]
              and not (folder / "replay.run.json").exists(), "unexplained missing batch")
        info["editor_hold"] = batch["holds"]["parent"]
    for name, seed, args in (
        ("direct", 7, ["--assist", "--stage", "batch", "--pitch", "auto", "--refine", *INPUTS]),
        ("replay", 41, ["--report", "batch/report.json", "--variant", "all", "--stage", "repeat"]),
    ):
        if name == "replay" and not staged:
            continue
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


def forecast(report, trial):
    """Only the frozen charge probe, never a post hoc net chosen from a score."""
    variant, = [v for v in report["assist"]["variants"] if v["id"] == trial["id"]]
    check(variant["kind"] == trial["kind"] == "guarded-copper", "incorrect charge proposal")
    forecast = variant["guard_forecast"]
    if forecast.get("status") == "withheld":
        check(forecast["profile"] == "return-widths" and not forecast["accepted"]
              and not forecast["receivers"] and forecast["invalid_sign"], "unbound sign hold")
        return dict(guard_profile="return-widths", guard_accepted=0, guard_direction="withheld")
    receiver, = forecast["receivers"]
    request, = report["assist"]["charge_request"]["sources"]
    check((receiver["source"], [receiver["victim"]]) == (request["net"], request["victims"]),
          "wrong charge receiver")
    return dict(guard_profile=forecast["profile"], guard_accepted=forecast["accepted"],
                guard_pitch_mm=" ".join(map(str, receiver["pitch_mm"])), guard_source=receiver["source"],
                guard_victim=receiver["victim"], guard_before_low_pF=receiver["before_pF"][0],
                guard_before_high_pF=receiver["before_pF"][1], guard_direction=receiver["direction"],
                guard_projected_low_pF=receiver["projected_pF"][0],
                guard_projected_high_pF=receiver["projected_pF"][1])


def trials(root, board, seed, assignments, refs, slots):
    """Expose the entire roster, explicit native holds and unused aliases."""
    for name in ("human", *ARMS):
        assignment, record, gate = assignments[seed, name], refs.get((seed, name)), slots[seed, name]
        if name in PARENTS:
            draft = read(root / "runner/drafts.json")[f"{board}-{seed}"]["sha256"]
            origin = "fit" if draft else "blank"
            if assignment["status"]=="saved":
                check(assignment.get("parent_sha256")==draft,"lost fit assignment")
        else:
            origin, draft = "", None
        parent = assignment.get("parent", origin)
        reason = assignment.get("runner_status") or assignment.get("reason")
        status = reason if reason in ("measured", "DRC", "no candidate", "placement DRC", "route DRC", "failed",
                                     "no measured fit loss", "not routed", "not assigned") else None
        row = dict(board=board, seed=seed, arm=name, parent=parent, scheduled=assignment["status"],
                   source_status=status, source_result=assignment.get("source_result"),
                   source_skip=assignment.get("source_skip"),
                   original_strict=assignment.get("primary", {}).get("strict"), anchor_pass=assignment.get("anchor_pass"),
                   anchor_receipt=assignment.get("anchor_sha256"), moved_refs=" ".join(assignment.get("moved_refs", [])),
                   parent_file=assignments.get((seed, parent), {}).get("sha256", draft), saved=assignment.get("sha256"),
                   physical=assignment.get("physical_sha256"), native=gate["status"], strict=eligible(record), usable=usable(record),
                   submitted_clean=(record or {}).get("submitted_clean"), refill_clean=(record or {}).get("refill_clean"),
                   mechanical=(record or {}).get("mechanical"), changed_fill=(record or {}).get("changed_fill"),
                   artifact=(record or {}).get("artifact_sha"), job=(record or {}).get("job"),
                   alias=assignment.get("alias"), representative=gate.get("representative"),
                   guard_profile="", editor_hold="", route="", replay_s="", direct_s="")
        if assignment["status"] in {"native hold", "anchor hold"}:
            row["primary_hold"] = " | ".join(assignment["reason"])
        if assignment["status"] == "no trial":
            holds = assignment.get("holds", {})
            row["editor_hold"] = (holds.get("parent") or holds.get(assignment["role"]) or
                                  assignment.get("guard_hold") or assignment.get("local_hold") or "No distinct supported proposal")
            check(isinstance(row["editor_hold"], str), "non-text proposal hold")
        if assignment["status"] == "held":
            row["local_hold"] = " | ".join(assignment["native_holds"])
        if name in PARENTS and assignment["status"] == "saved":
            files = root / "copper/jobs" / f"{board}-{seed}" / name
            row.update(menu_log(files, assignment["sha256"]))
            if row["editor_hold"] == "no editable loaded rail":
                from haslam_review.review.dc import Snapshot
                original = Snapshot(files / "board.kicad_pcb").board
                locked = {v.net for group in (original.tracks, original.vias, original.zones)
                          for v in group if v.locked}
                loads = set(read(files / "loads.json"))
                row["locked_loads"] = " ".join(sorted(locked & loads))
                row["all_loads_locked"] = bool(loads) and loads <= locked
        if name in COPPER and assignment["status"] in ("saved", "held"):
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
            if role == "local" and "bridge" in assignment:
                from haslam_review.review.dc import Snapshot
                from copper21 import bridge
                from shapely import union_all
                start = Snapshot(files / "board.kicad_pcb")
                finish = Snapshot(saved / "board.kicad_pcb")
                evidence = bridge(files / "board.kicad_pcb", finish, read(files / "batch/report.json"), trial)
                check(evidence == assignment["bridge"], "changed saved supply bridge")
                for field, prefix in ((evidence, "saved_"), (evidence["forecast"], "projected_")):
                    row[prefix + "gain_mm2"] = field["added_mm2"]
                    row[prefix + "gnd_cut_mm2"] = sum(field["plane_displacement_mm2"].get("GND", {}).values())
                    row[prefix + "gnd_max_share"] = max(field["displaced_fraction"].get("GND", {}).values(), default=0)
                # The registration records the new *fill* outside old fills.
                # The preview excludes all original metal, including via lands.
                # Match that denominator, and keep the original quantity explicit.
                rail = evidence["forecast"]["net"]
                layer = evidence["forecast"]["layer"]
                old = union_all([g for n,g,_ in start._shapes[layer] if n==rail])
                new = union_all([g for n,g,_ in finish._shapes[layer] if n==rail])
                zone = union_all(finish.fills[rail][layer])
                row.update(local_net=rail, local_layer=layer, saved_fill_gain_mm2=evidence["added_mm2"],
                           saved_gain_mm2=zone.difference(old).area, new_planar_mm2=new.difference(old).area,
                           first_land_mm2=evidence["contact_mm2"][0], last_land_mm2=evidence["contact_mm2"][1])
            if role == "guarded":
                row.update(forecast(read(files / "batch/report.json"), trial))
            row.update(staged=assignment["staged_sha256"], route=assignment["route_sha256"],
                       variant=trial["id"], version=read(files / "batch/report.json")["solver_version"],
                       warnings=sum(assignment["native"]["drc"]["native"]["warnings"].values()),
                       parent_warnings=sum(before["warnings"].values()),
                       **{k: assignment["counts"].get(k, 0) for k in ("resize", "tracks", "vias", "pours")})
        yield row


def opportunities(board, seed, refs):
    choices = {group: [refs[seed, arm] for arm in names if usable(refs.get((seed, arm)))]
               for group, names in POOLS.items()}
    if choices["all"]:
        check(len({row["case"] for row in choices["all"]}) == 1, "mixed operating cases")
    leaders, contrasts = [], []
    for section, axis in probes(board, HERE, 21) + [("aux", "heat_sensitivity")]:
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


def native_checks(root, board, refs, study_name=None):
    """Keep active, excluded and disabled checks distinct under matched KiCad rules."""
    study = root / "clean" / (study_name or "edit-" + board)
    for (seed, arm), result in sorted(refs.items()):
        folder = study / result["job"]
        receipt = folder / "native.json"
        record = packet(receipt)
        check(record["job"] == result["job"], "different native job")
        for stage, name in (("submitted", "original"), ("refill", "refill"), ("saved", "saved")):
            info = record["result"][name]
            path = folder / "native" / (stage + ".json")
            raw = read(path)
            check(stamp(path) == info["report_sha256"] and raw["kicad_version"] == info["version"]
                  and len(raw["unconnected_items"]) == info["opens"] and raw["ignored_checks"] ==
                  info["ignored"], "different native report")
            row = dict(board=board, seed=seed, arm=arm, stage=stage, saved=result["file_sha"],
                       artifact=result["artifact_sha"], job=result["job"], receipt=stamp(receipt),
                       drc=info["report_sha256"], kicad=info["version"], opens=info["opens"],
                       ignored=" ".join(sorted(item["key"] for item in info["ignored"])))
            for severity in ("warning", "error"):
                for excluded in (False, True):
                    category = ("excluded_" if excluded else "") + severity + "s"
                    items = Counter(v["type"] for v in raw["violations"] if v["severity"] == severity
                                    and bool(v.get("excluded")) == excluded)
                    check(items == info[category], "native category mismatch")
                    row[category] = sum(items.values())
                    row[category + "_by_type"] = " ".join(f"{k}={n}" for k, n in sorted(items.items()))
            yield row


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    root = args.root.resolve()
    verify_plan(root)
    check(snapshot(root / "copper") == lock(), "different prospective choice receipts")
    args.out.mkdir(exist_ok=True, parents=True)
    rows, checks, leaders, contrasts, parity = [], [], [], [], []
    reports = []
    for board in BOARDS:
        assignments, submissions, slots = ledger(root, board)
        refs = cohort(root, board, assignments, submissions, slots)
        reports.extend(native_checks(root, board, refs))
        for seed in SEEDS:
            for parent in PARENTS:
                control = legacy(root, board, seed, parent)
                if parent == "hybrid":
                    check(all(x["status"] in {"same","both absent","no parent"} for x in control),
                          "R20 branch differs from its actual legacy controls. Report these cases separately.")
                parity.extend(control)
            rows.extend(trials(root, board, seed, assignments, refs, slots))
            checks.extend(assessments(board, seed, assignments, refs))
            single, pools = opportunities(board, seed, refs)
            leaders.extend(single)
            contrasts.extend(pools)
    check(len(rows) == len(BOARDS) * len(SEEDS) * (len(ARMS) + 1), "incomplete roster")
    for tag, data in (("trials", rows), ("fields", checks), ("leaders", leaders), ("menus", contrasts),
                      ("parity", parity)):
        write(args.out / ("copper-" + tag + ".csv"), data)
    write(args.out / "copper-checks.csv", reports)
    print("schedule", Counter((r["scheduled"], r["native"]) for r in rows))
    print("distinct generated", len({r["physical"] for r in rows if r["usable"] and r["arm"] != "human"}))
    print("control parity", Counter(r["status"] for r in parity))
    for name, comparisons in (("edit vs own parent", OWN), ("edit vs edit", SIBLINGS)):
        for axis in ("dc_W", "max_drop_V", "sense_V", "concentration_A_mm2", "loop_H",
                     "copper_mutual_H", "victim_F", "thermal_rise_K", "heat_sensitivity"):
            print(name, axis, distinct_counts(checks, comparisons, axis))
    for left, right in MENU_PAIRS:
        print(left, "vs", right, Counter(v["independent"] for v in contrasts
                                         if v["left"] == left and v["right"] == right and v["axis"] == "dc_W"))


if __name__ == "__main__":
    main()
