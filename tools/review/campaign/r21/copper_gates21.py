# SPDX-License-Identifier: GPL-3.0-or-later
"""Resolve the ordinary native gates before R21 generates any copper edits."""

from argparse import ArgumentParser
from pathlib import Path
import sys

from copper21 import PARENTS, PLAN, check, read, save, stamp

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "r14"))


def export(root):
    import grade_registry
    import gates12

    work = root / "clean"
    plan = read(work / "plan/fieldplan.json")
    check(stamp(work / "plan/fieldplan.json") == PLAN, "changed experiment")
    seen = set()
    for done in sorted((work / "batches").glob("*/done")):
        audit = done.parent / "audit"
        found = grade_registry.index(audit)
        for key, (file_sha, native_file) in found.items():
            board, seed, arm = key
            if arm not in PARENTS:
                continue
            check(key not in seen, "duplicate primary assignment")
            seen.add(key)
            doc = gates12.readpacket(native_file)
            candidate = root / "runner/runs" / f"{board}-{seed}" / arm / "board.kicad_pcb"
            check(file_sha == stamp(candidate) and doc["code"] == plan["native"]
                  and doc["job"] == native_file.parent.name, "changed ordinary native receipt")
            gate = dict(board=board, seed=seed, arm=arm, file_sha256=file_sha,
                        strict=doc["result"]["strict"], receipt=str(native_file.relative_to(work)),
                        receipt_sha256=stamp(native_file), job=doc["job"],
                        manifest=read(audit / "history/native/0000.json")["manifest"])
            path = root / "copper/gates" / f"{board}-{seed}" / (arm + ".json")
            path.parent.mkdir(parents=True, exist_ok=True)
            if not path.exists():
                print(board, seed, arm, "strict" if gate["strict"] else "held")
            save(path, gate)
    return seen


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    print("registered primary receipts", len(export(p.parse_args().root.resolve())))
