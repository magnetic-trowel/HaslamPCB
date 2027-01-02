# SPDX-License-Identifier: GPL-3.0-or-later
"""Separate shared-draft decisions from blank layout yield and pooled menus."""
from argparse import ArgumentParser
from pathlib import Path
from collections import Counter

from assess15 import collect, probes, eligible, reference, direct, validated, write, read
from ablate15 import records, thermal
from proof15 import inspect, verify
from views15 import render
from index15 import page

HERE=Path(__file__).resolve().parent
BOARDS=("lamps","digit","codec","preamp")
SEEDS=(25117,62057)
SETTINGS=dict(boards=BOARDS,seeds=SEEDS,folder=HERE,edition=18)
MATCH={"first":"capacity","revision":"capacity2"}
RIVALS={"first":{"Astra":"raw","R17":"fit"},"revision":{"Astra":"retry","R17":"hybrid","parent":"fit"}}


def contrasts(root,b,s):
    p=records(root/"grade"/("both-"+b),s,SEEDS)
    for phase,child in MATCH.items():
        a=p[child]
        for label,name in dict(RIVALS[phase],human="human",as_saved="human").items():
            rival=p[name]
            ok=(reference if label=="as_saved" else eligible)(rival)
            paired=eligible(a) and ok
            if paired and a["case"]!=rival["case"]:
                raise ValueError("cases differ")
            for group,key in probes(b,HERE,18)+[("aux","heat_sensitivity")]:
                if not paired:
                    sign="no pair"
                elif group=="aux":
                    sign=thermal([a],[rival])
                else:
                    sign=direct(a,rival,group,key)
                    if sign in ("lower","higher"):
                        x,y=(a,rival) if sign=="lower" else (rival,a)
                        verify(group,key,[x],[y])
                yield dict(board=b,seed=s,phase=phase,right=label,axis=key,left_ok=eligible(a),
                           right_ok=ok,same=paired and a["artifact_sha"]==rival["artifact_sha"],
                           decision=sign)


def main(root,out,mode):
    grade=root/"grade"
    if mode=="primary":
        collect(grade,out/"analysis",False,**SETTINGS)
        inspect(grade,out/"analysis","R18","R17")
        rows=[r for b in BOARDS for s in SEEDS for r in contrasts(root,b,s)]
        write(out/"separate.csv",rows)
        for phase in MATCH:
            for rival in [*RIVALS[phase],"human","as_saved"]:
                print(phase,rival,Counter(r["decision"] for r in rows
                      if r["phase"]==phase and r["right"]==rival and r["axis"]=="dc_W"))
    elif mode=="gallery":
        render(grade,out/"boards",False,**SETTINGS)
        view=page(out,BOARDS,SEEDS,18).replace("Where did earlier physics help?",
             "Which layouts led on each objective?").replace(
             "Separate revisions see only their own feedback.",
             "All revisions use the same R17 draft. Astra revises using native feedback, "
             "R17 uses loss-driven mutations and R18 uses joint placement and copper estimates. "
             "The pooled table compares available drawings, not independent end-to-end runs.")
        view=view.replace('Human originals passed as submitted.', 'Only human references passing mechanical and native checks participate.')
        (out.parent/"R18-winners.html").write_text(view,encoding="utf8")


if __name__=="__main__":
    p=ArgumentParser()
    p.add_argument("root",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("mode",choices=["primary","gallery"])
    main(**vars(p.parse_args()))
