# SPDX-License-Identifier: GPL-3.0-or-later
"""R18 selected copper follow-through on two revisions of one shared fit draft.

Stage only. Independent native receipts and portfolio scoring are separate.
"""
from argparse import ArgumentParser
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "r17"))
from copper17 import INPUTS, bundle, check, copy_verified, digest, launch, native, read, save, stamp

BOARDS = ("lamps", "digit", "preamp", "codec")
SEEDS = (25117, 62057)
CONTROL = "f5be8d7a8b0620eb5521f0f10751e6f6400e03a8416037848a87cddb383d5ef1"
TREATMENT = "8c3714b5a5dc2f9310218e060a5ad2142283f51430fce04e71d10c87bfd10d98"
PLAN = "352d855ff43be4309f858dd33e69c999cd9982fb4820f01dfd914b1f927b055a"
ROLES = ("combined", "balanced")
PARENTS = {"hybrid": "r17", "capacity2": "r18"}
ARMS = ("fit", "hybrid", "r17combined", "r17balanced", "capacity2", "r18combined", "r18balanced")
VERSIONS = dict(fit="0.15.2", hybrid="0.15.2", capacity2="0.16.0")
WHEELS = {edition + role: CONTROL if edition == "r17" else TREATMENT
          for edition in PARENTS.values() for role in ROLES}


def wheel(root, arm):
    name = f"haslam_review-{VERSIONS[arm]}-py3-none-any.whl"
    path = root / "copper/wheels" / name
    check(stamp(path) == (TREATMENT if arm == "capacity2" else CONTROL), "changed release")
    return path


def verify_plan(root):
    plan = root / "grade/plan"
    check(stamp(plan / "fieldplan.json") == PLAN and read(plan / "sources.json") ==
          read(HERE / "sources18.json"), "different operating plan")
    sys.path.insert(0, str(wheel(root, "capacity2")))


def parent(root, board, seed, arm, source=None):
    """Verify each actual runner artifact, its operating inputs and ancestry."""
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
    row.update(source_result=stamp(report))
    check(result["source_intact"] and result["seed"] == seed and result["name"] == board
          and result["arm"] == "layout" and result["start_sha256"] == entry["pcb"]
          == stamp(folder / "start.kicad_pcb"), "different draft case")
    if arm != "fit":
        row["parent_sha256"] = source.get("sha256")
    if result["status"] != "measured" or result.get("opens") != 0 or result.get("errors") != {}:
        return dict(row, reason=result["status"], opens=result.get("opens"), errors=result.get("errors"))
    check(result["planner_sha256"] == stamp(wheel(root, arm)), "wrong planner")
    if arm != "fit":
        check(source["status"] == "saved" and result["draft_sha256"] == source["sha256"]
              == read(folder / "request.json")["evolve"]["parent_sha256"], "different fit")
    pcb = folder / "board.kicad_pcb"
    check(stamp(pcb) == result["sha256"] == read(folder / "measured.json")["board_sha256"],
          "different saved PCB")
    enrolled = Path(entry["data"])
    expected = {**bundle(enrolled / "start.kicad_pcb"), ".kicad_pcb": result["sha256"]}
    check(bundle(pcb) == expected, "different project or rules")
    intent = read(folder / "layout.json")["inputs"]
    fixture, = [r for r in read(HERE / "terminals18.json").values() if r["name"] == board]
    for name in ("checks", "loads"):
        d = read(enrolled / (name + ".json"))
        if name == "checks":
            d["heat"] = read(enrolled / "thermal.json")
            d.update(preserve_nets=fixture["sensitive"], compact_nets=fixture["compact"])
        check(read(folder / (name + ".json")) == intent[name] == d, "changed " + name)
    drc = read_attempt(folder / "drc.json")
    if drc["holds"]:
        return dict(row, reason=drc["holds"])
    return dict(row, status="saved", sha256=result["sha256"], files=expected,
                warnings=drc["native"]["warnings"])


def location(root, row):
    key = f'{row["board"]}-{row["seed"]}'
    if "role" in row:
        return (root / "copper/jobs" / key / row["parent"] / "batch" /
                row["role"] / "board.kicad_pcb")
    return root / "runner/runs" / key / row["arm"] / "board.kicad_pcb"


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
    charge = read(HERE / "sources18.json")[candidate["board"]]
    save(work / "charge.json", charge)
    binary = wheel(root, candidate["arm"])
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
    check(report["solver_version"] == VERSIONS[candidate["arm"]] and report["assist"]["charge_request"] == charge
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
    row = dict(board=candidate["board"], seed=candidate["seed"], arm=PARENTS[arm] + role, role=role,
               parent=arm, parent_sha256=candidate.get("sha256"), status="no draft", sha256=None)
    if not batch:
        return row
    row.update(batch_sha256=digest(batch), status="no trial", holds=batch.get("holds", {}))
    matches = [t for t in batch["trials"] if t["role"] == role]
    if not matches:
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


def identity(path):
    """Require the same declared design, poses, project rules, vias and actual drilled copper."""
    from haslam_review.review import realization
    from haslam_review.review.__main__ import _design
    from haslam_review.review.dc import Snapshot
    from haslam_review.review.trade import copper_identity
    snap = Snapshot(path)
    rules = {k: v for k, v in bundle(path).items() if k != ".kicad_pcb"}
    return digest([_design(snap.board), rules, realization.placement(snap.board), copper_identity(snap)])


def aliases(rows):
    """Store every arm in the slate. Within a seed only one identical drawing may vote."""
    seen = {}
    for row in rows:
        if row["status"] == "saved":
            earlier = seen.setdefault((row.get("board"), row["seed"], row["physical_sha256"]), row)
            if earlier is not row:
                row.update(alias=earlier["arm"], alias_seed=earlier["seed"])
    return rows


def stage(root, board, seed, cli):
    check(subprocess.check_output([str(cli), "version"], text=True).strip() == "10.0.9", "native version")
    fit = parent(root, board, seed, "fit")
    rows = [fit]
    for arm in PARENTS:
        candidate = parent(root, board, seed, arm, fit)
        rows.append(candidate)
        work, batch = prepare(root, candidate)
        rows.extend(child(root, candidate, work, batch, role, cli) for role in ROLES)
    check(tuple(r["arm"] for r in rows) == ARMS, "different roster")
    for row in rows:
        if row["status"] == "saved":
            pcb = location(root, row)
            check(bundle(pcb) == row["files"], "changed artifact")
            row["physical_sha256"] = identity(pcb)
    aliases(rows)
    save(root / "copper/jobs" / f"{board}-{seed}" / "selection.json", rows)
    for r in rows:
        print(board, seed, r["arm"], r["status"], r.get("alias", ""), flush=True)


def slate(root, board):
    rows, manifest = [], []
    for seed in SEEDS:
        selected = read(root / "copper/jobs" / f"{board}-{seed}" / "selection.json")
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
    parser.add_argument("--cad", type=Path)
    args = parser.parse_args()
    root = args.root.resolve()
    verify_plan(root)
    if args.action == "stage":
        check(args.seed and args.cad, "provide seed and absolute path to KiCad CLI")
        stage(root, args.board, args.seed, args.cad.resolve())
    else:
        check(args.seed is None, "register both seeds")
        register(root, args.board)


if __name__ == "__main__":
    main()
