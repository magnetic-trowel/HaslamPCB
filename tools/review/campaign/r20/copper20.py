# SPDX-License-Identifier: GPL-3.0-or-later
"""Equal copper menus for the common fit, the literal retry and two evolved parents."""
from argparse import ArgumentParser
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / f"r{i}") for i in (17, 18)]
from copper17 import INPUTS, bundle, check, copy_verified, digest, launch, native, read, save, stamp
from copper18 import identity, location

CONTROL = "e41e5e70f340e168388e292bc1d7a077fec3657e00d9961788e2e626a19b494c"
TREATMENT = "9c1c740ad6f531654e42a20d8c3a7c934cf6fa691f3a16cb8511d67c54cec927"
PLANNER = "01db8ae60a8bc4ded8adceebc2c746b645476137d5cb002ccd4da01a602fc300"

BOARDS = ("atten", "balancer", "indicators", "modem", "radio")
SEEDS = (37217, 81533)
PLAN = "8186a0b1e9f9cf6a6af3122690f36d6efa90b7e27334c6e2212b943be4fe49c4"
ROLES = ("combined", "balanced", "guarded")
PARENTS = ("fit", "retry", "hybrid", "capacity2")
ARMS = tuple(label for parent in PARENTS for label in (parent, *(parent + r for r in ROLES)))
WHEELS = {parent + r: TREATMENT for parent in PARENTS for r in ROLES}
VERSION = "0.18.0"


def priority(name):
    """When an edit duplicates another branch's parent, retain the parent label."""
    return name not in PARENTS, ARMS.index(name)


def aliases(slots):
    seen = {}
    for item in sorted(slots, key=lambda x: priority(x["arm"])):
        if item["status"] != "saved":
            continue
        key = item["board"], item["seed"], item["physical_sha256"]
        name = seen.setdefault(key, item["arm"])
        if name != item["arm"]:
            item.update(alias=name, alias_seed=item["seed"])
    return slots


def wheel(root):
    path = root / "copper/wheels" / f"haslam_review-{VERSION}-py3-none-any.whl"
    check(stamp(path) == TREATMENT, "changed edit generator")
    return path


def verify_plan(root):
    plan = root / "clean/plan"
    check(stamp(plan / "fieldplan.json") == PLAN and read(plan / "sources.json") ==
          read(HERE / "sources20.json") and set(read(plan / "fieldplan.json")["boards"]) == set(BOARDS),
          "different operating plan")
    sys.path.insert(0, str(wheel(root)))


def packet(path):
    value = read(path)
    check(value.pop("sha256") == digest(value), "changed receipt")
    return value


def native_gate(root, board, seed, arm, files):
    """Check the ordinary gate independently of all subsequent numerical work."""
    path = root / "copper/gates" / f"{board}-{seed}" / (arm + ".json")
    record = read(path)
    work = root / "clean"
    plan = read(work / "plan/fieldplan.json")
    receipt = work / record["receipt"]
    doc = packet(receipt)
    batch = receipt.parent.parent
    manifest = read(batch / "manifest.json")
    rows = manifest["rows"]
    slot, = [r for r in rows if (r["board"], r["seed"], r["arm"]) == (board, seed, arm)]
    check(batch.parent.parent == work / "batches" and (batch.parent / "done").is_file()
          and record["manifest"] == manifest["manifest_sha256"] == digest(rows)
          == read(batch / "history/native/0000.json")["manifest"]
          and (record["board"], record["seed"], record["arm"]) == (board, seed, arm)
          and record["file_sha256"] == files[".kicad_pcb"] and slot["lock"]["files"] == files
          and slot["case"] == plan["boards"][board]["case"]
          and slot["job"] == doc["job"] == record["job"] and receipt.parent.name == doc["job"]
          and doc["code"] == plan["native"] and record["receipt_sha256"] == stamp(receipt)
          and record["strict"] == doc["result"]["strict"], "wrong native offer or receipt")
    return record, doc["result"]


