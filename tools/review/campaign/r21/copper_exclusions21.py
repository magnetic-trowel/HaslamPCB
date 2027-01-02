# SPDX-License-Identifier: GPL-3.0-or-later
"""Record assigned slots with no candidate. Does not open CAD or run an editor."""
from argparse import ArgumentParser
from pathlib import Path

from copper21 import BOARDS, PARENTS, ROLES, SEEDS, check, parent, save, verify_plan


def absence(candidate):
    check(candidate["status"] in {"unavailable", "anchor hold", "native hold"},
          "eligible candidates cannot be replaced by a missing slot")
    check(candidate["status"] != "anchor hold" or
          (candidate.get("anchor_pass") is False and candidate.get("moved_refs")),
          "anchor veto missing")
    board, seed, arm = (candidate[k] for k in ("board", "seed", "arm"))
    source = candidate.get("sha256")
    selected = [candidate]
    missing = []
    for role in ROLES:
        selected.append(dict(board=board, seed=seed, arm=arm+role, role=role,
                             parent=arm, parent_sha256=source, status="no draft", sha256=None))
        if role != "local":
            missing.append(dict(board=board, seed=seed, family=arm, role=role,
                                parent=source, R20_routes=None, R21_routes=None, status="no parent"))
    return selected, missing


def record(root, board, seed, arm):
    candidate = parent(root, board, seed, arm)
    selected, missing = absence(candidate)
    key = Path(f"{board}-{seed}") / arm
    work = root / "copper/jobs" / key
    control = root / "copper/control" / key
    for d in (work, control):
        d.mkdir(exist_ok=True, parents=True)
        check(all(f.name in {"parent.json", "selected.json", "parity.json"} for f in d.iterdir()),
              "unexpected files in absent assignment")
    save(work / "parent.json", candidate)
    save(work / "selected.json", selected)
    save(control / "parity.json", missing)
    print(key, candidate["status"], candidate.get("reason"), "no edits attempted", flush=True)


def empty_inventory(root, board):
    """Only empty, unsigned-for-selection menus. No CAD calls, solver calls or copied designs."""
    from copper21 import CONTROL, TREATMENT, read, stamp
    from portfolio21 import prepare, registered
    from schedule21 import STUDIES

    ledger, slate, _ = registered(root, board)
    check(not slate and all(row["status"] in {"anchor hold", "native hold", "unavailable", "no draft"}
                            for row in ledger), "eligible assignments present")
    for seed in SEEDS:
        folder, manifest = prepare(root, board, seed)
        check(not manifest["boards"] and not read(folder / "aliases.json"), "candidate in empty inventory")
        key = folder.name
        for study in STUDIES:
            missed = dict(binding=stamp(folder / "binding.json"), study=study, steps={},
                          wheel=CONTROL if study=="prior" else TREATMENT,
                          status="insufficient distinct candidates")
            if study == "prior":
                evidence = root / "copper/control" / key / "hybrid/parity.json"
                check(all(r["status"]=="no parent" for r in read(evidence)), "unexpected prior")
                missed["parity"] = stamp(evidence)
            menu = root / "copper/menu" / key / study
            menu.mkdir(exist_ok=True,parents=True)
            save(menu / "seal.json", missed)
        print(key, "zero candidates, zero solver calls", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("board", choices=BOARDS)
    parser.add_argument("seed", type=int, choices=SEEDS, nargs="?")
    parser.add_argument("arm", choices=PARENTS, nargs="?")
    args = parser.parse_args()
    root = args.root.resolve()
    verify_plan(root)
    if args.seed is None and args.arm is None:
        empty_inventory(root, args.board)
    else:
        check(args.seed and args.arm, "expected both seed and arm")
        record(root, args.board, args.seed, args.arm)
