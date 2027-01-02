# SPDX-License-Identifier: GPL-3.0-or-later
"""Rebuild the private copper registration and read independent matched results.

Run from the campaign tree. This script never edits or solves a board.
The original registration pins absolute paths. A relocated archive may retain
the original manifests for checking and use --register to emit new slates.
"""
from argparse import ArgumentParser
import csv
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / d) for d in ("r14", "r15")]
from options14 import bundle, read, stamp
from assess15 import direct, eligible, paired, probes, support, validated, write
from ablate15 import heat, thermal
from compare14 import direction, envelope
from paired_screen14 import pair_interval, relation, verdict, probes as mappings

WHEEL = "36fdf790f4b22897113c6eeef02b87cc4c4446fbb11513206070911595b953fd"
PLAN = "d961d6b10bd77328afc827ebd1f97bc19d809407a6048fdd8743ad27bdf2893b"
INSTALLED = "e096998a284e8cdda8b9e330383c14b1fa19c8610b97d2c9f433d517e5331707"
REGISTRATION = "4a8ba6483d704340725220f606fa36a49419faed03399dfaf833e8320e8fcf26"
FV_PROGRAM = "2f711fa6cfed1fbcac8da10f575807ac690d41cfbd1748bd87d21f7bc5cefe2a"
FV_REFERENCE = "f5e810c5d4c405dbf31ab90f0d944672186491cc694903ce2b8f9bfb2a6367d6"
# Analysis-time checksums cover additional displayed axes beyond the
# registered screening CSV. They do not change the original slate.
PAIR_REPORTS = {
    "tone": "b8eb9339e897cacdc4eaf7282548b2205bc344338ca2227ef95d9b88f5df740f",
    "mixer": "d80c06c05bc3688805caf9e2c6837e8c49cde74e258cfe9b078fb227590e6e31",
    "sampler": "de2362e3bfc032fd549a7240e8ff62a01c810a1c7a1db466d225d751dec3f266",
    "bipolar": "71999b1e906609079b9d6c1316d9b1bc506cba383baac5868a47122c194bfd6f",
}
DIAGNOSTIC = {"bipolar", "mixer"}
SEED = 23017


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def csv_rows(path):
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, allow_nan=False,
                             separators=(",", ":")).encode()).hexdigest()


def save(path, value):
    with path.open("x", encoding="utf-8", newline="\n") as f:
        json.dump(value, f, sort_keys=True, indent=2, allow_nan=False)
        f.write("\n")


def verify_child(folder, trial, record, row, case):
    role = row["trial"]
    child = folder / "batch" / role
    replay = folder / "replay" / role
    receipt = read(child / "receipt.json")
    attested = read(child / "attest.json")
    check((trial["role"], trial["id"], trial["board"]) ==
          (role, row["variant"], role + "/board.kicad_pcb"), "trial identity")
    check(digest(receipt) == trial["receipt_sha256"] and
          stamp(child / "receipt.json") == stamp(replay / "receipt.json"), "changed receipt")
    check(receipt["board_sha256"] == row["staged_sha256"] == stamp(child / "dry.kicad_pcb")
          and all(stamp(replay / name) == h for name, h in receipt["files"].items()),
          "dry replay mismatch")
    check(attested["refilled"] and attested["board_sha256"] == row["saved_sha256"]
          and receipt["routes"] == attested["routes"], "stale attestation")
    pair = record["results"][role]
    staged = pair["staged"]
    check(pair["case_sha256"] == case == row["pair_case_sha256"]
          and pair["order"] == ["before", "after"] and pair["status"] == "screen_only"
          and pair["board_sha256"] == dict(before=row["parent_sha256"], after=row["saved_sha256"])
          and staged["routes_matched"] and staged["relative_to_before"] and staged["design_matched"]
          and set(staged["inputs_matched"]) == {"loads", "checks", "charge"}
          and staged["receipt_sha256"] == trial["receipt_sha256"], "unbound pair")
    return child / "board.kicad_pcb"


