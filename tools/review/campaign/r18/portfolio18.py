# SPDX-License-Identifier: GPL-3.0-or-later
"""Seal a prospective joint R18 portfolio with native receipts only, before reading field results."""

from argparse import ArgumentParser
import json
import os
from pathlib import Path
import subprocess
import sys

from copper18 import (ARMS, BOARDS, HERE, PLAN, SEEDS, TREATMENT, VERSIONS, WHEELS,
                      bundle, check, digest, identity, location, read, save, slate, stamp,
                      verify_plan, wheel)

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
    study = root / "grade" / ("edit-" + board)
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
    for item in sorted(records, key=lambda r: ARMS.index(r["name"])):
        if item["status"] != "saved" or "proof" not in item:
            continue
        name = item["name"]
        representative = active.setdefault(item["physical_sha256"], name)
        aliases[name] = representative
    return aliases


def manifest(root, board, records):
    from haslam_review.review.dc import Snapshot
    data = root / "fresh/stable/data" / board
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


def launch(work, tag, binary, *args):
    file = work / (tag + ".json")
    record = work / (tag + ".run.json")
    meta = dict(wheel=stamp(binary), args=list(args), hash_seed=7)
    if not record.is_file():
        command = ["/usr/bin/time", "-f", "%e %U %S %M", "-o", tag + ".time",
                   sys.executable, "-B", "-m", "haslam_review.review", *args]
        env = dict(os.environ, PYTHONPATH=str(binary), PYTHONHASHSEED="7", PATH="/nonexistent")
        temp = file.with_suffix(".tmp")
        with temp.open("xb") as out, (work / (tag + ".err")).open("xb") as err:
            code = subprocess.run(command, stdout=out, stderr=err, cwd=work, env=env).returncode
        wall, cpu, system, peak = (work / (tag + ".time")).read_text().splitlines()[-1].split()
        check(not file.exists(), "output already exists")
        temp.rename(file)
        save(record, dict(binding=meta, status=code, output=stamp(file), wall_s=float(wall),
                          user_s=float(cpu), system_s=float(system), peak_kib=int(peak)))
    evidence = read(record)
    check(evidence["binding"] == meta and evidence["output"] == stamp(file), "changed command or output")
    if evidence["status"] not in (0, 1) or not file.stat().st_size:
        return None
    result = read(file)
    check(result["solver_version"] == VERSIONS["capacity2"], "wrong selector release")
    return result


def prepare(root, board, seed):
    key = f"{board}-{seed}"
    work = root / "copper/portfolios" / key
    work.mkdir(parents=True, exist_ok=True)
    records, registration = eligible_native(root, board, seed)
    doc, aliases = manifest(root, board, records)
    save(work / "proof.json", records)
    save(work / "aliases.json", aliases)
    save(work / "charge.json", read(HERE / "sources18.json")[board])
    # Retain fit first when it exists. The solver independently chooses a descriptive baseline.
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
    return work, doc


def run(root, board, seed):
    work, doc = prepare(root, board, seed)
    binary = wheel(root, "capacity2")
    state = "no distinct pair"
    if len(doc["boards"]) > 1:
        report = launch(work, "report", binary, "--portfolio", "portfolio.json", "--tradeoffs",
                        "--refine", "--charge", "charge.json")
        if report is None:
            state = "review failed"
        else:
            check(report["board_sha256"] == {k: stamp(Path(f)) for k, f in doc["boards"].items()}
                  and report["case_sha256"] == digest(dict(portfolio=doc, sources=read(work / "charge.json"))),
                  "unbound portfolio screen")
            brief = launch(work, "handoff", binary, "--report", "report.json", "--handoff")
            state = "handoff failed" if brief is None else brief["status"]
            if brief is not None:
                check(brief["report_digest"] == digest(report) and brief["case_sha256"] ==
                      report["case_sha256"] and brief["status"] == report["status"],
                      "changed handoff or case")
                queue = brief.get("inspection_queue")
                check(not queue or (not report["holds"] and queue["first"] in doc["boards"]
                                    and set(queue["retain"]) <= set(doc["boards"])), "unbound inspection queue")
    names = ["binding", "report", "report.run", "handoff", "handoff.run"]
    hashes = {name: stamp(work / (name + ".json")) for name in names if (work / (name + ".json")).is_file()}
    save(work / "seal.json", dict(board=board, seed=seed, state=state, hashes=hashes))
    print(board, seed, list(doc["boards"]), state, stamp(work / "seal.json"), flush=True)
    home = work.parent
    all_seals = [home / f"{b}-{s}" / "seal.json" for b in BOARDS for s in SEEDS]
    if all(f.exists() for f in all_seals):
        save(home / "seals.json", {f.parent.name: stamp(f) for f in all_seals})
        print("seals.json", stamp(home / "seals.json"), flush=True)


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("board", choices=BOARDS)
    p.add_argument("seed", type=int, choices=SEEDS)
    args = p.parse_args()
    verify_plan(args.root.resolve())
    run(args.root.resolve(), args.board, args.seed)
