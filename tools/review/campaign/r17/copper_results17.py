# SPDX-License-Identifier: GPL-3.0-or-later
"""Read saved-copper trials and independent evidence. Never invoke an editor or solver."""

from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
import sys

from copper17 import (BOARDS, HERE, PLAN, ROLES, SEEDS, VERSIONS, WHEELS,
                      bundle, check, digest, location, read, registered, stamp, validate_pair)

sys.path[:0] = [str(HERE.parent / d) for d in ("r14", "r15", "r16")]
from assess15 import eligible, paired, probes, validated, write
from ablate15 import heat
from proof15 import verify
from copper_results import axis_table, compare, csv_rows
from paired_screen14 import pair_interval, relation
from saved_verdict14 import fields

# Hash of the original path-bearing slates, before numerical screening.
REGISTRATION = "f45baa2dbcf8776edbb1f14367f1226a0eaf6142e21ce65bfaf6503f6f8f732c"
# Post-measurement verification of every original portable pair in board, seed, comparison order.
PAIRS = "5049e5de6a6c39bd60a41da3be350a7ba4ddb8c717478648fca5a7fd7f5fee73"
COMPARISONS = (("fit", "r16combined"), ("fit", "r17balanced"), ("r16combined", "r17balanced"))


def key(row):
    return row["seed"], row["arm"]


def confirm_registration(root, board):
    folder = root / "copper/full"
    manifest = folder / (board + ".json")
    registration = folder / (board + ".registration.json")
    packet = read(registration)
    rows, slate = registered(root, board)
    check(read(manifest) == slate and packet == dict(
        board=board, rows=rows, wheels=WHEELS, fieldplan_sha256=PLAN,
        manifest_sha256=stamp(manifest)), "changed slates")
    rollup = folder / "registration.json"
    check(stamp(rollup) == REGISTRATION and
          read(rollup)[registration.name] == stamp(registration), "unregistered slate")
    return {key(r): r for r in rows}, slate


def check_run(base, tag, arm):
    receipt = read(base / (tag + ".run.json"))
    path = base / (tag + ".json")
    check(receipt["output"] == stamp(path) and receipt["binding"]["wheel"] == WHEELS[arm]
          and receipt["status"] in (0, 1), "changed release or report")
    return read(path), receipt["wall_s"]


