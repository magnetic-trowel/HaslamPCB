# SPDX-License-Identifier: GPL-3.0-or-later
"""Auxiliary FV with a fixed pair and the original active-cell cap, always separate from the reference."""
from pathlib import Path
import argparse

import gates12 as g
import inputs10 as fields
import dc10
import lock10 as lock
import score10
from importlib.util import module_from_spec, spec_from_file_location


def active_module():
    # Separate instance of the unmodified referee. Only the pitch planner
    # changes. Each finite-volume solve still guards allocated cells.
    spec=spec_from_file_location("active_fv",dc10.__file__)
    module=module_from_spec(spec)
    spec.loader.exec_module(module)
    module.mesh_sizes=lambda board,requested:list(requested)
    return module
from verify import plain


def study(root,plan,board):
    binding=g.pin(plan)
    study_model=active_module()
    seen=set()
    for row,rec in g.frozen(root,root/"audit.json"):
        if row["board"]!=board or rec["job"] in seen:
            continue
        seen.add(rec["job"])
        dest=root/rec["job"]/"fv-active.json"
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
        # Two fixed pitches from the PEEC support ladder. Preserve all original
        # phases, pads, overlays, checks and solver-level budget.
        pitches=(.15,.125)
        dc=plain(study_model.dc_study(b,fills,cfg,pitches=pitches))
        if dc["pitches_mm"]!=list(pitches):
            raise ValueError("changed FV grid")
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