def slates(root):
    """Verify the frozen identities, native sidecars, case and dry staging replay."""
    folder = root / "copper"
    plan = root / "grade/plan"
    rows = csv_rows(folder / "fresh.csv")
    check(len(rows) == 11 and rows == csv_rows(HERE / "copper.csv"), "different screening ledger")
    refs = {r["board"]: r["files"] for r in read(plan / "humans.json") if r["seed"] == SEED}
    sources = read(HERE / "sources16.json")
    check(set(refs) == set(sources) and stamp(plan / "fieldplan.json") == PLAN, "plan mismatch")
    for b, files in sorted(refs.items()):
        base = folder / b
        raw = root / "runner/runs" / f"{b}-{SEED}" / "capacity"
        parent = read(base / "parent.json")
        batch = read(base / "batch/batch.json")
        check(stamp(base / "result.json") == PAIR_REPORTS[b], "changed portable comparison")
        result = read(base / "result.json")
        rows_b = [r for r in rows if r["board"] == b]
        roles = ["width", "combined"] + ([] if b == "sampler" else ["quiet"])
        check([r["trial"] for r in rows_b] == roles and set(roles) == set(result["results"])
              and not batch["holds"] and not result["holds"] and result["recommended"] is None,
              "changed shortlist")
        check(parent["wheel"] == WHEEL and stamp(raw / "result.json") == parent["source_result"]
              and parent["sha256"] == batch["parent_sha256"] == result["parent_sha256"]
              and all(stamp(base / k) == stamp(raw / k) == h for k, h in parent["files"].items()),
              "changed routed input")
        check(all(stamp(base / "batch" / n) == stamp(base / "replay" / n)
                  for n in ("batch.json", "report.json"))
              and batch["report_sha256"] == digest(read(base / "batch/report.json"))
              and sources[b] == read(base / "charge.json"), "different offers or sources")
        case = digest(dict(loads=read(base / "loads.json"), checks=read(base / "checks.json"),
                           sources=sources[b], intent=None, film=None))
        items = [("capacity", base / "board.kicad_pcb", parent["sha256"])]
        for row, trial in zip(rows_b, batch["trials"], strict=True):
            check(row["arm"] == "capacity" and int(row["seed"]) == SEED
                  and row["parent_sha256"] == parent["sha256"]
                  and row["batch_sha256"] == digest(batch) == result["batch_sha256"],
                  "mismatched enrollment")
            pcb = verify_child(base, trial, result, row, case)
            items.append((row["trial"], pcb, row["saved_sha256"]))
        slate = []
        for arm, pcb, h in items:
            check(bundle(pcb) == {**files, ".kicad_pcb": h}, "PCB or project sidecar mismatch")
            slate.append(dict(board=b, seed=SEED, arm=arm, file=str(pcb), sha256=h))
        check(len({r["sha256"] for r in slate}) == len(slate), "duplicate drawing")
        yield b, slate, result


def registration(root, out=None):
    """With no output specified, verify the original manifests even after relocation."""
    target = out or root / "copper/full"
    if out:
        out.mkdir()
    else:
        check(stamp(target / "registration.json") == REGISTRATION, "unregistered copper study")
    records = []
    studies = {}
    for b, slate, result in slates(root):
        path = target / (b + ".json")
        if out:
            save(path, slate)
        else:
            for old, new in zip(read(path), slate, strict=True):
                rel = Path(new["file"]).relative_to(root / "copper")
                check(Path(old["file"]).parts[-len(rel.parts):] == rel.parts
                      and {**old, "file": new["file"]} == new, "different registered files")
        records.append(dict(board=b, seed=SEED, roles=[x["arm"] for x in slate],
                            batch_sha256=result["batch_sha256"], manifest_sha256=stamp(path)))
        studies[b] = slate, result
    meta = dict(rows=records, wheel_sha256=WHEEL, fieldplan_sha256=PLAN,
                results_sha256=stamp(root / "copper/fresh.csv"))
    if out:
        save(out / "registration.json", meta)
    else:
        check(read(target / "registration.json") == meta, "changed slates")
    return studies


def native(study, slate, expected_plan):
    """Bind native receipts to the original drawings and program, including holds."""
    plan = study.parent / "plan/fieldplan.json"
    manifest = read(study / "manifest.json")
    rows = manifest["rows"]
    check(stamp(plan) == expected_plan and manifest["manifest_sha256"] == digest(rows)
          == read(study / "history/native/0000.json")["manifest"], "native registration")
    entries = [x for x in rows if x["arm"] != "human"]
    info = {}
    for m, target in zip(entries, slate, strict=True):
        check(all(m[k] == target[k] for k in ("board", "seed", "arm")) and m["chosen"]
              and m["id"] == "automatic" and m["lock"]["files"] == bundle(Path(target["file"])),
              "different physical trial")
        job = m["job"]
        packet = validated(study / job / "native.json")
        check(packet["job"] == job and packet["code"] == read(plan)["native"],
              "native program or job")
        info[m["arm"]] = m, packet["result"]
    return info


