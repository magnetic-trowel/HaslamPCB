# SPDX-License-Identifier: GPL-3.0-or-later
"""Auxiliary FV on two geometry-bounded pitches, always separate from the reference."""
from pathlib import Path
import argparse

import gates12 as g
import inputs10 as fields
import dc10
import lock10 as lock
import score10
from verify import plain


def study(root,plan,board):
    binding=g.pin(plan)
    seen=set()
    for row,rec in g.frozen(root,root/"audit.json"):
        if row["board"]!=board or rec["job"] in seen:
            continue
        seen.add(rec["job"])
        dest=root/rec["job"]/"fv-near.json"
        key=dict(job=rec["job"],fieldplan=lock.sha(plan/"fieldplan.json"),
                 reference=lock.sha(dc10.__file__),script=lock.sha(__file__))
        if dest.exists():
            if g.readpacket(dest)["binding"]!=key:
                raise ValueError("changed reference")
            continue
        native,saved=g.entry(root,binding,row,rec)
        if saved is None:
            continue
        _,b,fills=saved
        cfg=fields.inputs(row["data"],b)
        # Keep the original finest spacing. Request the second support
        # at 80/65 times that spacing instead of 100/65, whatever the
        # outcome. Both contact models, phases and overlay tests remain.
        dc=plain(dc10.dc_study(b,fills,cfg,pitches=(.08,.065)))
        fine=binding["boards"][board]["geometry"]["reference_mm"][-1]
        if fine!=dc["pitches_mm"][-1] or len(set(dc["pitches_mm"]))!=2:
            raise ValueError("changed finest FV grid")
        axes=score10.finite_volume(dc) if dc["complete"] else {}
        g.save(dest,dict(binding=key,dc=dc,axes=axes))
        print(board,rec["job"][:12],dc["pitches_mm"],dc["complete"],round(dc["seconds"],2),flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    parser.add_argument("plan",type=Path)
    parser.add_argument("board")
    args=parser.parse_args()
    study(args.root,args.plan,args.board)
