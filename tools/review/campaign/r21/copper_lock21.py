# SPDX-License-Identifier: GPL-3.0-or-later
"""Commit registration, signed native inventories and menu decisions before field readback.

This step needs only the copper workspace. It never reads a graded interval or
judgment. A held, failed or unavailable menu still has an explicit receipt.
"""
from argparse import ArgumentParser
from pathlib import Path
import json

from copper21 import BOARDS, CONTROL, SEEDS, TREATMENT, check, read, stamp
from schedule21 import STUDIES


def snapshot(folder):
    registry = folder / "full/registration.json"
    inventory = folder / "portfolios/bindings.json"
    bindings = read(inventory)
    check(set(bindings)=={f"{b}-{s}" for b in BOARDS for s in SEEDS}, "missing native inventory")
    scheduled = {}
    for key in sorted(bindings):
        binding = folder / "portfolios" / key / "binding.json"
        check(stamp(binding)==bindings[key], "wrong native inventory")
        selected = scheduled[key] = {}
        for name in STUDIES:
            work = folder / "menu" / key / name
            receipt = work / "seal.json"
            data = read(receipt)
            check(data["study"]==name and data["binding"]==bindings[key]
                  and data["wheel"]==(CONTROL if name=="prior" else TREATMENT),
                  "wrong scheduled comparison")
            for step, item in data["steps"].items():
                check(step in {"preview","report","handoff"}
                      and stamp(work / (step+".json"))==item["sha256"]
                      and read(work / (step+".ticket"))==item, "unbound portable choice")
            selected[name] = stamp(receipt)
    return dict(registration=stamp(registry), bindings=stamp(inventory), decisions=scheduled)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="frozen copper workspace")
    print(json.dumps(snapshot(parser.parse_args().folder), indent=2, sort_keys=True))