def identity(primary, installed, export, slate):
    """Require the separate layerproof12 witness, keeping the primary failed."""
    check(all(stamp(primary / x) == stamp(installed / x) for x in ("audit.json", "manifest.json")),
          "different installed-layer files")
    proof = csv_rows(export / "installed" / installed.name / "identity.csv")
    jobs = {x["arm"]: x["job"] for x in read(primary / "manifest.json")["rows"]}
    for x in slate:
        row, = [r for r in proof if r["arm"] == x["arm"]]
        job = row["job"]
        check(job == jobs[x["arm"]] and row["study"] == installed.name and row["board"] == x["board"]
              and row["sha256"] == x["sha256"] and int(row["seed"]) == SEED
              and row["raw"] == "False" and all(row[k] == "True" for k in
                  ("installed", "checked", "equivalent", "only_issue")),
              "unverified active-layer identity")
        for folder, key in ((primary, "primary_receipt"), (installed, "diagnostic_receipt")):
            check(row[key] == stamp(folder / job / "native.json"), "different native witness")


def sensitivities(study, judge, rows):
    proof = validated(study / "balance-split.json")
    check(proof["primary"] == judge["manifest"]
          and proof["program"] == stamp(study.parent / "ref12/split_balance12.py")
          and proof["preceding_summary"] == stamp(study / "balance.json"), "different heat study")
    heat(study, rows)
    for r in rows:
        q, = [x for x in proof["records"] if x["job"] == r["job"] and x["arm"] == r["arm"]]
        check(q["artifact"] == r["artifact_sha"] and q["strict"] == r["strict"]
              and q["seed"] == SEED and q["board"] == r["board"], "mismatched heat evidence")
        scope = q["scopes"].get("paired", {})
        data = scope.get("secondary")
        if eligible(r) and data:
            check(scope["pitches"] == paired(r)["probe_mm"]
                  and (*scope["pitches"], data["low"], data["high"]) == r["aux"],
                  "heat table disagrees with bound packet")
            r["contact_policy"] = "area-split" if scope["includes_split"] else "area"
        else:
            check("aux" not in r, "unsupported thermal comparison")


def read_group(root, board, slate, export):
    primary = root / "grade" / ("edit-" + board)
    study = primary
    info = native(primary, slate, PLAN)
    if board in DIAGNOSTIC:
        check(all(not x["strict"] and x["issues"] == ["submitted parts", "refilled parts"]
                  for _, x in info.values()), "different primary hold")
        study = root / "installed" / primary.name
        info = native(study, slate, INSTALLED)
        identity(primary, study, export, slate)
    judge = validated(study / "judgments.json")
    plan = read(study.parent / "plan/fieldplan.json")
    check(judge["fieldplan"] == plan["sha256"]
          and judge["file"] == stamp(study.parent / "ref12/rate12.py")
          and plan["sources"] == digest(read(HERE / "sources16.json"))
          and judge["manifest"] == read(study / "manifest.json")["manifest_sha256"],
          "different judge registration")
    rows = [x for x in judge["records"] if x["arm"] != "human"]
    check(len({x["case"] for x in rows}) == 1 and len(rows) == len(info)
          and len({x["artifact_sha"] for x in rows}) == len(rows), "mixed or aliased cohort")
    for r in rows:
        m, packet = info[r["arm"]]
        check(all(r[k] == m[k] for k in ("job", "arm", "board", "case", "seed", "id", "chosen"))
              and r["artifact_sha"] == digest(m["lock"]["files"])
              and r["file_sha"] == m["lock"]["files"][".kicad_pcb"]
              and r["strict"] == packet["strict"] and r["issues"] == packet["issues"],
              "unbound field record")
        check(r["case"] == plan["boards"][board]["case"],
              "changed physical case")
    sensitivities(study, judge, rows)
    result = {r["arm"]: r for r in rows}
    # The placement comparison can choose different mesh support. Reuse only its identity.
    for work in {primary.parent, study.parent}:
        old, = [r for r in csv_rows(work / "primary-gates.csv") if r["board"] == board
                and r["arm"] == "capacity" and int(r["seed"]) == SEED]
        gate = board not in DIAGNOSTIC or work.name == "installed"
        check(old["sha256"] == result["capacity"]["file_sha"] and old["strict"] == str(gate),
              "different original parent")
    return study, result


