# SPDX-License-Identifier: GPL-3.0-or-later
"""Separate Dimmer recovery study with its own submitted files, witnesses and galleries."""
from argparse import ArgumentParser
import json
from pathlib import Path
import subprocess

import copper19 as c
import portfolio19 as p
from copper19 import bundle, check, digest, packet, read, save, stamp

BOARD = "dimmer"
ARMS = ("fit", "retry", "capacity2")
FIT = "3de0f525594733d608a9bd6d89d29167a0daca3d9d3696d4fbf6e925e2441601"
BASE = "independent-recovery-dimmer"
STUDY = "independent-recovery-edit-dimmer"


def home(root):
    return root / "copper/recovery"


def source(root, seed, arm):
    return root / "runner/recovery/runs" / f"{BOARD}-{seed}" / arm


def drawing(root, row):
    if row["arm"] in ARMS:
        return source(root, row["seed"], row["arm"]) / "board.kicad_pcb"
    return c.location(home(root) / "work", row)


def native(root, name, seed, arm, files):
    work = root / "clean"
    plan = read(work / "plan/fieldplan.json")
    folder = work / name
    doc = read(folder / "manifest.json")
    slot, = [m for m in doc["rows"] if (m["board"], m["seed"], m["arm"]) == (BOARD, seed, arm)]
    job = slot["job"]
    path = folder / job / "native.json"
    record = packet(path)
    check(slot["chosen"] and slot["lock"]["files"] == files and record["job"] == job
          and record["code"] == plan["native"] and slot["case"] == plan["boards"][BOARD]["case"]
          and digest(doc["rows"]) == doc["manifest_sha256"] ==
          read(folder / "history/native/0000.json")["manifest"], "wrong recovery receipt")
    gate = dict(arm=arm, board=BOARD, seed=seed, job=job, file_sha256=files[".kicad_pcb"],
                strict=record["result"]["strict"], receipt_sha256=stamp(path),
                receipt=str(path.relative_to(work)), manifest=doc["manifest_sha256"])
    return gate, path, record


def original(root, seed, arm):
    from haslam_review.review.attempt import read_attempt
    path = source(root, seed, arm)
    row = dict(board=BOARD, seed=seed, arm=arm, sha256=None, status="unavailable")
    if arm not in ARMS:
        return dict(row, reason="not assigned")
    case = f"{BOARD}-{seed}"
    job = read(root / "runner/recovery/common/inputs.json")[case]
    enrolled = Path(job["data"])
    primary = read(root / "runner/common/inputs.json")[case]
    check(job["pcb"] == primary["pcb"] and job["data"] == primary["data"], "different blank")
    if path.with_suffix(".skip").exists():
        check(not (path / "result.json").exists(), "conflicting recovery states")
        return dict(row, source_skip=stamp(path.with_suffix(".skip")), reason="skipped")
    result = read(path / "result.json")
    check(result["source_intact"] and result["seed"] == seed and result["name"] == BOARD
          and result["start_sha256"] == job["pcb"] == stamp(path / "start.kicad_pcb")
          and result["arm"] == ("raw" if arm == "retry" else "layout"), "wrong recovery source")
    row.update(source_result=stamp(path / "result.json"), runner_status=result["status"])
    if not result.get("sha256") or not (path / "board.kicad_pcb").is_file():
        return dict(row, reason=result["status"])
    pcb = path / "board.kicad_pcb"
    files = bundle(pcb)
    check(files == {**bundle(enrolled / "start.kicad_pcb"), ".kicad_pcb": result["sha256"]},
          "different recovery board or project")
    gate, _, receipt = native(root, BASE, seed, arm, files)
    row.update(primary=gate, files=files, sha256=stamp(pcb))
    if not gate["strict"]:
        return dict(row, status="native hold", reason=receipt["result"]["issues"])
    if arm != "retry":
        check(result["planner_sha256"] == (FIT if arm == "fit" else c.TREATMENT), "wrong planner")
    if arm != "fit":
        parent = source(root, seed, "fit")
        frame = read(root / "runner/recovery/drafts.json")[case]
        check(frame["sha256"] == stamp(parent / "board.kicad_pcb") and
              all(stamp(parent / f) == h for f, h in frame["files"].items()), "different recovered fit")
        row["parent_sha256"] = frame["sha256"]
        if arm == "capacity2":
            check(result["draft_sha256"] == frame["sha256"] ==
                  read(path / "request.json")["evolve"]["parent_sha256"], "different parent")
    for name in ("checks.json", "loads.json"):
        check(read(path / name) == read(root / "runner/runs" / case / "retry" / name),
              "changed recovery hypotheses")
    drc = read_attempt(path / "drc.json")
    check(not drc["holds"], "different native decision")
    return dict(row, status="saved", warnings=drc["native"]["warnings"])


