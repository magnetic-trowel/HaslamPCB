# SPDX-License-Identifier: GPL-3.0-or-later
"""Re-solve DC on the successful stage_reopen exports at the original full-board pad injections."""
import argparse
import json
from pathlib import Path

from haslam.board.kicad_file import load
from haslam.physics.feeds import pad_currents
from haslam.route.critical_recheck import fills_of
from haslam.stage.dc_screen import screen
from haslam.stage.options import operating_facts


def evaluate(folder):
    for doc in sorted(folder.glob("*/stage.json")):
        output = doc.with_name("sheet.json")
        if output.exists():
            continue
        data = json.loads(doc.read_text())
        source = Path(data["board"])
        results = []
        if data["modules"]:
            plan = pad_currents(load(str(source.parent / "stage.work/board.kicad_pcb")), operating_facts(source))
            for module in data["modules"]:
                path = module["source"]["stage_board"]
                rows = screen(load(path), fills_of(path), module["escapes"], plan)
                results.append(dict(cells=module["cells"], nets=rows))
        output.write_text(json.dumps(results))
        print(doc.parent.name, [len(r["nets"]) for r in results], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folders", type=Path, nargs="+")
    for folder in parser.parse_args().folders:
        evaluate(folder)
