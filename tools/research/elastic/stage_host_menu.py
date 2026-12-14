# SPDX-License-Identifier: GPL-3.0-or-later
"""Emit forced host variants or audit the resulting matched Elastic reports."""

import argparse
import json
from pathlib import Path

from haslam.stage import assembly, host_dual, host_menu, interface


def read(path):
    return json.loads(path.read_text())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    make = commands.add_parser("prepare")
    for k in ("early", "late", "intent", "out"):
        make.add_argument(k, type=Path)
    make.add_argument("--context", required=True)
    check = commands.add_parser("audit")
    for k in ("source", "menu", "results", "load"):
        check.add_argument(k, type=Path)
    check.add_argument("--dual", action="store_true")
    args = parser.parse_args()
    if args.action == "prepare":
        arms = host_menu.menu(read(args.early), read(args.late), args.context)
        intent = host_menu.host_intent(read(args.intent))
        args.out.mkdir(parents=True, exist_ok=False)
        for name, m in arms.items():
            if m is not None:
                (args.out / (name + ".json")).write_text(json.dumps(m))
        (args.out / "board.haslam_intent.json").write_text(json.dumps(intent))
        return

    load = read(args.load)
    original = interface.load(str(args.source))
    policy = assembly.permissions(original, str(args.source))
    rows = {}
    checks = interface.InterfaceChecks()
    for name in ("release", "early", "late"):
        d = args.results / name
        if not d.exists() and name != "release":
            rows[name] = dict(reason="not evaluated", qualified=False)
            continue
        module = None if name == "release" else read(args.menu / (name + ".json"))
        board = d / "board.kicad_pcb"
        if args.dual:
            row = host_dual.audit(
                read(d / "report.json"),
                module,
                interface.load(str(board)),
                policy,
                checks.fills(board),
                load["paths"],
            )
            row["targets"] = host_dual.propose(row, load.get("drills_mm", []))
            rows[name] = row
            continue
        rows[name] = host_menu.audit(
            read(d / "report.json"),
            module,
            interface.load(str(board)),
            policy,
            checks.fills(board),
            load["net"],
            load["contacts"],
            load["amps"],
        )
    print(
        json.dumps(
            dict(
                arms=rows,
                further_checks=(host_dual if args.dual else host_menu).finalists(rows),
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
