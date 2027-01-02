# SPDX-License-Identifier: GPL-3.0-or-later
"""Separate sign-uncertainty sensitivity on primary R20 charge holds only.

Never modify the submitted menu or use this cohort in prospective selection.
"""
from argparse import ArgumentParser
from pathlib import Path
import subprocess
import sys

from copper20 import (ARMS, BOARDS, INPUTS, PARENTS, PLAN, SEEDS, WHEELS, aliases,
                      bundle, check, child, copy_verified, digest, identity, launch, location,
                      parent, read, save, stamp, verify_plan)
from portfolio20 import registered

VERSION = "0.18.4"
GENERATOR = "1a54740ca94be6c16642ee2e39f01982f351a152cd52ccc9e8fef04fe37f01df"


def setup(root):
    verify_plan(root)
    binary = root / "copper/wheels" / f"haslam_review-{VERSION}-py3-none-any.whl"
    check(stamp(binary) == GENERATOR, "changed supplemental editor")
    sys.path.insert(0, str(binary))
    return binary


def intended(entry):
    return (entry["status"] == "no trial" and entry["role"] == "guarded"
            and entry.get("guard_hold", "").startswith("Unresolved projected charge on "))


def branch(root, board, seed, arm):
    return root / "copper/return/jobs" / f"{board}-{seed}" / arm


def audit(work, original, old_menu):
    """Audit the new product and prove the two inherited slots have the same copper."""
    first = read(work / "batch/batch.json")
    report = read(work / "batch/report.json")
    check(report["solver_version"] == VERSION and first["parent_sha256"] ==
          report["board_sha256"] == original["sha256"] and digest(report) == first["report_sha256"]
          and read(work / "charge.json") == report["assist"]["charge_request"], "wrong alternate inputs")
    for path in ("batch.json", "report.json"):
        check(stamp(work / "batch" / path) == stamp(work / "repeat" / path), "nonidentical replay")
    for trial in first["trials"]:
        role = trial["role"]
        directory = work / "batch" / role
        second = work / "repeat" / role
        receipt = read(directory / "receipt.json")
        check(digest(receipt) == trial["receipt_sha256"] and trial["id"] == receipt["variant"]
              and receipt["parent_sha256"] == original["sha256"]
              and stamp(directory / "receipt.json") == stamp(second / "receipt.json"), "receipt mismatch")
        for name, h in receipt["files"].items():
            produced = directory / name
            if name == "board.kicad_pcb" and (directory / "dry.kicad_pcb").is_file():
                produced = directory / "dry.kicad_pcb"
            check(stamp(produced) == h == stamp(second / name), "nonidentical dry edit")
        if role in ("combined", "balanced"):
            prior, = [v for v in old_menu[1:] if v["role"] == role]
            check(prior["route_sha256"] == digest(receipt["routes"]), "legacy geometry changed")
    old = {r["role"] for r in old_menu[1:3] if r["status"] in ("saved", "held")}
    check({r["role"] for r in first["trials"]} & {"combined", "balanced"} == old,
          "legacy availability changed")
    alternatives = [r for r in first["trials"] if r["role"] == "guarded"]
    if not alternatives:
        return
    trial, = alternatives
    variant, = [v for v in report["assist"]["variants"] if v["id"] == trial["id"]]
    screen = variant["guard_forecast"]
    check(screen["status"] == "withheld" and screen["profile"] == "return-widths"
          and not screen["receivers"] and screen["invalid_sign"]
          and not any(k.startswith("estimated_") for k in variant)
          and set(variant["edit"]) == {"tracks"} and set(trial["counts"]) == {"resize"},
          "different intervention or an unconfirmed estimate")
    sources = report["assist"]["charge_request"]["sources"]
    permitted = set(read(work / "loads.json"))
    for spec in sources:
        permitted.intersection_update(spec["reference"])
        permitted.difference_update([spec["net"], *spec.get("victims", ())])
    check(trial["nets"] and set(trial["nets"]) <= permitted, "changed a non-return net")
    return screen