def portable(root, board, seed, rows):
    work = root / "copper/jobs" / f"{board}-{seed}"
    fit = rows[seed, "fit"]
    source = root / "runner/runs" / f"{board}-{seed}" / "fit"
    check(stamp(source / "result.json") == fit["source_result"], "changed source receipt")
    pairs, ledger = {}, []
    for arm in ROLES:
        base = work / arm
        row = rows[seed, arm]
        old_menu = rows[seed, "r16combined"]["menu"]
        retained = [role for role, old in old_menu.items() if
                    row["menu"].get(role, {}).get("route_sha256") == old["route_sha256"]]
        unique = {v["route_sha256"] for v in row["menu"].values()} - {
            v["route_sha256"] for v in old_menu.values()}
        meta = dict(board=board, seed=seed, arm=arm, version=VERSIONS[arm], status=row["status"],
                    parent=fit.get("sha256"), saved=row.get("sha256"), alias=row.get("alias", ""),
                    same_as_r16_roles=" ".join(row.get("same_as_r16_roles", ())),
                    retained_r16_roles=" ".join(sorted(retained)), new_route_count=len(unique),
                    staged_roles=" ".join(sorted(row["menu"])))
        ledger.append(meta)
        check(read(base / "parent.json") == fit, "different parent")
        if fit["status"] != "saved":
            check(row["status"] == "no draft", "missing draft")
            continue
        check(bundle(base / "board.kicad_pcb") == fit["files"] and
              read(base / "charge.json") == read(HERE / "sources17.json")[board]
              and all(stamp(source / name) == stamp(base / name)
                      for name in ("loads.json", "checks.json", "drc.json")), "different inputs")
        batch, meta["assist_s"] = check_run(base, "direct", arm)
        check(digest(batch) == row["batch_sha256"] and batch["parent_sha256"] == fit["sha256"],
              "unbound options")
        if (base / "batch/batch.json").exists():
            replay, meta["replay_s"] = check_run(base, "replay", arm)
            check(replay == batch == read(base / "batch/batch.json") == read(base / "repeat/batch.json")
                  and digest(read(base / "batch/report.json")) == batch["report_sha256"]
                  == digest(read(base / "repeat/report.json")), "different replay")
            check({trial["role"] for trial in batch["trials"]} == set(row["menu"]), "changed menu")
            for trial in batch["trials"]:
                name = trial["role"]
                rep = base / "repeat" / name
                receipt = read(rep / "receipt.json")
                check(digest(receipt) == trial["receipt_sha256"] == row["menu"][name]["receipt_sha256"]
                      and digest(receipt["routes"]) == row["menu"][name]["route_sha256"]
                      and all(stamp(rep / file) == h for file, h in receipt["files"].items())
                      and stamp(rep / "receipt.json") == stamp(base / "batch" / name / "receipt.json"),
                      "stage replay differs")
        if row["status"] == "no trial":
            check(ROLES[arm] not in row["menu"], "omitted named trial")
            continue
        child = location(root, row)
        saved = child.parent
        check(stamp(saved / "dry.kicad_pcb") == row["staged_sha256"] and
              all(stamp(saved / (label + ".json")) == record["sha256"]
                  for label, record in row["native"].items()), "changed dry or native evidence")
        warnings = row["native"]["drc"]["native"]["warnings"]
        waived = [q["type"] for q in read(saved / "drc.json")["violations"]
                  if q.get("excluded") and q["severity"] == "warning"]
        report = read(base / "batch/report.json")
        v, = [v for v in report["assist"]["variants"] if v["id"] == row["id"]]
        allocation = v.get("allocation_forecast", {})
        forecast = v.get("estimated_reflow", {})
        meta.update(choice=row["id"], kind=v["kind"], warnings=sum(warnings.values()),
                    excluded_warning_types=" ".join(sorted(waived)),
                    warnings_without_exclusions=sum(warnings.values()) - len(waived),
                    route_sha256=row["route_sha256"], staged=row["staged_sha256"],
                    parent_warnings=sum(fit["warnings"].values()), profile=allocation.get("profile"),
                    forecast_lands_available=forecast.get("available"),
                    forecast_new_land_flags=" ".join(sorted(forecast.get("new_flags", ()))),
                    considered=allocation.get("tested"), accepted=allocation.get("accepted"),
                    **{k: row["counts"].get(k, 0) for k in ("resize", "tracks", "vias", "pours")})
        if v.get("estimated_delta_W"):
            meta["forecast_delta_uW"] = 1e6 * sum(v["estimated_delta_W"].values())
        if v.get("estimated_drop_V"):
            meta["forecast_drop_uV"] = 1e6 * max(v["estimated_drop_V"].get(net, original["drop_V"])
                                                for net, original in report["results"].items())
        if row["status"] == "held":
            check(row["native_holds"], "unexplained native hold")
            continue
        attest = read(saved / "attest.json")
        check(attest["refilled"] and digest(attest["routes"]) == row["route_sha256"]
              and attest["board_sha256"] == stamp(child) == row["sha256"], "refill binding")
        pair, meta["screen_s"] = check_run(base, "result", arm)
        validate_pair(base, row, pair)
        meta.update(pair=stamp(base / "result.json"), screen_status=pair["status"],
                    screen_holds=" ".join(sorted(pair["holds"])))
        for name, field in (("reflow_flags", "reflow_flags"), ("pickup_uV", "magnetic_uV/transient")):
            for side, reading in zip(("before", "after"), pair.get("measurements", {}).get(
                    field, [None, None]), strict=True):
                values = reading if isinstance(reading, list) else [reading, reading]
                meta[name + "_" + side + "_low"], meta[name + "_" + side + "_high"] = values
        for side, v in pair.get("signed", {}).get("magnetic_uV/transient", {}).items():
            lo, hi = v if isinstance(v, list) else (v, v)
            meta["signed_pickup_uV_" + side + "_low"] = lo
            meta["signed_pickup_uV_" + side + "_high"] = hi
        pairs["fit", arm] = pair
    if all(rows[seed, a]["status"] == "saved" for a in ROLES):
        pair, seconds = check_run(work / "r17balanced", "sibling", "r17balanced")
        check(pair["solver_version"] == VERSIONS["r17balanced"] and pair["recommended"] is None
              and pair["order"] == ["before", "after"] and pair["board_sha256"] ==
              dict(before=rows[seed, "r16combined"]["sha256"], after=rows[seed, "r17balanced"]["sha256"])
              and all(pair["case_sha256"] == p["case_sha256"] for p in pairs.values()),
              "incorrect sibling comparison")
        pairs[tuple(ROLES)] = pair
        ledger[-1].update(sibling=stamp(work / "r17balanced/sibling.json"), sibling_s=seconds)
    return pairs, ledger


