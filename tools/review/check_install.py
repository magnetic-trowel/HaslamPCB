# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise an installed wheel without access to a checkout, editor or router."""
import argparse
from hashlib import sha256
from importlib.util import find_spec
import json
from pathlib import Path
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("boards", type=Path)
    parser.add_argument("expected", type=Path, help="standalone results from review_dc.py")
    parser.add_argument("--reference", type=Path, help="original injections including withheld cases")
    args = parser.parse_args()
    if not sys.flags.isolated or not __debug__:
        parser.error("use python -I with assertions enabled")
    for dependency in ("haslam", "pcbnew", "ortools", "numba", "optuna"):
        assert find_spec(dependency) is None, dependency

    def block(event, params):
        if event in ("subprocess.Popen", "socket.connect", "os.system"):
            raise RuntimeError(event)
    sys.addaudithook(block)
    from haslam_review.review.__main__ import inspect
    files = sorted(args.boards.glob("*.kicad_pcb"))
    assert files, "no board fixtures"
    cases = withheld = 0
    for board in files:
        expected = json.loads((args.expected / (board.stem+".json")).read_text())
        assert sha256(board.read_bytes()).hexdigest() == expected["sha256"]
        loads = {k: row["injection_A"] for k, row in expected["cases"].items() if "error" not in row}
        if args.reference:
            reference = json.loads((args.reference / (board.stem+".json")).read_text())
            assert reference["sha256"] == expected["sha256"]
            loads = {k: row["injection"] for k, row in reference["cases"].items()}
        result = json.loads(json.dumps(inspect(board, loads, pitch=expected["pitch_mm"]), allow_nan=False))
        assert result["results"].keys() == loads.keys()
        assert sha256(board.read_bytes()).hexdigest() == expected["sha256"]
        for key, value in expected["connectivity"].items():
            assert result["connectivity"][key] == value, (board.stem, key)
        for net, row in result["results"].items():
            ref = expected["cases"][net]
            assert row == {k: v for k, v in ref.items() if k != "s"}, (board.stem, net)
            if "error" in row:
                withheld += 1
            else:
                cases += 1
    print(f"{len(files)} connectivity reports, {cases} DC paths and {withheld} withheld results matched")


if __name__ == "__main__":
    main()
