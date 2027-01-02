# SPDX-License-Identifier: GPL-3.0-or-later
"""Prepare R21 joint menus from registered, independently gated saved copper only."""

from argparse import ArgumentParser
import json
from pathlib import Path
import sys

from copper21 import (ARMS, BOARDS, HERE, PLAN, SEEDS, TREATMENT, WHEELS,
                      bundle, check, digest, identity, location, read, save, slate, stamp,
                      priority, verify_plan)

sys.path.insert(0, str(HERE.parent / "r14"))
from native_blank14 import receipt

VERIFY = ["dc_uW", "drive_copper_nH/transient", "copper_partial_pH/transient", "board_K"]


def packet(path):
    value = read(path)
    check(value.pop("sha256") == digest(value), "receipt changed")
    return value


def registered(root, board):
    """Bind every assignment, including aliases and missed opportunities."""
    rows, submissions = slate(root, board)
    folder = root / "copper/full"
    file = folder / (board + ".json")
    registration = folder / (board + ".registration.json")
    check(read(file) == submissions and read(registration) == dict(
        board=board, rows=rows, wheels=WHEELS, fieldplan_sha256=PLAN, manifest_sha256=stamp(file)),
        "changed registration")
    return rows, submissions, stamp(registration)


def eligible_native(root, board, seed):
    """Allow only signed native decisions and their exact independently saved files."""
    roster, submissions, registration = registered(root, board)
    submitted = {r["arm"]: r for r in submissions if r["seed"] == seed}
    chosen = [r for r in roster if r["seed"] == seed]
    check(tuple(r["arm"] for r in chosen) == ARMS, "wrong assignments")
    study = root / "clean" / ("edit-" + board)
    plan = read(study.parent / "plan/fieldplan.json")
    if submitted:
        manifest = read(study / "manifest.json")
        check(digest(manifest["rows"]) == manifest["manifest_sha256"]
              == read(study / "history/native/0000.json")["manifest"], "changed cohort")
        seats = [r for r in manifest["rows"] if r["seed"] == seed and r["arm"] != "human"]
        check(sorted(r["arm"] for r in seats) == sorted(submitted), "different native offers")
    records = []
    for row in chosen:
        name = row["arm"]
        info = dict(name=name, status=row["status"])
        records.append(info)
        if name not in submitted:
            continue
        path = location(root, row)
        seat, = [r for r in seats if r["arm"] == name]
        job = seat["job"]
        check(seat["chosen"] and seat["id"] == "automatic" and seat["board"] == board
              and seat["case"] == plan["boards"][board]["case"]
              and seat["lock"]["files"] == bundle(path) == row["files"], "wrong native board")
        folder = study / job
        doc = packet(folder / "native.json")
        check(doc["job"] == job and doc["code"] == plan["native"], "wrong native gate")
        physical = identity(path)
        check(physical == row["physical_sha256"], "corrupt copper")
        info.update(job=job, board_sha256=row["sha256"], native_sha256=stamp(folder / "native.json"),
                    physical_sha256=physical)
        if not doc["result"]["strict"]:
            info.update(status="native hold", reason=doc["result"]["issues"])
            continue
        try:
            proof = receipt(path, folder / "native/refill.kicad_pcb", row["files"], doc, job)
        except ValueError as exc:
            info.update(status="native hold", reason=str(exc))
            continue
        info.update(path=str(path), proof=proof)
    return records, registration


def unique(records):
    """Fixed ordering for reproducibility. Give aliases a single physical vote."""
    active, aliases = {}, {}
    names = [r["name"] for r in records]
    check(len(set(names)) == len(names) and set(names) <= set(ARMS), "unexpected labels")
    for item in sorted(records, key=lambda r: priority(r["name"])):
        if item["status"] != "saved" or "proof" not in item:
            continue
        name = item["name"]
        representative = active.setdefault(item["physical_sha256"], name)
        aliases[name] = representative
    return aliases


def manifest(root, board, records):
    from haslam_review.review.dc import Snapshot
    enrolled = read(root / "runner/common/inputs.json")
    data, = {Path(enrolled[f"{board}-{seed}"]["data"]) for seed in SEEDS}
    checks = read(data / "checks.json")
    checks["heat"] = read(data / "thermal.json")
    doc = dict(blank=str(data / "start.kicad_pcb"), boards={}, checks=checks,
               loads=read(data / "loads.json"), pitch_mm=.5, verify_axes=VERIFY)
    exact = {}
    for row in records:
        if row["status"] != "saved" or "proof" not in row:
            continue
        path = Path(row["path"])
        proof = row["proof"]
        if "migration" in proof:
            migration = proof["migration"]
            other = Path(migration["path"])
            if (Snapshot(path).board.zones or Snapshot(other).board.zones or
                    bundle(other) != migration["files"] or identity(other) != row["physical_sha256"]):
                row.update(status="migration hold")
    aliases = unique(records)
    for key in dict.fromkeys(aliases.values()):
        row, = [r for r in records if r["name"] == key]
        path = Path(row["path"])
        doc["boards"][key] = str(path)
        proof = row["proof"]
        check(proof["files"] == bundle(path) and proof["board_sha256"] == stamp(path),
              "changed input after native check")
        if "migration" in proof:
            continue
        snap = Snapshot(path)
        check(snap.saved.board_sha256 == proof["board_sha256"], "changed input")
        exact[key] = dict(board_sha256=proof["board_sha256"], fill_inputs_sha256=digest(snap.saved.inputs),
                          refilled=True, producer="Independent KiCad gate " + proof["job"])
    if exact:
        doc["refill_records"] = exact
    return doc, aliases


def prepare(root, board, seed):
    key = f"{board}-{seed}"
    work = root / "copper/portfolios" / key
    work.mkdir(parents=True, exist_ok=True)
    records, registration = eligible_native(root, board, seed)
    doc, aliases = manifest(root, board, records)
    save(work / "proof.json", records)
    save(work / "aliases.json", aliases)
    save(work / "charge.json", read(HERE / "sources21.json")[board])
    # Prefer a literal comparison anchor when it exists. The solver independently chooses a descriptive baseline.
    menu = work / "portfolio.json"
    if not menu.is_file():
        with menu.open("x", encoding="utf-8", newline="\n") as file:
            json.dump(doc, file, allow_nan=False, indent=2)
            file.write("\n")
    check(read(menu) == doc and list(read(menu)["boards"]) == list(doc["boards"]), "changed portfolio")
    proof = dict(board=board, seed=seed, wheel=TREATMENT, registration_sha256=registration,
                 portfolio_sha256=stamp(menu), proof_sha256=stamp(work / "proof.json"),
                 aliases_sha256=stamp(work / "aliases.json"), charge_sha256=stamp(work / "charge.json"))
    save(work / "binding.json", proof)
    home = work.parent
    files = [home / f"{b}-{s}" / "binding.json" for b in BOARDS for s in SEEDS]
    if all(f.is_file() for f in files):
        rollup = home / "bindings.json"
        save(rollup, {f.parent.name: stamp(f) for f in files})
        print("bindings.json", stamp(rollup))
    return work, doc


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("board", choices=BOARDS)
    p.add_argument("seed", type=int, choices=SEEDS)
    args = p.parse_args()
    root = args.root.resolve()
    verify_plan(root)
    folder, spec = prepare(root, args.board, args.seed)
    print(folder.name, list(spec["boards"]), "binding", stamp(folder / "binding.json"))