def group(root, board, slate):
    """Match submitted files, rules, native decisions and paired quantities by job."""
    if not slate:
        return {}
    study = root / "grade" / ("edit-" + board)
    plan_path = study.parent / "plan/fieldplan.json"
    plan = read(plan_path)
    manifest = read(study / "manifest.json")
    bindings = {key(s): s for s in slate}
    check(stamp(plan_path) == PLAN and plan["sources"] == digest(read(HERE / "sources17.json"))
          and manifest["manifest_sha256"] == digest(manifest["rows"])
          == read(study / "history/native/0000.json")["manifest"], "referee registration")
    jobs = {}
    for record in manifest["rows"]:
        if record["arm"] == "human":
            continue
        k = key(record)
        check(k in bindings and k not in jobs, "unexpected assignment")
        chosen = bindings[k]
        check(record["board"] == board and record["chosen"] and record["id"] == "automatic" and
              record["lock"]["files"] == bundle(Path(chosen["file"])), "changed artifact")
        packet = validated(study / record["job"] / "native.json")
        check(packet["job"] == record["job"] and packet["code"] == plan["native"], "wrong native check")
        jobs[k] = record, packet["result"]
    check(set(jobs) == set(bindings), "missing grade")
    judge = validated(study / "judgments.json")
    check(judge["fieldplan"] == plan["sha256"] and judge["manifest"] == manifest["manifest_sha256"]
          and judge["file"] == stamp(study.parent / "ref12/rate12.py"), "changed referee")
    records = [r for r in judge["records"] if r["arm"] != "human"]
    result = {}
    for row in records:
        k = key(row)
        m, native = jobs[k]
        check(k not in result and all(row[x] == m[x] for x in
              ("job", "arm", "board", "case", "seed", "id", "chosen")) and
              row["artifact_sha"] == digest(m["lock"]["files"]) and
              row["file_sha"] == bindings[k]["sha256"] and row["case"] == plan["boards"][board]["case"]
              and row["strict"] == native["strict"] and row["issues"] == native["issues"],
              "changed field binding")
        result[k] = row
    check(set(jobs) == set(result), "missing record")
    # Check that both original fit parents were admitted as themselves.
    # Never reuse their placement-study measurements on this edit study.
    path = study.parent / "primary-gates.csv"
    gates = csv_rows(path if path.exists() else study.parent / "gates.csv")
    for (seed, arm), row in result.items():
        if arm == "fit":
            gate, = [r for r in gates if r["board"] == board and r["arm"] == arm and int(r["seed"]) == seed]
            check(gate["sha256"] == row["file_sha"] and gate["strict"] == str(row["strict"]),
                  "different original fit parent or admission")
    if (study / "heat.csv").is_file():
        proof = validated(study / "balance-split.json")
        check(proof["primary"] == judge["manifest"]
              and proof["program"] == stamp(study.parent / "ref12/split_balance12.py")
              and proof["preceding_summary"] == stamp(study / "balance.json"), "changed thermal analysis")
        heat(study, records)
        for r in records:
            extra, = [x for x in proof["records"] if x["job"] == r["job"] and key(x) == key(r)]
            check(extra["artifact"] == r["artifact_sha"] and extra["strict"] == r["strict"]
                  and extra["board"] == board, "wrong thermal trial")
            layer = extra["scopes"].get("paired", {})
            interval = layer.get("secondary")
            if interval and eligible(r):
                check(layer["pitches"] == paired(r)["probe_mm"]
                      and (*layer["pitches"], interval["low"], interval["high"]) == r["aux"],
                      "wrong heat sensitivity")
                r["contact_policy"] = "area-split" if layer["includes_split"] else "area"
            else:
                check("aux" not in r, "unexpected thermal result")
    return result


