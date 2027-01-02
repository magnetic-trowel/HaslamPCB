# SPDX-License-Identifier: GPL-3.0-or-later
"""Measure whether the old combined, balanced and guarded proposals changed on the actual routed parents."""
from argparse import ArgumentParser
from pathlib import Path

from copper21 import (BOARDS, CONTROL, INPUTS, PARENTS, SEEDS, TREATMENT, bundle, check,
                      copy_verified, digest, launch, location, parent, read, save, stamp, verify_plan)


def inventory(folder, batch, label):
    rows = [t for t in batch["trials"] if t["role"] == label]
    if not rows:
        return None
    trial, = rows
    board = folder / "batch" / label
    receipt = read(board / "receipt.json")
    check(digest(receipt) == trial["receipt_sha256"] and receipt["variant"] == trial["id"]
          and receipt["parent_sha256"] == batch["parent_sha256"], "wrong route receipt")
    for name, original in receipt["files"].items():
        target = board / name
        if name == "board.kicad_pcb" and (board / "dry.kicad_pcb").is_file():
            target = board / "dry.kicad_pcb"
        check(stamp(target) == original, "changed dry files")
    return digest(receipt["routes"])


def records(root, board, seed, arm, *, stage=False):
    folder = root / "copper"
    candidate = parent(root, board, seed, arm)
    short = Path(f"{board}-{seed}") / arm
    current, baseline = [folder / k / short for k in ("jobs", "control")]
    check(candidate == read(current / "parent.json"), "unbound parent")
    if stage:
        baseline.mkdir(exist_ok=True, parents=True)
    rows = []
    binary = folder / "wheels/haslam_review-0.18.5-py3-none-any.whl"
    check(stamp(binary) == CONTROL, "changed R20 control")
    if candidate["status"] == "saved":
        if stage:
            for name in (*INPUTS[1::2], *["board" + k for k in candidate["files"]]):
                copy_verified(current / name, baseline / name)
            launch(baseline, "direct", binary, "board.kicad_pcb", "--assist", "--stage", "batch",
                   "--pitch", "auto", "--refine", *INPUTS)
        check(bundle(location(root, candidate)) == candidate["files"], "changed source")
        batches = []
        for path, wheel in ((baseline, CONTROL), (current, TREATMENT)):
            call = read(path / "direct.run.json")
            batch = read(path / "direct.json")
            check(call["binding"]["wheel"] == wheel and call["output"] == stamp(path / "direct.json")
                  and batch["parent_sha256"] == candidate["sha256"] and
                  bundle(path / "board.kicad_pcb") == candidate["files"] and
                  all(stamp(current / f) == stamp(path / f) for f in INPUTS[1::2]), "unmatched inputs")
            batches.append(batch)
        check(read(current / "direct.run.json")["binding"]["args"] ==
              read(baseline / "direct.run.json")["binding"]["args"], "different staging commands")
    for role in ("combined", "balanced", "guarded"):
        a, b = None, None
        status = "no parent"
        if candidate["status"] == "saved":
            a, b = [inventory(f, x, role) for f, x in zip((baseline, current), batches, strict=True)]
            status = ("same" if a == b else "different") if a and b else ("both absent" if not a and not b else "missing")
        rows.append(dict(board=board, seed=seed, family=arm, role=role, parent=candidate.get("sha256"),
                         R20_routes=a, R21_routes=b, status=status))
    if stage:
        save(baseline / "parity.json", rows)
    check(read(baseline / "parity.json") == rows, "different parity decision")
    return rows


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("board", choices=BOARDS)
    parser.add_argument("seed", type=int, choices=SEEDS)
    parser.add_argument("arm", choices=PARENTS)
    args = parser.parse_args()
    root = args.root.resolve()
    verify_plan(root)
    results = records(root, args.board, args.seed, args.arm, stage=True)
    print(args.board, args.seed, args.arm, *(v["status"] for v in results), flush=True)