FV_AXES = ("dc_W", "max_drop_V", "sense_V/reference")
FV_MODELS = {"wall", "land", "overlay_wall", "overlay_land"}


def supplemental_fv(study, record):
    """Sampler only. These observations may never complete a missing paired field."""
    path = study / record["job"] / "fv-active.json"
    packet = validated(path)
    binding = packet["binding"]
    check(study.name == "edit-sampler" and binding["job"] == record["job"]
          and binding["script"] == FV_PROGRAM and binding["reference"] == FV_REFERENCE
          and binding["fieldplan"] == PLAN and packet["dc"]["pitches_mm"] == [0.15, 0.125],
          "unexpected FV replay")
    if not packet["dc"]["complete"]:
        return {}
    axes = packet["axes"]
    out = {k: axes[k] for k in FV_AXES[:2]}
    out["sense_V/reference"] = axes["sense_V"]["reference"]
    for name, methods in out.items():
        check(set(methods) == FV_MODELS and all(v["count"] == 4 for v in methods.values()),
              "missing FV checks")
        supplied = {"measurements": {"paired": {"axes": {name: methods}}}}
        out[name] = envelope([supplied], "axes", name)
    return out


def axis_table(source):
    """Report in screen units, with explicit local and reference axis names."""
    table = {k: (name, method, scale) for name, k, method, scale in mappings(source)}
    table["thermal_rise_K"] = "board_K", "steady", 1.
    table["heat_sensitivity"] = "board_K", "area", 1.
    net = source["sources"][0]["net"]
    table["to_reference_F/" + net] = net + ":reference_pF", "panel", 1e12
    table["other_F/" + net] = "", "panel", 1e12
    return table


def observed(pair, name):
    if not name:
        return None, None
    if ":" in name:
        net, key = name.split(":", 1)
        column = pair["charge"]["sources"][net]
        item = column.get("axes", {}).get(key)
        if not item:
            return None, None
        before, after = map(pair_interval, item["ranges"])
        check(item["direction"] == relation(after, before), "inconsistent displayed charge")
    else:
        before, after = map(pair_interval, pair["measurements"].get(name, [None, None]))
    return before, after


def two(values, scale=1.):
    return (values[0] * scale, values[-1] * scale) if values else ("", "")


def signed_screen(pair, name, side):
    v = pair.get("signed", {}).get(name, {}).get(side)
    return (v, v) if not isinstance(v, list) else (min(v), max(v))


def signed_field(record, key, scale):
    # The independent magnetic comparison excludes the ideal component closures.
    key = "signed_" + key.replace("sense_V/", "tap_V/", 1)
    value = envelope([record], "extra", key).get("peec")
    return two(value[:3] if value else None, scale)


def compare(pair, before, after, section, key, mapping):
    name, method, scale = mapping
    local = observed(pair, name)
    screen = relation(local[1], local[0])
    matched = eligible(before) and eligible(after)
    refs = (before, after)
    if not matched:
        result = "no pair"
    elif section == "aux":
        result = thermal([after], [before])
    else:
        result = direct(after, before, section, key)
    if section == "aux":
        ranges = [r.get("aux", ())[2:] for r in refs]
        methods = [r.get("contact_policy", "") for r in refs]
        method = "/".join(methods) if methods[0] != methods[1] else methods[0]
        single = result
        votes = ""
    else:
        sets = [envelope([r], section, key) for r in refs]
        ranges = [v.get(method, ())[:3] for v in sets]
        grid = support(paired(before))
        required = 4 if key.startswith("victim_F/") else 2
        ok = (matched and grid and grid == support(paired(after)) and all(ranges)
              and all(group[method][3] == required for group in sets))
        single = direction({method: sets[1][method]}, {method: sets[0][method]}) if ok else "missing"
        votes = ""
        if result == "mixed":
            votes = " | ".join(k + " " + direction({k: sets[1][k]}, {k: sets[0][k]})
                               for k in sorted(sets[1]))
    units = {"dc_W": "uW", "max_drop_V": "uV", "sense_V": "uV", "loop_H": "nH",
             "copper_mutual_H": "pH", "loop_area_mm2": "mm2", "shared_ohm": "uohm",
             "concentration_A_mm2": "A/mm2", "thermal_rise_K": "K", "heat_sensitivity": "K"}
    unit = "pF" if section == "electric" else units[key.partition("/")[0]]
    display = "charge/" + name if name and section == "electric" else name
    out = dict(section=section, axis=key, unit=unit, screen_axis=display, field_scale=scale,
               screen=screen, independent=result,
               comparison=verdict(screen, result) if matched else "no pair",
               shown_method=method, shown_direction=single, mixed_methods=votes)
    for index, side in enumerate(("before", "after")):
        for label, endpoints in (
                ("screen", two(local[index])),
                ("shown", two(ranges[index], scale)),
                ("screen_signed", signed_screen(pair, name, side)),
                ("shown_signed", signed_field(refs[index], key, scale))):
            out[f"{label}_{side}_low"], out[f"{label}_{side}_high"] = endpoints
    return out