def compare_supported(pair, before, after, section, axis, mapping):
    """A single displayed solver interval never supersedes the full-method vote."""
    if not __debug__:
        raise RuntimeError("verification needs assertions")
    row = compare(pair, before, after, section, axis, mapping)
    if pair.get("holds"):
        # Keep available raw ranges visible without awarding agreement for a held review.
        row["comparison"] = "screen held"
    sign = row["independent"]
    if sign in ("lower", "higher"):
        better, worse = (after, before) if sign == "lower" else (before, after)
        check(better["case"] == worse["case"] and better["artifact_sha"] != worse["artifact_sha"],
              "not a distinct pair")
        if section == "aux":
            check(better["aux"][:2] == worse["aux"][:2] and better["aux"][3] < worse["aux"][2],
                  "unsupported thermal direction")
        else:
            verify(section, axis, [better], [worse])
    if section != "aux":
        for item, name in ((before, "before"), (after, "after")):
            values = fields(item, section, axis)
            for method, (low, _, high, count) in values.items():
                row[f"{method}_{name}_low"] = low * mapping[2]
                row[f"{method}_{name}_high"] = high * mapping[2]
                row[f"{method}_{name}_count"] = count
    return row


def compare_group(root, board):
    assignments, slate = confirm_registration(root, board)
    ref = group(root, board, slate)
    maps = axis_table(read(HERE / "sources17.json")[board])
    planned = probes(board, HERE, 17) + [("aux", "heat_sensitivity")]
    ledger, results, local, seen = [], [], [], {}
    for seed in SEEDS:
        pairs, menu = portable(root, board, seed, assignments)
        for entry in menu:
            parent = ref.get((seed, "fit"))
            physical = ref.get((seed, entry["arm"]))
            entry.update(parent_strict=eligible(parent), strict=eligible(physical),
                         parent_job=(parent or {}).get("job"), job=(physical or {}).get("job"))
            ledger.append(entry)
        for (first, last) in COMPARISONS:
            before, after = [ref.get((seed, a)) for a in (first, last)]
            pair = pairs.get((first, last))
            status = [assignments[seed, a]["status"] for a in (first, last)]
            meta = dict(board=board, seed=seed, before=first, after=last,
                        before_status=status[0], after_status=status[1],
                        before_strict=eligible(before), after_strict=eligible(after),
                        before_job=(before or {}).get("job"), after_job=(after or {}).get("job"),
                        before_artifact=(before or {}).get("artifact_sha"),
                        after_artifact=(after or {}).get("artifact_sha"),
                        before_file=(before or {}).get("file_sha"), after_file=(after or {}).get("file_sha"))
            if "alias" in status or not before or not after:
                sign = "alias" if "alias" in status else "no pair"
                for section, axis in planned:
                    results.append(dict(meta, section=section, axis=axis, independent=sign,
                                        screen="no pair", comparison="no pair"))
                continue
            check(pair and pair["board_sha256"] == dict(before=before["file_sha"], after=after["file_sha"])
                  and before["case"] == after["case"], "different physical designs")
            signatures = first, last, before["artifact_sha"], after["artifact_sha"]
            check(signatures[2] != signatures[3], "unmarked alias")
            previous = seen.setdefault(signatures, seed)
            meta.update(repeat_of_seed=previous if previous != seed else "",
                        pitch_mm=" ".join(map(str, pair["requested_mm"])),
                        screen_status=pair["status"], screen_holds=" ".join(sorted(pair["holds"])))
            local.append(portable_details(pair, meta))
            for name, target in (("before", before), ("after", after)):
                meta[name + "_paired_mm"] = " ".join(map(str, paired(target).get("probe_mm", ())))
                meta[name + "_fv_mm"] = " ".join(map(str, target["fv_mm"] or ()))
                meta[name + "_fv_complete"] = target["fv_complete"]
            for section, axis in planned:
                row = compare_supported(pair, before, after, section, axis, maps[axis])
                results.append(dict(meta, **row))
    return ledger, results, local


