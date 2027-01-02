# SPDX-License-Identifier: GPL-3.0-or-later
"""Equal copper menus for literal, coached and deterministic revisions."""
from argparse import ArgumentParser
import csv
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / f"r{i}") for i in (17, 18)]
from copper17 import INPUTS, bundle, check, copy_verified, digest, launch, native, read, save, stamp
from copper18 import identity, location

CONTROL = "cf5e48d434718fb70b4603561d2205a70db3f6e833ef455627e1dda4d4c3077c"
TREATMENT = "f54b0845ef7017cce98314afecc4506573ec3769e0a29dc6646e6c31b7ab7e8f"
COACH = "39fec84030fd4ff0b99d69a9f4171c092941846249c6a088b97fc63033ad0ab4"

SUPPLY = {"camera": "3V3_FFC", "edge": "+12V", "socket": "+5V", "video": "+3V3"}
BOARDS = tuple(SUPPLY)
SEEDS = (41843, 79357)
PLAN = "3abcb44fe0de09dc69fc93ddb56a8a897fcf7371a4d2a3c1a7440d516cd3385e"
ROLES = ("combined", "balanced", "guarded", "local")
PARENTS = ("retry", "capacity2", "hybrid")
ARMS = tuple(label for parent in PARENTS for label in (parent, *(parent + r for r in ROLES)))
WHEELS = {parent + r: TREATMENT for parent in PARENTS for r in ROLES}
VERSION = "0.19.0"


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
    check(stamp(HERE / "terminals21.json") == "37ccf810b0c7c57f988d6014f6dafff0d40a44e6a2cca89e3ef7aab99d5e9c94"
          and stamp(root / "fresh/release/pins.json") == "9a627046e4022e32a46119e69e18cca5c9e365ef024c4de64dcfd8ddaf56d849"
          and stamp(plan / "fieldplan.json") == PLAN and read(plan / "sources.json") ==
          read(HERE / "sources21.json") and set(read(plan / "fieldplan.json")["boards"]) == set(BOARDS),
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


def anchor_check(rows,board,seed,arm,file_sha,job,strict):
    """An unchanged native pass can still move an undeclared mounting hole."""
    matches = [r for r in rows if (r["board"],int(r["seed"]),r["arm"])==(board,seed,arm)]
    matches.sort(key=lambda r:r["ref"])
    check(matches and len({r["ref"] for r in matches})==len(matches) and
          all((r["job"],r["sha256"],r["native_strict"])==(job,file_sha,str(strict))
              and r["changed"] in {"True","False"} for r in matches), "missing or changed anchor witness")
    changed = [r["ref"] for r in matches if r["changed"]=="True"]
    check(all(r["anchor_pass"]==str(not changed) for r in matches),"inconsistent anchor decision")
    return dict(anchor_pass=not changed, moved_refs=changed, anchor_sha256=digest(matches))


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
          and result["arm"] == ("layout" if arm == "hybrid" else "raw")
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
    with (root / "clean/anchors.csv").open(encoding="utf-8",newline="") as f:
        row.update(anchor_check(csv.DictReader(f),board,seed,arm,row["sha256"],gate["job"],gate["strict"]))
    if not row["anchor_pass"]:
        return dict(row,status="anchor hold",reason=["Fixed hardware moved. " + ", ".join(row["moved_refs"])])
    if not gate["strict"]:
        return dict(row, status="native hold", reason=native_result["issues"])
    binding = read(root / "runner/drafts.json")[key]
    check((binding["board"], binding["seed"], binding["slot"]) == (board, seed, "fit")
          and all(stamp(folder.parent / "fit" / f) == h for f, h in binding.get("files", {}).items()),
          "changed common fit")
    row["parent_sha256"] = binding.get("sha256")
    if arm == "hybrid":
        check(binding["sha256"] == result["draft_sha256"]
              == read(folder / "request.json")["evolve"]["parent_sha256"], "wrong evolved draft")
        check(result["planner_sha256"] == CONTROL, "different deterministic planner")
    elif arm == "capacity2":
        coached = root / "runner/capacity2/jobs" / key
        record = read(root / "runner/capacity2/inputs.json")[key]
        prior = read(coached / "previous.json")
        extra = prior.pop("physics_review", None)
        check(record["draft"] == row["parent_sha256"] and record["coach_sha256"] == COACH
              and record["previous"] == stamp(coached / "previous.json")
              and stamp(coached / "problem.json") == entry["identity"]
              and prior == read(root / "runner/retry/jobs" / key / "previous.json")
              and bool(row["parent_sha256"]) == (extra is not None), "mismatched coach inputs")
        row.update(coach=COACH, advice=extra is not None)
    enrolled = Path(entry["data"])
    check(row["files"] == {**bundle(enrolled / "start.kicad_pcb"), ".kicad_pcb": row["sha256"]},
          "different project or rules")
    if (folder / "measured.json").is_file():
        check(read(folder / "measured.json")["board_sha256"] == row["sha256"], "different measurement")
    fixture, = [r for r in read(HERE / "terminals21.json").values() if r["name"] == board]
    for name in ("checks", "loads"):
        d = read(enrolled / (name + ".json"))
        if name == "checks":
            d["heat"] = read(enrolled / "thermal.json")
            d.update(preserve_nets=fixture["sensitive"], compact_nets=fixture["compact"])
        check(read(folder / (name + ".json")) == d, "changed " + name)
        if arm == "hybrid":
            check(read(folder / "layout.json")["inputs"][name] == d, "changed layout input")
    drc = read_attempt(folder / "drc.json")
    check(not drc["holds"], "local and independent native decisions disagree")
    return dict(row, status="saved", warnings=drc["native"]["warnings"])


def inputs(src, board):
    """Authorize only a declared low-impedance supply and its named return planes.

    No layer permissions on a two-layer board. No replacement, mirror or
    whole-plane operation on a multilayer board. Both releases use identical
    checks. Old versions must hold any unsupported layer option.
    """
    from haslam_review.review.dc import Snapshot
    checks = read(src / "checks.json")
    saved = Snapshot(src / "board.kicad_pcb")
    check("layer_trials" not in checks, "pre-existing layer permission")
    if len(saved.z) < 3:
        return checks
    # Video commutates on the diode node. Its supply comes in upstream of L1.
    supply, back = SUPPLY[board], "GND"
    eligible = set(read(src / "loads.json")) - set(checks["compact_nets"]) - set(checks["preserve_nets"])
    if supply == back or supply not in eligible:
        return checks
    allowed = [supply] + ([back] if back in eligible and saved.fills.get(back) else [])
    planes = {net: [layer for layer in saved.z if saved.fills[net].get(layer)]
              for net in allowed if saved.fills.get(net)}
    checks["layer_trials"] = dict(through_stack=list(saved.z), allow_through=allowed,
                                  local_rails=[supply], yield_planes=planes)
    return checks


def bridge(parent_path, after, report, trial):
    """Audit the actual two copper contacts and return continuity on the saved file."""
    import shapely as sh
    from haslam_review.review.dc import Snapshot
    from haslam_review.review import copper_layers, copper_local

    before = Snapshot(parent_path)
    item, = [v for v in report["assist"]["variants"] if v["id"] == trial["id"]]
    forecast = item["local_forecast"]
    net, layer = forecast["net"], forecast["layer"]
    prior = sh.union_all(before.fills.get(net, {}).get(layer, []))
    pads = [copper_local._annulus(after, net, xy, []) for xy in forecast["landings"]]
    pieces = after.fills.get(net, {}).get(layer, [])
    joined = [p for p in pieces if all(p.intersection(land).area > 0 for land in pads)]
    if not joined:
        raise ValueError("saved pour does not reach both via lands")
    gain = sh.union_all(pieces).difference(prior).area
    if gain <= 0:
        raise ValueError("saved supply fill did not grow")
    # Saved polygons have new object identities. Check components for all
    # original layers, and separately require permission for actual losses.
    policy = report["checks"]["layer_trials"]["permissions"]["request"]
    granted = {(n,l) for n,ll in policy["yield_planes"].items() for l in ll}
    original = {(n,l) for n,ll in before.fills.items() for l in ll}
    displaced = copper_layers._cuts(before,after,original)
    share = {}
    for n,values in displaced.items():
        for l,area in values.items():
            if (n,l) not in granted:
                raise ValueError("saved refill moved an unauthorized layer")
            ratio = area/sh.union_all(before.fills[n][l]).area
            if ratio > .25:
                raise ValueError("saved return area loss exceeded the declared bound")
            share.setdefault(n,{})[l] = ratio
    return dict(forecast=forecast, added_mm2=gain, plane_displacement_mm2=displaced,
                displaced_fraction=share, contact_mm2=[joined[0].intersection(p).area for p in pads])


def prepare(root, candidate):
    """Run one full menu on one evolved layout. Repeat staging from that bound report."""
    src = location(root, candidate).parent
    work = root / "copper/jobs" / src.parent.name / candidate["arm"]
    work.mkdir(parents=True, exist_ok=True)
    save(work / "parent.json", candidate)
    if candidate["status"] != "saved":
        return work, {}
    for name in ("loads.json", "drc.json", *["board" + ext for ext in candidate["files"]]):
        copy_verified(src / name, work / name)
    save(work / "checks.json", inputs(src, candidate["board"]))
    charge = read(HERE / "sources21.json")[candidate["board"]]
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
        if role in {"guarded", "local"}:
            report = work / "batch/report.json"
            skipped = read(report)["assist"].get("skipped", {}) if report.is_file() else {}
            fallback = batch.get("reason", "No distinct supported proposal")
            if role == "local" and "layer_trials" not in read(work / "checks.json"):
                fallback = "No eligible internal supply layer or editable drive rail"
            row["guard_hold" if role == "guarded" else "local_hold"] = skipped.get(role + "-copper", fallback)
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
        if role == "local":
            row["bridge"] = bridge(work / "board.kicad_pcb", saved, read(work / "batch/report.json"), trial)
    except ValueError as exc:
        held.append(str(exc))
    row.update(status="held" if held else "saved", native_holds=held)
    return row


def stage(root, board, seed, arm, cli):
    check(subprocess.check_output([str(cli), "version"], text=True).strip() == "10.0.9", "native version")
    candidate = parent(root, board, seed, arm)
    work, batch = prepare(root, candidate)
    # The parent and its four fixed offers are stored together, including explicit absences.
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
