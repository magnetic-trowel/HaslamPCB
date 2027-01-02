# SPDX-License-Identifier: GPL-3.0-or-later
"""Identify mechanical mounting holes that carry no signal, regardless of punctuation."""
from pathlib import Path
import json
import re


def mounting(fp):
    description=re.sub("[^a-z0-9]+","",(fp.lib_id+" "+fp.value).lower())
    return bool(fp.pads and all(not pad.net for pad in fp.pads) and
                re.search("mount(?:ing)?hole",description))


def supplement(source,spec,dest):
    from haslam.board.kicad_file import load
    item=json.loads(spec.read_text())
    key,=(k for k,v in item.items() if v["name"]=="camera")
    cfg=item[key]
    board=load(source)
    additional=sorted(fp.ref for fp in board.footprints if mounting(fp))
    if not additional:
        raise ValueError("no newly protected references")
    cfg["fixed"]=sorted(set(cfg["fixed"])|set(additional))
    dest.write_text(json.dumps({key:cfg},indent=2)+"\n")
    print("exact mechanical witness",additional)


if __name__=="__main__":
    import sys
    supplement(*map(Path,sys.argv[1:]))
