# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare named directories containing matched stage_operating.py outputs."""
import argparse
import json
from pathlib import Path

from haslam.stage.operating_cases import compare_envelopes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", type=Path, nargs="+")
    parser.add_argument("--tolerance", type=float, default=0., help="allowed nominal copper loss increase as fraction")
    args = parser.parse_args()
    data = {str(path): json.loads((path / "envelope.json").read_text()) for path in args.results}
    print(json.dumps(compare_envelopes(data, args.tolerance), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
