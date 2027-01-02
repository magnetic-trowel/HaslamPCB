# SPDX-License-Identifier: GPL-3.0-or-later
"""Generate a separate installed-layer diagnostic, requiring a new plan and grade root."""
from argparse import ArgumentParser
from pathlib import Path
from hashlib import sha256

SOURCE="48c7304ffda1f9940eb4cd105c9f3509b48a0bc9366dae4ef5755b76adfaebe6"

INSERT="""    if errors == ["parts"]:
        # Use the R12 installed-copper contract only on two-layer
        # stacks. Never mutate the geometry or board used for physics.
        import copy
        import re
        def installed(original):
            clone=copy.copy(original)
            clone.footprints=[]
            for fp in original.footprints:
                part=copy.copy(fp)
                part.pads=[]
                for pad in fp.pads:
                    contact=copy.copy(pad)
                    contact.layers=[x for x in pad.layers if
                        not re.fullmatch(r"In(?:[1-9]|[12][0-9]|30)\\.Cu",x)]
                    part.pads.append(contact)
                clone.footprints.append(part)
            return cold8.contract(clone)["parts"]
        if (list(source.stackup.copper)==list(board.stackup.copper)==["F.Cu","B.Cu"]
                and installed(source)==installed(board)):
            errors.remove("parts")
            witness={"installed_layer_diagnostic": True}
"""


def generate(src,dest):
    if sha256(src.read_bytes()).hexdigest()!=SOURCE or dest.exists() or dest.name!="native10.py":
        raise ValueError("use the frozen source and a fresh destination")
    code=src.read_text()
    anchor='    if "outline" in errors and source_path and submitted_path:'
    if code.count(anchor)!=1:
        raise ValueError("expected exact identity function")
    merged=code.replace(anchor,INSERT+anchor)
    compile(merged,str(dest),"exec")
    dest.write_text(merged)
    print(sha256(dest.read_bytes()).hexdigest())


if __name__=="__main__":
    p=ArgumentParser()
    p.add_argument("src",type=Path)
    p.add_argument("dest",type=Path)
    args=p.parse_args()
    generate(args.src,args.dest)
