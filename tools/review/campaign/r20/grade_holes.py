# SPDX-License-Identifier: GPL-3.0-or-later
"""Generate a separate offline diagnostic for serialized non-plated mechanical holes."""
import argparse
from hashlib import sha256
from pathlib import Path
import inspect

SOURCE="48c7304ffda1f9940eb4cd105c9f3509b48a0bc9366dae4ef5755b76adfaebe6"


def hole_contract(original,contract):
    import copy
    clone=copy.copy(original)
    cu=list(clone.stackup.copper)
    clone.footprints=[]
    holes=[]
    for fp in original.footprints:
        part=copy.copy(fp)
        part.pads=[]
        for pad in fp.pads:
            p=copy.copy(pad)
            # No plated barrel, annulus, terminal, mask entry, paste,
            # slot or custom shape. Full copper list vs outer copper only.
            if (p.kind=="np_thru_hole" and not p.number and not p.net
                    and p.shape=="circle" and p.drill>0 and not p.slot
                    and p.size==(p.drill,p.drill) and p.offset==(0.,0.)
                    and not p.outline and not p.layer_shapes and len(cu)>2
                    and sorted(p.layers) in (["B.Cu","F.Cu"],sorted(cu))):
                holes.append((fp.ref,p.uuid,p.drill,p.lx,p.ly))
                p.layers=["F.Cu","B.Cu"]
            part.pads.append(p)
        clone.footprints.append(part)
    return contract(clone)["parts"],sorted(holes)


INSERT="""    if errors == ["parts"] and list(source.stackup.copper)==list(board.stackup.copper):
        one,h1=hole_contract(source,cold8.contract)
        two,h2=hole_contract(board,cold8.contract)
        if h1 and h1==h2 and one==two:
            errors.remove("parts")
            witness={"npth_without_annulus":h1}
"""


def generate(src,dest):
    if (sha256(src.read_bytes()).hexdigest()!=SOURCE or dest.name!="native10.py" or dest.exists()):
        raise ValueError("use the frozen native program and an empty scratch destination")
    anchor='    if "outline" in errors and source_path and submitted_path:'
    code=src.read_text()
    if code.count(anchor)!=1:
        raise ValueError("changed native identity")
    code=code.replace(anchor,INSERT+anchor)
    pos=code.index("def identity(")
    code=code[:pos]+inspect.getsource(hole_contract)+"\n\n"+code[pos:]
    compile(code,str(dest),"exec")
    dest.write_text(code)
    print(sha256(dest.read_bytes()).hexdigest())


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("source",type=Path)
    p.add_argument("target",type=Path)
    args=p.parse_args()
    generate(args.source,args.target)
