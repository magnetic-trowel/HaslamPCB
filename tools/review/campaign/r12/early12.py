# SPDX-License-Identifier: GPL-3.0-or-later
"""Release a prefix of irrevocably chosen routed parents while unrelated jobs finish.

An available board later in the declared order must wait for every preceding
slot, including an explicit skip. Completion order can affect batch membership
and has no influence on the final set of parents.
"""
from argparse import ArgumentParser
from pathlib import Path

from decide12 import DRAFTS, attempts, submitted
from experiment9 import files, read, save, sha
from sources12 import verify


def eligible(root, jobs, roles):
    pending = set()
    accepted = {}
    for key,j in sorted(jobs.items(),key=lambda t:(t[1]["seed"], t[0])):
        board = j["board"]
        if board in pending or board in accepted:
            continue
        for name in DRAFTS:
            path = root/"runs"/key/name
            if not (path/"result.json").exists() and not path.with_suffix(".skip").exists():
                pending.add(board)
                break
            _,row,p = next(attempts(root,key,j,[name]))
            if submitted(row):
                accepted[board] = dict(board=board,seed=j["seed"],data=j["data"],slot=name,
                                       file=str(p),files=files(p),priorities=roles[board]["priorities"])
                break
    return accepted,pending


def batch(root, prior, *, dest=None, verify_final=False):
    verify(root/"selection")
    candidates,waiting = eligible(root,read(root/"common/inputs.json"),read(root/"roles/roles.json"))
    released = {}
    for path,receipt in prior:
        if sha(Path(path))!=receipt:
            raise ValueError("prior release changed")
        for key,j in read(Path(path)).items():
            if key in released or candidates.get(key)!=j:
                raise ValueError("duplicate or inconsistent release")
            released[key]=j
    if verify_final:
        if waiting or candidates!=released or candidates!=read(root/"routed12/parents.json"):
            raise ValueError("early releases do not match final selection")
        print("matched",len(released))
        return
    add = {key:j for key,j in candidates.items() if key not in released}
    if add:
        if dest.exists():
            raise FileExistsError(dest)
        save(dest,add)
        print(sha(dest),len(add),"new")
    print(len(released),"previous",len(waiting),"pending")


if __name__=="__main__":
    ap=ArgumentParser(description=__doc__)
    ap.add_argument("root",type=Path)
    group=ap.add_mutually_exclusive_group(required=True)
    group.add_argument("--dest",type=Path)
    group.add_argument("--verify-final",action="store_true")
    ap.add_argument("--prior",action="append",nargs=2,metavar=("FILE","SHA256"),default=[])
    batch(**vars(ap.parse_args()))
