# SPDX-License-Identifier: GPL-3.0-or-later
"""Test an extracted trusted skill with Python -I in a numerical-only environment."""
import argparse
from hashlib import sha256
from importlib.util import find_spec
from pathlib import Path
import runpy
import sys


def verify(folder):
    folder=folder.resolve()
    source=folder/"scripts/haslam-review.pyz"
    if not sys.flags.isolated or not __debug__:
        raise ValueError("use python -I with assertions enabled")
    for line in (folder/"SHA256SUMS").read_text(encoding="utf-8").splitlines():
        checksum,name=line.split("  ",1)
        p=(folder/name).resolve(strict=True)
        if not p.is_relative_to(folder) or sha256(p.read_bytes()).hexdigest()!=checksum:
            raise ValueError("mismatched skill member")
    for lib in ("haslam","haslam_review","pcbnew"):
        if find_spec(lib) is not None:
            raise ValueError("use an interpreter with only the numerical dependencies")
    sys.path.insert(0,str(source))
    # The readback path cannot require a solver just because the report
    # includes proposed copper or exposure measurements.
    from haslam_review.review.edit_exposure import compact
    brief=compact(dict(available=True, gaps=[], facing=[]))
    assert brief["available"] and not any(k in sys.modules for k in ("shapely","scipy","numpy"))
    from haslam_review.board import dru_vocab
    assert Path(dru_vocab.__file__).is_relative_to(source)
    names=dru_vocab.labels()
    assert names and all(dru_vocab.load(label) for label in names)
    print("Verified rule tables",names)
    runpy.run_path(str(Path(__file__).with_name("smoke_install.py")),run_name="__main__")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder",type=Path)
    verify(p.parse_args().folder)
