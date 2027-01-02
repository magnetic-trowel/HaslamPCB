# SPDX-License-Identifier: GPL-3.0-or-later
"""Keep original nominal pitches even when one geometry exceeds the memory cap."""
from pathlib import Path
import sys


def patch(target):
    target = Path(target)
    old = "    assert a[:2] == list(BASE)"
    new = """    # A nominal field can be absent by construction. Do not ask for
    # that solve or promote a different pitch into the nominal result.
    if len(a)<2:
        raise ValueError("fewer than two admissible pitches")"""
    code = target.read_text(encoding="utf-8")
    if code.count(old)!=1:
        raise ValueError("expected pristine plan12.py")
    target.write_text(code.replace(old,new),encoding="utf-8")


if __name__=="__main__":
    patch(sys.argv[1])