def parent(root, board, seed, arm):
    """An unavailable draft consumes its assignment. Never repair or replace a held parent."""
    from haslam_review.review.attempt import read_attempt
    key = f"{board}-{seed}"
    folder = root / "runner/runs" / key / arm
    entry = read(root / "runner/common/inputs.json")[key]
    row = dict(board=board, seed=seed, arm=arm, status="unavailable", sha256=None)
    skip = folder.with_suffix(".skip")
    if skip.is_file():
        absence = read(skip)
        check(not (folder / "result.json").exists() and absence["seed"] == seed
              and absence["board"] == board, "unbound skipped slot")
        return dict(row, source_skip=stamp(skip), reason=absence["status"])
    report = folder / "result.json"
    result = read(report)
    check(result["source_intact"] and result["seed"] == seed and result["name"] == board
          and result["arm"] == ("raw" if arm == "retry" else "layout")
          and result["start_sha256"] == entry["pcb"] == stamp(folder / "start.kicad_pcb"),
          "different initial draft")
    row.update(source_result=stamp(report), runner_status=result["status"])
    pcb = folder / "board.kicad_pcb"
    if not pcb.is_file() or not result.get("sha256"):
        return dict(row, reason=result.get("failed_stage", result["status"]))
    check(stamp(pcb) == result["sha256"], "different saved PCB")
    row.update(files=bundle(pcb), sha256=stamp(pcb))
    gate, native_result = native_gate(root, board, seed, arm, row["files"])
    row["primary"] = gate
    if not gate["strict"]:
        return dict(row, status="native hold", reason=native_result["issues"])
    if arm != "fit":
        binding = read(root / "runner/drafts.json")[key]
        check((binding["board"], binding["seed"], binding["slot"]) == (board, seed, "fit")
              and all(stamp(folder.parent / "fit" / f) == h for f, h in binding.get("files", {}).items()),
              "changed common fit")
        row["parent_sha256"] = binding.get("sha256")
        if arm != "retry":
            check(binding["sha256"] == result["draft_sha256"]
                  == read(folder / "request.json")["evolve"]["parent_sha256"], "wrong evolved draft")
    if arm != "retry":
        check(result["planner_sha256"] == (PLANNER if arm == "capacity2" else CONTROL),
              "different planner release")
    enrolled = Path(entry["data"])
    check(row["files"] == {**bundle(enrolled / "start.kicad_pcb"), ".kicad_pcb": row["sha256"]},
          "different project or rules")
    if (folder / "measured.json").is_file():
        check(read(folder / "measured.json")["board_sha256"] == row["sha256"], "different measurement")
    fixture, = [r for r in read(HERE / "terminals20.json").values() if r["name"] == board]
    for name in ("checks", "loads"):
        d = read(enrolled / (name + ".json"))
        if name == "checks":
            d["heat"] = read(enrolled / "thermal.json")
            d.update(preserve_nets=fixture["sensitive"], compact_nets=fixture["compact"])
        check(read(folder / (name + ".json")) == d, "changed " + name)
        if arm != "retry":
            check(read(folder / "layout.json")["inputs"][name] == d, "changed layout input")
    drc = read_attempt(folder / "drc.json")
    check(not drc["holds"], "local and independent native decisions disagree")
    return dict(row, status="saved", warnings=drc["native"]["warnings"])


def prepare(root, candidate):
    """Run one full menu on one evolved layout. Repeat staging from that bound report."""
    src = location(root, candidate).parent
    work = root / "copper/jobs" / src.parent.name / candidate["arm"]
    work.mkdir(parents=True, exist_ok=True)
    save(work / "parent.json", candidate)
    if candidate["status"] != "saved":
        return work, {}
    for name in ("checks.json", "loads.json", "drc.json", *["board" + ext for ext in candidate["files"]]):
        copy_verified(src / name, work / name)
    charge = read(HERE / "sources20.json")[candidate["board"]]
    save(work / "charge.json", charge)
    binary = wheel(root)
    first = launch(work, "direct", binary, "board.kicad_pcb", "--assist", "--stage", "batch",
                   "--pitch", "auto", "--refine", *INPUTS)
    check(first["parent_sha256"] == candidate["sha256"], "unbound batch")
    if not first["trials"] and not (work / "batch/batch.json").is_file():
        check(first["status"] == "held", "empty menu")
        return work, first
    repeat = launch(work, "replay", binary, "board.kicad_pcb", "--report", "batch/report.json",
                    "--variant", "all", "--stage", "repeat")
    check(first == repeat == read(work / "batch/batch.json") == read(work / "repeat/batch.json"),
          "different replays")
    for file in ("report.json", "batch.json"):
        check(stamp(work / "batch" / file) == stamp(work / "repeat" / file), "changed " + file)
    report = read(work / "batch/report.json")
    check(report["solver_version"] == VERSION and report["assist"]["charge_request"] == charge
          and report["board_sha256"] == candidate["sha256"] and digest(report) == first["report_sha256"],
          "unbound report")
    for trial in first["trials"]:
        name = trial["role"]
        folder = work / "batch" / name
        replica = work / "repeat" / name
        ticket = read(folder / "receipt.json")
        check(digest(ticket) == trial["receipt_sha256"] and ticket["variant"] == trial["id"]
              and ticket["parent_sha256"] == candidate["sha256"]
              and stamp(folder / "receipt.json") == stamp(replica / "receipt.json"), "receipt replay")
        for file, h in ticket["files"].items():
            target = folder / file
            if file == "board.kicad_pcb" and (folder / "dry.kicad_pcb").exists():
                target = folder / "dry.kicad_pcb"
            check(stamp(target) == h == stamp(replica / file), "dry board or rule replay")
    return work, first


