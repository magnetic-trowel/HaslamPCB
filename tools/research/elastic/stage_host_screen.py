# SPDX-License-Identifier: GPL-3.0-or-later
"""Report conditional CCM cooling bounds before launching host synthesis."""
import argparse
import json
from pathlib import Path

from haslam.board.kicad_file import load
from haslam.stage import host_screen, options


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("boards", nargs="+", type=Path)
    parser.add_argument("--hot", action="store_true", help="also examine Stage 12's hot sensitivity")
    args = parser.parse_args()
    for path in args.boards:
        row = dict(source=str(path), verified=False, cases=[])
        try:
            facts = options.operating_facts(path)
            if not facts:
                raise ValueError("missing operating facts")
            board = load(str(path))
            for hot in ([False, True] if args.hot else [False]):
                row["cases"].append(host_screen.screen(board, facts, hot=hot))
        except (ImportError, OSError, TypeError, ValueError, ArithmeticError, KeyError) as exc:
            row["error"] = str(exc)
        print(json.dumps(row, allow_nan=False), flush=True)


if __name__ == "__main__":
    main()
