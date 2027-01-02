# SPDX-License-Identifier: GPL-3.0-or-later
"""R14 blinded nominations and independent R12 referee exports."""
from argparse import ArgumentParser
from contextlib import contextmanager
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"r13"))
import grade13 as sheets

CONTROL = "6198ec0ff96f0c027ace32a35ef898779304856ffbce36a1df6f34cfc4fc6cfd"
FIRST = {"raw":"Unaided Astra", "fit":"R13", "capacity":"R14", "human":"Published layout"}
SECOND = {"retry":"Unaided retry", "hybrid":"R13 retry", "capacity2":"R14 retry", "human":"Published layout"}


def nominate(plan, runs, out, second, digest):
    import lock10 as lock
    if not re.fullmatch("[a-f0-9]{64}",digest) or digest == CONTROL:
        raise ValueError("independent R14 wheel checksum required")
    for row in lock.read(plan/"humans.json"):
        for arm in (SECOND if second else FIRST):
            folder = runs / f"{row['board']}-{row['seed']}" / arm
            if arm=="human" or not (folder/"result.json").exists():
                continue
            trial = lock.read(folder/"result.json")
            if (folder/"board.kicad_pcb").is_file() and arm not in ("raw","retry"):
                if trial.get("status")=="failed" and "sha256" not in trial:
                    continue
                expected = digest if arm in ("capacity","capacity2") else CONTROL
                if trial.get("planner_sha256") != expected:
                    raise ValueError("changed planner for "+folder.name)
    with submitted_view(runs) as evidence:
        sheets.export(plan,evidence,out,second)


@contextmanager
def submitted_view(runs):
    """Pass only submitted board files and every immutable status to the slot checker."""
    from tempfile import TemporaryDirectory
    import json
    import shutil
    if not runs:
        yield None
        return
    with TemporaryDirectory() as work:
        evidence=Path(work)
        for result in runs.glob("*/*/result.json"):
            # A failed route can leave a partial file without a binding.
            # It consumes its slot and cannot become a candidate.
            row=json.loads(result.read_text())
            directory=evidence/result.parent.relative_to(runs)
            directory.mkdir(parents=True)
            shutil.copyfile(result,directory/result.name)
            board=result.parent/"board.kicad_pcb"
            if board.exists() and not (row.get("status")=="failed" and "sha256" not in row):
                (directory/board.name).symlink_to(board.resolve())
        yield evidence


def plates(root,out,scope,second=False,runs=None,display=None):
    with submitted_view(runs) as evidence:
        sheets.plates(root,out,scope,second,evidence,display)


def main():
    # Each invocation runs one protocol. Bind directory labels to their
    # actual runner strategies independently of their marketing names.
    sheets.ARMS, sheets.SECOND = FIRST, SECOND
    sheets.RUNNER = {k:"layout" for k in ("fit","capacity","hybrid","capacity2")}
    sheets.RUNNER["retry"] = "raw"
    parser = ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(required=True)
    p = subs.add_parser("export")
    p.add_argument("plan",type=Path)
    p.add_argument("runs",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("--second",action="store_true")
    p.add_argument("--digest",required=True)
    p.set_defaults(func=nominate)
    p = subs.add_parser("plates")
    p.add_argument("root",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("--runs",type=Path)
    p.add_argument("--display",nargs="+")
    p.add_argument("--second",action="store_true")
    p.add_argument("--scope",choices=["nominal","paired"],default="paired")
    p.set_defaults(func=plates)
    args = vars(parser.parse_args())
    args.pop("func")(**args)


if __name__ == "__main__":
    main()