def stage(root, board, seed, arm, binary, cli):
    check(subprocess.check_output([str(cli), "version"], text=True).strip() == "10.0.9", "native version")
    src = root / "copper/jobs" / f"{board}-{seed}" / arm
    prior = read(src / "selected.json")
    check(intended(prior[-1]), "not a primary charge sign refusal")
    original = parent(root, board, seed, arm)
    check(original == read(src / "parent.json") and original["status"] == "saved"
          and bundle(src / "board.kicad_pcb") == original["files"], "unmatched parent")
    work = branch(root, board, seed, arm)
    work.mkdir(exist_ok=True, parents=True)
    for name in (*INPUTS[1::2], *["board" + k for k in original["files"]]):
        copy_verified(src / name, work / name)
    first = launch(work, "direct", binary, "board.kicad_pcb", "--assist", "--stage", "batch",
                   "--pitch", "auto", "--refine", *INPUTS)
    if not (work / "batch/batch.json").is_file():
        check(not first["trials"] and first["status"] == "held"
              and first["parent_sha256"] == original["sha256"], "unexpected missing result")
        detail = None
    else:
        second = launch(work, "replay", binary, "board.kicad_pcb", "--report", "batch/report.json",
                        "--variant", "all", "--stage", "repeat")
        check(first == second == read(work / "batch/batch.json"), "unbound supplemental batch")
        detail = audit(work, original, prior)
    result = child(root, original, work, first, "guarded", cli)
    if result["status"] in ("saved", "held"):
        check(detail is not None, "missing sign details")
        result["signs"] = detail["invalid_sign"]
        if result["status"] == "saved":
            pcb = work / "batch/guarded/board.kicad_pcb"
            result["physical_sha256"] = identity(pcb)
            check(result["physical_sha256"] not in {r.get("physical_sha256") for r in prior},
                  "duplicate sibling")
    result["previous_hold"] = prior[-1]["guard_hold"]
    result["previous_sha256"] = stamp(src / "selected.json")
    save(work / "selected.json", result)
    print(board, seed, arm, result["status"], result.get("counts"), flush=True)


def slate(root, board):
    primary, _, prior_hash = registered(root, board)
    rows, offers = [], []
    for seed in SEEDS:
        group = []
        for original in primary:
            if original["seed"] != seed:
                continue
            row = {k: v for k, v in original.items() if k not in ("alias", "alias_seed")}
            row["sensitivity"] = "retained" if row["status"] == "saved" else "not attempted"
            if intended(row):
                arm = row["parent"]
                previous = root / "copper/jobs" / f"{board}-{seed}" / arm / "selected.json"
                work = branch(root, board, seed, arm)
                result = read(work / "selected.json")
                check(result["previous_sha256"] == stamp(previous) and
                      all(result[k] == row[k] for k in ("arm", "board", "seed", "parent", "parent_sha256")),
                      "wrong primary sign trial")
                row = dict(result, sensitivity="new" if result["status"] == "saved" else "held")
            group.append(row)
        check(tuple(r["arm"] for r in group) == ARMS, "incomplete roster")
        for item in aliases(group):
            rows.append(item)
            if item["status"] != "saved":
                continue
            pcb = (branch(root, board, seed, item["parent"]) / "batch/guarded/board.kicad_pcb"
                   if item["sensitivity"] == "new" else location(root, item))
            check(stamp(pcb) == item["sha256"] and bundle(pcb) == item["files"]
                  and identity(pcb) == item["physical_sha256"], "changed saved layout")
            offers.append(dict(board=board, seed=seed, arm=item["arm"], file=str(pcb), sha256=stamp(pcb)))
    return rows, offers, prior_hash


def register(root, board):
    rows, offers, prior = slate(root, board)
    check(any(v["sensitivity"] == "new" for v in rows), "no new offer")
    directory = root / "copper/return"
    manifest = directory / (board + ".json")
    ledger = directory / (board + ".registration.json")
    save(manifest, offers)
    save(ledger, dict(board=board, rows=rows, wheels=WHEELS, return_wheel=GENERATOR,
                      primary_registration_sha256=prior, fieldplan_sha256=PLAN,
                      manifest_sha256=stamp(manifest)))
    print(ledger.name, stamp(ledger), "total", len(offers), "new", sum(r["sensitivity"] == "new" for r in rows))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("action", choices=("register", "stage"))
    parser.add_argument("board", choices=BOARDS)
    parser.add_argument("seed", type=int, choices=SEEDS, nargs="?")
    parser.add_argument("arm", choices=PARENTS, nargs="?")
    parser.add_argument("--cad", type=Path)
    args = parser.parse_args()
    base = args.root.resolve()
    binary = setup(base)
    if args.action == "stage":
        check(args.seed and args.arm and args.cad, "missing case or CAD executable")
        stage(base, args.board, args.seed, args.arm, binary, args.cad.resolve())
    else:
        register(base, args.board)