def analyze(root, export, boards=()):
    studies = registration(root)
    for b, (slate, batch) in studies.items():
        if boards and b not in boards:
            continue
        study, rows = read_group(root, b, slate, export)
        ref = rows["capacity"]
        extra = {a: supplemental_fv(study, r) for a, r in rows.items()} if b == "sampler" else {}
        maps = axis_table(read(HERE / "sources16.json")[b])
        for item in slate[1:]:
            arm = item["arm"]
            r = rows[arm]
            pair = batch["results"][arm]
            meta = dict(board=b, seed=SEED, trial=arm, cohort="installed" if b in DIAGNOSTIC else "strict",
                        parent_file=ref["file_sha"], child_file=r["file_sha"],
                        parent_job=ref["job"], child_job=r["job"],
                        parent_artifact=ref["artifact_sha"], child_artifact=r["artifact_sha"],
                        parent_paired_mm=" ".join(map(str, paired(ref).get("probe_mm", ()))),
                        paired_mm=" ".join(map(str, paired(r).get("probe_mm", ()))),
                        parent_fv_mm=" ".join(map(str, ref["fv_mm"] or ())),
                        fv_mm=" ".join(map(str, r["fv_mm"] or ())),
                        fv_complete=ref["fv_complete"] and r["fv_complete"])
            for section, key in probes(b, HERE, 16) + [("aux", "heat_sensitivity")]:
                row = compare(pair, ref, r, section, key, maps[key])
                if extra and key in FV_AXES:
                    row.update(supplement(extra["capacity"].get(key), extra[arm].get(key),
                                          row["field_scale"]))
                yield dict(meta, **row)


def supplement(parent, child, factor):
    """Keep the extra FV vote separate, with a pooled range only for display."""
    data = dict(extra_fv_mm="0.15 0.125", extra_fv=direction(child, parent))
    for side, methods in (("before", parent), ("after", child)):
        if methods:
            data["extra_fv_" + side + "_low"] = factor * min(x[0] for x in methods.values())
            data["extra_fv_" + side + "_high"] = factor * max(x[2] for x in methods.values())
            data["wall_" + side + "_low"] = factor * methods["wall"][0]
            data["wall_" + side + "_high"] = factor * methods["wall"][2]
    return data


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    modes = p.add_mutually_exclusive_group(required=True)
    modes.add_argument("--register", type=Path, help="new private directory for replay manifests")
    modes.add_argument("--verify", action="store_true", help="verify frozen slates only")
    modes.add_argument("--out", type=Path, help="new comparison CSV")
    p.add_argument("--exports", type=Path, help="R16 export root containing installed witnesses")
    p.add_argument("--board", action="append", choices=("tone", "sampler", "mixer", "bipolar"))
    a = p.parse_args()
    if a.out:
        if (not a.board or DIAGNOSTIC.intersection(a.board)) and not a.exports:
            p.error("the installed-layer comparison requires --exports")
        data = list(analyze(a.root.resolve(), a.exports, a.board))
        write(a.out, data)
        print(len(data), stamp(a.out))
    else:
        registration(a.root.resolve(), a.register)
        print(stamp((a.register or a.root / "copper/full") / "registration.json"))