def portable_details(pair, meta):
    """These scopes have no like-for-like independent column."""
    row = dict(meta, wheel=WHEELS[meta["after"]], pair_sha256=digest(pair), case_sha256=pair["case_sha256"])
    row["charge_held"] = " | ".join(
        net + " " + axis for net, entry in pair.get("charge", {}).get("sources", {}).items()
        for axis in entry.get("held", ()))
    row["charge_pitch_mm"] = " | ".join(
        net + " " + " ".join(map(str, entry["pitch_mm"]))
        for net, entry in pair.get("charge", {}).get("sources", {}).items())
    for key, name in (("magnetic_uV/transient", "pickup_uV"), ("mutual_pH/transient", "mutual_pH"),
                      ("shared_uV/transient", "shared_uV"), ("reflow_flags", "land_count")):
        readings = pair.get("measurements", {}).get(key, [None, None])
        before, after = [pair_interval(v) for v in readings]
        row[name + "_direction"] = relation(after, before)
        for side, bounds in (("before", before), ("after", after)):
            row[name + "_" + side + "_low"], row[name + "_" + side + "_high"] = bounds or ("", "")
            signed = pair.get("signed", {}).get(key, {}).get(side)
            if signed is not None:
                values = signed if isinstance(signed, list) else [signed]
                row["signed_" + name + "_" + side + "_low"] = min(values)
                row["signed_" + name + "_" + side + "_high"] = max(values)
    for side in ("before", "after"):
        row["land_warnings_" + side] = " ".join(sorted(pair.get("land_warnings", {}).get(side, ())))
        row["flags_" + side] = " ".join(sorted(pair.get("flags", {}).get(side, {})))
        row["thermal_note_" + side] = pair.get("confirmation", {}).get(side, {}).get("thermal", "")
    return row


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--boards", choices=BOARDS, nargs="+", default=BOARDS)
    args = parser.parse_args()
    check(len(set(args.boards)) == len(args.boards), "repeated board")
    ledger, results, local = [], [], []
    for board in args.boards:
        menu, rows, details = compare_group(args.root.resolve(), board)
        ledger.extend(menu)
        results.extend(rows)
        local.extend(details)
    if set(args.boards) == set(BOARDS):
        ordered = sorted(local, key=lambda r: (BOARDS.index(r["board"]), SEEDS.index(r["seed"]),
                                                COMPARISONS.index((r["before"], r["after"]))))
        check(digest([r["pair_sha256"] for r in ordered]) == PAIRS, "different portable evidence")
    args.out.mkdir(exist_ok=True, parents=True)
    write(args.out / "copper-trials.csv", ledger)
    write(args.out / "copper-fields.csv", results)
    if local:
        write(args.out / "copper-local.csv", local)
    for first, last in COMPARISONS:
        unique = [r for r in results if r["before"] == first and r["after"] == last
                  and not r.get("repeat_of_seed")]
        print(last, "vs", first)
        for name in ("dc_W", "max_drop_V", "sense_V", "copper_mutual_H", "thermal_rise_K",
                     "heat_sensitivity", "victim_F"):
            print(name, Counter(r["independent"] for r in unique if r["axis"].partition("/")[0] == name))


if __name__ == "__main__":
    main()
