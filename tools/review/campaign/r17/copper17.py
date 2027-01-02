# SPDX-License-Identifier: GPL-3.0-or-later
"""Preselected copper edits on the same routed R16 fit draft, no new layout search."""

from argparse import ArgumentParser
from hashlib import sha256
import json
import os
from pathlib import Path
from shutil import copyfile
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
BOARDS = ("light", "logic", "valve", "buffer")
PLAN = "5fc93363a0fcd9baf5756cccf57c44c3eac9b274c33ff53d3ad4a0c9bcbcfd2a"
SEEDS = (19531, 47221)
ROLES = {"r16combined": "combined", "r17balanced": "balanced"}
WHEELS = {
    "r16combined": "852113352a4ce9f08fff27922d3009ef904e152e820187b6eb98474d0dc9fb0c",
    "r17balanced": "32850f7fe7bbb277a9541782d6cefa2a14af44b00438115a30cc64008755a205",
}
VERSIONS = dict(r16combined="0.14.1", r17balanced="0.15.0")
INPUTS = ["--loads", "loads.json", "--checks", "checks.json", "--charge", "charge.json"]


def check(condition, reason):
    if not condition:
        raise ValueError(reason)


def read(p):
    return json.loads(p.read_bytes())


def stamp(p):
    return sha256(p.read_bytes()).hexdigest()