def child(root, candidate, work, batch, role, cli):
    from haslam_review.review import realization
    from haslam_review.review.dc import Snapshot
    arm = candidate["arm"]
    row = dict(board=candidate["board"], seed=candidate["seed"], arm=arm + role, role=role,
               parent=arm, parent_sha256=candidate.get("sha256"), status="no draft", sha256=None)
    if not batch:
        return row
    row.update(batch_sha256=digest(batch), status="no trial", holds=batch.get("holds", {}))
    matches = [t for t in batch["trials"] if t["role"] == role]
    if not matches:
        if role == "guarded":
            report = work / "batch/report.json"
            skipped = read(report)["assist"].get("skipped", {}) if report.is_file() else {}
            row["guard_hold"] = skipped.get("guarded-copper", batch.get("reason", "No distinct supported proposal"))
        return row
    trial, = matches
    folder = work / "batch" / role
    pcb = folder / "board.kicad_pcb"
    ticket = read(folder / "receipt.json")
    row.update(id=trial["id"], counts=trial["counts"], receipt_sha256=trial["receipt_sha256"],
               route_sha256=digest(ticket["routes"]), staged_sha256=ticket["board_sha256"],
               native=native(folder, cli), files=bundle(pcb), sha256=stamp(pcb))
    check(row["files"] == {**candidate["files"], ".kicad_pcb": row["sha256"]}, "changed project")
    held = [k for k, record in row["native"].items() if record["holds"]]
    try:
        saved = Snapshot(pcb)
        realization.require(saved.board, ticket["routes"])
        check(realization.placement(saved.board) == ticket["context"]["placement_sha256"] ==
              realization.placement(Snapshot(work / "board.kicad_pcb").board), "placement changed")
        check(all(z.status == "saved_unverified" for z in saved.saved.layers), "unresolved fill")
        check(saved.saved.board_sha256 == row["sha256"], "stale saved file")
    except ValueError as exc:
        held.append(str(exc))
    row.update(status="held" if held else "saved", native_holds=held)
    return row


def stage(root, board, seed, arm, cli):
    check(subprocess.check_output([str(cli), "version"], text=True).strip() == "10.0.9", "native version")
    candidate = parent(root, board, seed, arm)
    work, batch = prepare(root, candidate)
    # The parent and its three fixed offers are stored together, including explicit absences.
    rows = [dict(candidate), *(child(root, candidate, work, batch, role, cli) for role in ROLES)]
    for row in rows:
        if row["status"] == "saved":
            pcb = location(root, row)
            check(bundle(pcb) == row["files"], "changed artifact")
            row["physical_sha256"] = identity(pcb)
    save(work / "selected.json", rows)
    print(board, seed, *[(r["arm"], r["status"]) for r in rows], flush=True)


def selection(root, board, seed):
    slots = []
    for arm in PARENTS:
        branch = root / "copper/jobs" / f"{board}-{seed}" / arm
        rows = read(branch / "selected.json")
        check({k: v for k, v in rows[0].items() if k != "physical_sha256"} ==
              read(branch / "parent.json") == parent(root, board, seed, arm), "different parent")
        check(all(r["parent"] == arm and r.get("parent_sha256") == rows[0].get("sha256")
                  for r in rows[1:]), "wrong parent matched")
        slots.extend(rows)
    check(tuple(r["arm"] for r in slots) == ARMS, "wrong assignments")
    return aliases(slots)


def slate(root, board):
    rows, manifest = [], []
    for seed in SEEDS:
        selected = selection(root, board, seed)
        check(read(root / "copper/jobs" / f"{board}-{seed}" / "selection.json") == selected, "changed slate")
        check(tuple(r["arm"] for r in selected) == ARMS, "missing slot")
        for row in selected:
            check(row["board"] == board and row["seed"] == seed, "changed assignment")
            rows.append(row)
            if row["status"] != "saved":
                continue
            path = location(root, row)
            check(bundle(path) == row["files"] and stamp(path) == row["sha256"], "changed trial")
            manifest.append(dict(board=board, seed=seed, arm=row["arm"], file=str(path), sha256=row["sha256"]))
    return rows, manifest


def register(root, board):
    folder = root / "copper/full"
    folder.mkdir(exist_ok=True)
    for seed in SEEDS:
        save(root / "copper/jobs" / f"{board}-{seed}" / "selection.json", selection(root, board, seed))
    rows, manifest = slate(root, board)
    file = folder / (board + ".json")
    registration = folder / (board + ".registration.json")
    save(file, manifest)
    save(registration, dict(board=board, rows=rows, wheels=WHEELS, fieldplan_sha256=PLAN, manifest_sha256=stamp(file)))
    print(registration.name, stamp(registration), len(manifest), "saved")
    all_refs = [folder / (b + ".registration.json") for b in BOARDS]
    if all(p.exists() for p in all_refs):
        save(folder / "registration.json", {p.name: stamp(p) for p in all_refs})
        print("registration.json", stamp(folder / "registration.json"))


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("action", choices=("stage", "register"))
    parser.add_argument("board", choices=BOARDS)
    parser.add_argument("seed", type=int, nargs="?", choices=SEEDS)
    parser.add_argument("arm", choices=PARENTS, nargs="?")
    parser.add_argument("--cad", type=Path)
    args = parser.parse_args()
    root = args.root.resolve()
    verify_plan(root)
    if args.action == "stage":
        check(args.seed and args.arm and args.cad, "provide seed and absolute path to KiCad CLI")
        stage(root, args.board, args.seed, args.arm, args.cad.resolve())
    else:
        check(args.seed is None and args.arm is None, "register both seeds")
        register(root, args.board)


if __name__ == "__main__":
    main()
