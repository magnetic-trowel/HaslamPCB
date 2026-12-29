# SPDX-License-Identifier: GPL-3.0-or-later
"""Predeclare direct-drawing ballots, retaining both first drafts."""
from pathlib import Path
from argparse import ArgumentParser
from experiment9 import save
from vote10 import build


def make(root):
    origin=root/"first"
    def spec(arm, paths, measured):
        return dict(origin=str(origin),arm=arm,detailed=True,assisted=measured,
                    alternatives={f"turn{i+1}":str(root/path/"{key}") for i,path in enumerate(paths)})
    def terms(stem,policy):
        return [n+policy for n in ("first",*(stem+str(k).zfill(2) for k in range(2,5)))]
    common=terms("native","literal")
    aided=terms("help","assisted")
    return [spec("native",common,False),spec("hybrid",aided,True),
            spec("hybridblind",aided,False),spec("literal1",common[:1],False),
            spec("hybrid1",aided[:1],False)]


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("spool",type=Path)
    a=p.parse_args()
    groups=make(a.root)
    save(a.root/"draw-vote.json",groups)
    build(groups,a.spool)
