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
    parser.add_argument("--tracks", action="store_true", help="also check per-stroke power conservation")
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
        result = json.loads(json.dumps(inspect(board, loads, pitch=expected["pitch_mm"],
                                                tracks=args.tracks), allow_nan=False))
        assert result["results"].keys() == loads.keys()
        assert sha256(board.read_bytes()).hexdigest() == expected["sha256"]
        for key, value in expected["connectivity"].items():
            assert result["connectivity"][key] == value, (board.stem, key)
        for net, row in result["results"].items():
            ref = expected["cases"][net]
            if args.tracks and "error" not in row:
                import math
                attribution = row.pop("attribution")
                assert attribution.keys() == row["sheet_loss_W"].keys()
                accounted = sum(v[-1] for v in row["vias"])
                for layer, parts in attribution.items():
                    segment_loss = sum(t["exclusive_loss_W"] for t in parts["tracks"])
                    layer_loss = segment_loss + parts["shared_or_pour_W"]
                    assert math.isclose(layer_loss, row["sheet_loss_W"][layer], rel_tol=1e-7, abs_tol=1e-14)
                    accounted += layer_loss
                assert math.isclose(accounted, row["loss_W"], rel_tol=1e-5, abs_tol=1e-14)
            assert row == {k: v for k, v in ref.items() if k != "s"}, (board.stem, net)
            if "error" in row:
                withheld += 1
            else:
                cases += 1
    print(f"{len(files)} connectivity reports, {cases} DC paths and {withheld} withheld results matched")


if __name__ == "__main__":
    main()
