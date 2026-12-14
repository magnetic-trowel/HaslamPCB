# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare isolated reports with matched operating cases and two thermal meshes."""
import argparse
import json
from pathlib import Path

from haslam.stage.cycle_envelope import compare


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("control", type=Path)
    parser.add_argument("challenger", type=Path)
    parser.add_argument("--scale", type=float, default=1., help="common winding DCR factor")
    args = parser.parse_args()
    a, b = (json.loads(path.read_text()) for path in (args.control, args.challenger))
    print(json.dumps(compare(a, b, scale=args.scale), indent=2, allow_nan=False))