def stage(root, seed, arm, cli):
    """Copy only the bound parent and rerun the same frozen primary generator."""
    check(subprocess.check_output([str(cli), "version"], text=True).strip() == "10.0.9", "native version")
    local = home(root) / "work"
    binary = c.wheel(root)
    wheels = local / "copper/wheels"
    wheels.mkdir(exist_ok=True, parents=True)
    if not (wheels / binary.name).exists():
        c.copy_verified(binary, wheels / binary.name)
    check(c.wheel(local).name == binary.name, "different editor")
    parent = original(root, seed, arm)
    if parent["status"] == "saved":
        copy = c.location(local, parent).parent
        copy.mkdir(exist_ok=True, parents=True)
        for f in ("checks.json", "loads.json", "drc.json", *["board" + k for k in parent["files"]]):
            c.copy_verified(source(root, seed, arm) / f, copy / f)
    work, batch = c.prepare(local, parent)
    rows = [dict(parent), *(c.child(local, parent, work, batch, role, cli) for role in c.ROLES)]
    for row in rows:
        if row["status"] == "saved":
            path = drawing(root, row)
            check(bundle(path) == row["files"], "changed file")
            row["physical_sha256"] = c.identity(path)
    save(work / "selected.json", rows)
    print(seed, arm, [r["status"] for r in rows], flush=True)


def registration(root):
    place = home(root)
    records, offers = [], []
    for seed in c.SEEDS:
        for arm in c.PARENTS:
            path = place / "work/copper/jobs" / f"{BOARD}-{seed}" / arm
            rows = read(path / "selected.json")
            check({k: v for k, v in rows[0].items() if k != "physical_sha256"} ==
                  original(root, seed, arm) == read(path / "parent.json"), "changed recovery parent")
            for row in rows:
                records.append(row)
                if row["status"] != "saved":
                    continue
                pcb = drawing(root, row)
                check(bundle(pcb) == row["files"] and stamp(pcb) == row["sha256"], "changed recovery")
                offers.append(dict(board=BOARD, seed=seed, arm=row["arm"], file=str(pcb), sha256=row["sha256"]))
    check([(r["seed"], r["arm"]) for r in records] == [(s, a) for s in c.SEEDS for a in c.ARMS],
          "missing recovery assignment")
    file = place / "dimmer.json"
    save(file, offers)
    receipt = place / "dimmer.registration.json"
    save(receipt, dict(board=BOARD, rows=c.aliases(records), wheels=c.WHEELS, fieldplan_sha256=c.PLAN,
                       manifest_sha256=stamp(file)))
    print(receipt.name, stamp(receipt), len(offers), "saved", flush=True)
    return records, offers, stamp(receipt)


def prepare(root, seed):
    records, submissions, token = registration(root)
    candidates = []
    for row in records:
        if row["seed"] != seed:
            continue
        info = dict(name=row["arm"], status=row["status"])
        candidates.append(info)
        if row["status"] != "saved":
            continue
        gate, f, doc = native(root, STUDY, seed, row["arm"], row["files"])
        job = gate["job"]
        path = drawing(root, row)
        check(c.identity(path) == row["physical_sha256"], "changed physical identity")
        info.update(job=job, board_sha256=row["sha256"], native_sha256=stamp(f),
                    physical_sha256=row["physical_sha256"])
        if not gate["strict"]:
            info.update(status="native hold", reason=doc["result"]["issues"])
            continue
        try:
            proof = p.receipt(path, f.parent / "native/refill.kicad_pcb", row["files"], doc, job)
        except ValueError as exc:
            info.update(status="native hold", reason=str(exc))
            continue
        info.update(path=str(path), proof=proof)
    menu, aliases = p.manifest(root, BOARD, candidates)
    dest = home(root) / "portfolios" / f"{BOARD}-{seed}"
    dest.mkdir(exist_ok=True, parents=True)
    save(dest / "proof.json", candidates)
    save(dest / "aliases.json", aliases)
    save(dest / "charge.json", read(c.HERE / "sources19.json")[BOARD])
    file = dest / "portfolio.json"
    if not file.is_file():
        with file.open("x") as stream:
            json.dump(menu, stream, indent=2, allow_nan=False)
            stream.write("\n")
    check(read(file) == menu and list(read(file)["boards"]) == list(menu["boards"]), "changed menu")
    binding = dict(board=BOARD, seed=seed, wheel=c.TREATMENT, registration_sha256=token,
                   portfolio_sha256=stamp(file), proof_sha256=stamp(dest / "proof.json"),
                   aliases_sha256=stamp(dest / "aliases.json"), charge_sha256=stamp(dest / "charge.json"))
    save(dest / "binding.json", binding)
    print(dest.name, list(menu["boards"]), "binding", stamp(dest / "binding.json"))
    others = [dest.parent / f"{BOARD}-{s}" / "binding.json" for s in c.SEEDS]
    if all(f.is_file() for f in others):
        save(dest.parent / "bindings.json", {f.parent.name: stamp(f) for f in others})
        print("bindings.json", stamp(dest.parent / "bindings.json"))


if __name__ == "__main__":
    arg = ArgumentParser(description=__doc__)
    arg.add_argument("root", type=Path)
    arg.add_argument("action", choices=["stage", "register", "prepare"])
    arg.add_argument("seed", type=int, nargs="?", choices=c.SEEDS)
    arg.add_argument("arm", nargs="?", choices=c.PARENTS)
    arg.add_argument("--cad", type=Path)
    args = arg.parse_args()
    root = args.root.resolve()
    c.verify_plan(root)
    if args.action == "stage":
        check(args.seed and args.arm and args.cad, "provide a seed, family and KiCad path")
        stage(root, args.seed, args.arm, args.cad.resolve())
    elif args.action == "register":
        registration(root)
    else:
        check(args.seed, "provide a seed")
        prepare(root, args.seed)