def digest(data):
    return sha256(json.dumps(data, allow_nan=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def save(path, obj):
    if path.is_file():
        check(read(path) == obj, "changed " + path.name)
        return
    with path.open("x", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, sort_keys=True, allow_nan=False, indent=2)
        f.write("\n")


def bundle(board):
    return {ext: stamp(board.with_suffix(ext)) for ext in (".kicad_pcb", ".kicad_pro", ".kicad_dru")
            if board.with_suffix(ext).is_file()}


def wheel(root, arm):
    path = root / "copper/wheels" / ("haslam_review-" + VERSIONS[arm] + "-py3-none-any.whl")
    check(stamp(path) == WHEELS[arm], "changed portable release")
    return path


def copy_verified(src, dst):
    if not dst.exists():
        copyfile(src, dst)
    check(stamp(src) == stamp(dst), "changed " + src.name)


def draft(root, board, seed):
    """Only the common fit branch is eligible, under its original inputs."""
    key = f"{board}-{seed}"
    folder = root / "runner/runs" / key / "fit"
    entry = read(root / "runner/common/inputs.json")[key]
    raw = read(folder / "result.json")
    spec = dict(board=board, seed=seed, arm="fit", source_result=stamp(folder / "result.json"))
    check(raw["source_intact"] and raw["seed"] == seed and raw["name"] == board
          and raw["arm"] == "layout"
          and raw["start_sha256"] == entry["pcb"] == stamp(folder / "start.kicad_pcb")
          and raw["planner_sha256"] == WHEELS["r16combined"], "different fit draft")
    if raw["status"] != "measured" or raw.get("opens") != 0 or raw.get("errors") != {}:
        return folder, dict(spec, status="unavailable", outcome=raw["status"])
    pcb = folder / "board.kicad_pcb"
    check(stamp(pcb) == raw["sha256"] == read(folder / "measured.json")["board_sha256"],
          "different fit artifact")
    for field in ("loads", "checks"):
        check(read(folder / (field + ".json")) == read(folder / "layout.json")["inputs"][field],
              "different " + field)
    enrolled = Path(entry["data"])
    check(read(folder / "checks.json")["heat"] == read(enrolled / "thermal.json"), "heat changed")
    expected = {**bundle(enrolled / "start.kicad_pcb"), ".kicad_pcb": raw["sha256"]}
    check(bundle(pcb) == expected, "different project sidecars")
    from haslam_review.review.attempt import read_attempt
    drc = read_attempt(folder / "drc.json")
    if drc["holds"]:
        return folder, dict(spec, status="unavailable", outcome=drc["holds"])
    return folder, dict(spec, status="saved", sha256=raw["sha256"], files=expected,
                        warnings=drc["native"]["warnings"])


def launch(folder, tag, binary, *args):
    """Keep original output, timings and refusals. Do not replace an earlier attempt."""
    run = folder / (tag + ".run.json")
    path = folder / (tag + ".json")
    command = [sys.executable, "-B", "-m", "haslam_review.review", *map(str, args)]
    binding = dict(wheel=stamp(binary), args=command[3:], hash_seed=41 if tag == "replay" else 7)
    if not run.exists():
        start = time.monotonic()
        env = dict(os.environ, PYTHONPATH=str(binary), PYTHONHASHSEED=str(binding["hash_seed"]))
        with path.open("xb") as out, (folder / (tag + ".err")).open("xb") as err:
            rc = subprocess.run(command, cwd=folder, env=env, stdout=out, stderr=err).returncode
        save(run, dict(binding=binding, status=rc, wall_s=time.monotonic() - start, output=stamp(path)))
    info = read(run)
    check(info["binding"] == binding and info["output"] == stamp(path)
          and info["status"] in (0, 1), "unverified " + tag)
    return read(path)


def prepare(root, board, seed, arm):
    src, parent = draft(root, board, seed)
    work = root / "copper/jobs" / f"{board}-{seed}" / arm
    work.mkdir(parents=True, exist_ok=True)
    save(work / "parent.json", parent)
    if parent["status"] != "saved":
        return work, None
    for name in ["checks.json", "loads.json", "drc.json", *["board" + k for k in parent["files"]]]:
        copy_verified(src / name, work / name)
    charge = read(HERE / "sources17.json")[board]
    save(work / "charge.json", charge)
    binary = wheel(root, arm)
    first = launch(work, "direct", binary, "board.kicad_pcb", "--assist", "--stage", "batch",
                   "--pitch", "auto", "--refine", *INPUTS)
    check(first["parent_sha256"] == parent["sha256"], "draft mismatch")
    if not first["trials"] and not (work / "batch/batch.json").is_file():
        check(first["status"] == "held", "unexplained empty draft")
        return work, first
    second = launch(work, "replay", binary, "board.kicad_pcb", "--report", "batch/report.json",
                    "--variant", "all", "--stage", "repeat")
    check(first == second == read(work / "batch/batch.json") == read(work / "repeat/batch.json"),
          "staging replay mismatch")
    for name in ("report.json", "batch.json"):
        check(stamp(work / "batch" / name) == stamp(work / "repeat" / name), "changed " + name)
    report = read(work / "batch/report.json")
    check(report["solver_version"] == VERSIONS[arm] and report["board_sha256"] == parent["sha256"]
          and report["assist"]["charge_request"] == charge and digest(report) == first["report_sha256"],
          "invalid assistance binding")
    for trial in first["trials"]:
        folder = work / "batch" / trial["role"]
        replica = work / "repeat" / trial["role"]
        receipt = read(folder / "receipt.json")
        check(digest(receipt) == trial["receipt_sha256"]
              and receipt["parent_sha256"] == parent["sha256"]
              and stamp(folder / "receipt.json") == stamp(replica / "receipt.json")
              and all(stamp(replica / name) == v for name, v in receipt["files"].items()),
              "changed stage receipt")
        for name, sha in receipt["files"].items():
            dry = folder / ("dry.kicad_pcb" if name == "board.kicad_pcb" and
                            (folder / "dry.kicad_pcb").exists() else name)
            check(stamp(dry) == sha, "different staged board or rules")
    return work, first


def native(folder, cli):
    """Refill just one specified trial, never the draft or other proposals."""
    from haslam_review.review.attempt import read_attempt
    pcb = folder / "board.kicad_pcb"
    dry = folder / "dry.kicad_pcb"
    before = read(folder / "receipt.json")
    if not dry.exists():
        check(stamp(pcb) == before["board_sha256"], "wrong dry board")
        copy_verified(pcb, dry)
        for key, opts in [("refill", ["--refill-zones", "--save-board"]), ("drc", [])]:
            cmd = [str(cli), "pcb", "drc", "--format", "json", "--severity-all",
                   *opts, "--output", key + ".json", pcb.name]
            with (folder / (key + ".log")).open("xb") as f:
                subprocess.run(cmd, cwd=folder, stdout=f, stderr=subprocess.STDOUT, check=True)
    check(stamp(dry) == before["board_sha256"], "changed dry board")
    files = {name: h for name, h in before["files"].items() if name != pcb.name}
    check(all(stamp(folder / k) == h for k, h in files.items()), "rule file differs")
    reports = {}
    for key in ("refill", "drc"):
        f = folder / (key + ".json")
        drc = read_attempt(f)
        reports[key] = dict(sha256=stamp(f), holds=drc["holds"], native=drc["native"])
    return reports


def select(root, board, seed, arm, cli):
    """Fixed role only. Preserve absences, route aliases, native holds and all dry options."""
    from haslam_review.review import realization
    from haslam_review.review.dc import Snapshot
    work, batch = prepare(root, board, seed, arm)
    parent = read(work / "parent.json")
    role = ROLES[arm]
    row = dict(board=board, seed=seed, arm=arm, role=role, parent_sha256=parent.get("sha256"),
               sha256=None, menu={}, status="no draft")
    if batch is None:
        return row
    row.update(status="no trial", batch_sha256=digest(batch), holds=batch.get("holds", {}))
    for trial in batch["trials"]:
        k = trial["role"]
        receipt = read(work / "batch" / k / "receipt.json")
        check(k not in row["menu"] and receipt["variant"] == trial["id"], "trial identity")
        row["menu"][k] = dict(id=trial["id"], route_sha256=digest(receipt["routes"]),
                              counts=trial["counts"], receipt_sha256=trial["receipt_sha256"])
    if role not in row["menu"]:
        return row
    row.update(row["menu"][role], pitch_mm=batch["pitch_mm"])
    folder = work / "batch" / role
    receipt = read(folder / "receipt.json")
    before = Snapshot(work / "board.kicad_pcb")
    row["parent_route_sha256"] = digest(realization.receipt(realization.inventory(before.board)))
    row["staged_sha256"] = receipt["board_sha256"]
    row["native"] = native(folder, cli)
    pcb = folder / "board.kicad_pcb"
    row.update(sha256=stamp(pcb), files=bundle(pcb))
    check(row["files"] == {**parent["files"], ".kicad_pcb": row["sha256"]}, "rule files changed")
    held = [k for k, record in row["native"].items() if record["holds"]]
    try:
        saved = Snapshot(pcb)
        realization.require(saved.board, receipt["routes"])
        check(realization.placement(before.board) == realization.placement(saved.board)
              == receipt["context"]["placement_sha256"], "placement changed")
        check(all(z.status == "saved_unverified" for z in saved.saved.layers), "unresolved fill")
        check(saved.saved.board_sha256 == row["sha256"], "stale saved board")
        save(folder / "attest.json",
             dict(producer="KiCad CLI 10.0.9 pcb drc --refill-zones --save-board", refilled=True,
                  board_sha256=row["sha256"], fill_inputs_sha256=digest(saved.saved.inputs),
                  routes=receipt["routes"]))
    except ValueError as exc:
        held.append(str(exc))
    row.update(status="held" if held else "saved", native_holds=held)
    return row


def mark_aliases(rows):
    """No second vote for equal route inventories on the same parent."""
    fit, old, new = rows
    check((fit["arm"], old["arm"], new["arm"]) == ("fit", *ROLES), "role ordering")
    seen = {}
    for row in (old, new):
        if row["status"] != "saved":
            continue
        check(row["parent_sha256"] == fit["sha256"], "different parents")
        key = row["route_sha256"]
        if key == row["parent_route_sha256"]:
            row.update(status="alias", alias="fit")
        elif key in seen:
            row.update(status="alias", alias=seen[key])
        else:
            seen[key] = row["arm"]
    if "route_sha256" in new:
        new["same_as_r16_roles"] = sorted(
            name for name, menu in old["menu"].items()
            if menu["route_sha256"] == new["route_sha256"])
    return rows


def stage(root, board, seed, cli):
    version = subprocess.check_output([str(cli), "version"], text=True).strip()
    check(version == "10.0.9", "different native editor")
    _, fit = draft(root, board, seed)
    rows = mark_aliases([fit] + [select(root, board, seed, arm, cli) for arm in ROLES])
    save(root / "copper/jobs" / f"{board}-{seed}" / "selection.json", rows)
    for row in rows:
        print(board, seed, row["arm"], row["status"], row.get("counts"), row.get("same_as_r16_roles"))


def location(root, row):
    key = f'{row["board"]}-{row["seed"]}'
    if row["arm"] == "fit":
        return root / "runner/runs" / key / "fit/board.kicad_pcb"
    return root / "copper/jobs" / key / row["arm"] / "batch" / row["role"] / "board.kicad_pcb"


def registered(root, board):
    rows, manifest = [], []
    ledger = root / "copper/jobs"
    for seed in SEEDS:
        selected = read(ledger / f"{board}-{seed}" / "selection.json")
        check([r["arm"] for r in selected] == ["fit", *ROLES], "wrong assignments")
        for row in selected:
            check((row["board"], row["seed"]) == (board, seed), "wrong board")
            rows.append(row)
            if row["status"] != "saved":
                continue
            pcb = location(root, row)
            check(row["files"] == bundle(pcb) and stamp(pcb) == row["sha256"], "different saved files")
            manifest.append(dict(board=board, seed=seed, arm=row["arm"], file=str(pcb), sha256=row["sha256"]))
    return rows, manifest


def register(root, board):
    folder = root / "copper/full"
    folder.mkdir(exist_ok=True)
    plan = root / "grade/plan"
    check(stamp(plan / "fieldplan.json") == PLAN and
          read(plan / "sources.json") == read(HERE / "sources17.json"), "different plan or sources")
    rows, manifest = registered(root, board)
    slate = folder / (board + ".json")
    record = folder / (board + ".registration.json")
    save(slate, manifest)
    save(record, dict(board=board, rows=rows, wheels=WHEELS, fieldplan_sha256=stamp(plan / "fieldplan.json"),
                      manifest_sha256=stamp(slate)))
    print(record.name, stamp(record), len(manifest), "assigned files")
    records = [folder / (name + ".registration.json") for name in BOARDS]
    if all(p.exists() for p in records):
        save(folder / "registration.json", {p.name: stamp(p) for p in records})
        print("registration.json", stamp(folder / "registration.json"))


def screen(root, board, seed):
    """Replay the paired saved-board comparison separately from numerical grading."""
    work = root / "copper/jobs" / f"{board}-{seed}"
    for row in read(work / "selection.json")[1:]:
        if row["status"] not in ("saved", "alias"):
            continue
        arm = row["arm"]
        base = work / arm
        child = location(root, row)
        check(bundle(child) == row["files"], "different saved file")
        f = child.parent.relative_to(base)
        result = launch(base, "result", wheel(root, arm), f / child.name,
                        "--before", "board.kicad_pcb", "--tradeoffs", "--receipt", f / "receipt.json",
                        "--refill-record", f / "attest.json", "--pitch", row["pitch_mm"], "--refine", *INPUTS)
        validate_pair(base, row, result)
        print(board, seed, arm, result["status"], list(result["holds"]))


def sibling(root, board, seed):
    """Use a common portable solver on the two saved siblings, with no inherited deltas."""
    work = root / "copper/jobs" / f"{board}-{seed}"
    _, old, new = read(work / "selection.json")
    if any(row["status"] != "saved" for row in (old, new)):
        return
    before, after = [location(root, row) for row in (old, new)]
    for path, row in ((before, old), (after, new)):
        check(bundle(path) == row["files"], "changed sibling file")
        check(read(path.parent / "attest.json")["board_sha256"] == row["sha256"], "changed refill")
    base = work / new["arm"]
    for name in ("checks.json", "loads.json", "charge.json", "parent.json"):
        check(stamp(work / old["arm"] / name) == stamp(base / name), "changed test inputs")
    # The balanced option was staged from fit, not from combined. Check both staging
    # receipts through screen() and use an ordinary pair here, never a false lineage.
    child = after.relative_to(base)
    result = launch(base, "sibling", wheel(root, new["arm"]), child,
                    "--before", os.path.relpath(before, base), "--tradeoffs",
                    "--refill-record", child.parent / "attest.json", "--pitch", "auto", "--refine", *INPUTS)
    check(result["solver_version"] == VERSIONS[new["arm"]] and result["recommended"] is None
          and result["board_sha256"] == dict(before=old["sha256"], after=new["sha256"])
          and result["case_sha256"] == read(base / "result.json")["case_sha256"]
          == read(work / old["arm"] / "result.json")["case_sha256"], "sibling binding")
    print(board, seed, "sibling", result["status"], list(result["holds"]))


def validate_pair(base, row, result):
    inputs = dict(loads=read(base / "loads.json"), checks=read(base / "checks.json"),
                  sources=read(base / "charge.json"), film=None, intent=None)
    check(result["case_sha256"] == digest(inputs) and result["solver_version"] == VERSIONS[row["arm"]]
          and result["board_sha256"] == dict(before=row["parent_sha256"], after=row["sha256"])
          and result["order"] == ["before", "after"] and result["recommended"] is None,
          "unbound paired comparison")
    staged = result["staged"]
    check(staged["routes_matched"] and staged["relative_to_before"] and staged["design_matched"]
          and set(staged["inputs_matched"]) == {"loads", "checks", "charge"}
          and staged["receipt_sha256"] == row["receipt_sha256"]
          and result["followup"]["variant"] == row["id"], "paired route mismatch")


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("action", choices=("stage", "register", "screen", "sibling"))
    parser.add_argument("board", choices=BOARDS)
    parser.add_argument("seed", type=int, nargs="?", choices=SEEDS)
    parser.add_argument("--cad", type=Path, help="KiCad CLI 10.0.9 executable or local launcher")
    args = parser.parse_args()
    root = args.root.resolve()
    check(stamp(root / "grade/plan/fieldplan.json") == PLAN and
          read(root / "grade/plan/sources.json") == read(HERE / "sources17.json"), "different study")
    sys.path.insert(0, str(wheel(root, "r17balanced")))
    if args.action == "register":
        check(args.seed is None, "registration covers both seeds")
        register(root, args.board)
    elif args.action == "stage":
        check(args.seed and args.cad, "stage requires seed and --cad")
        stage(root, args.board, args.seed, args.cad.resolve())
    else:
        check(args.seed, "paired screening requires seed")
        (sibling if args.action == "sibling" else screen)(root, args.board, args.seed)


if __name__ == "__main__":
    main()
