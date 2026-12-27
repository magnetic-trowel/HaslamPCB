# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Join immutable slot trees without overwriting or counting aborted attempts."""
from pathlib import Path
from compare19n16 import read
import sys


def collect(folder,arms,restarts=None):
    folder.mkdir()
    for part in ("checked","receipts"):
        (folder/part).mkdir()
    for arm,root,receipts in arms:
        for job in receipts.glob(arm+"-*.run.json"):
            name=job.name.split(".")[0]
            actual=(restarts or {}).get(name,root)
            work=actual/name
            if not work.is_dir():
                continue
            # A completed receipt, board and every audited slot must come
            # from the same tree. Reject a stale or partially replayed run.
            slots=read(work/"slots.json")
            if read(job)["slots"]!=slots:
                raise ValueError("mismatched slot receipt "+name)
            (folder/name).symlink_to(work.resolve(),target_is_directory=True)
            (folder/"receipts"/job.name).symlink_to(job.resolve())
            for slot in slots:
                prefix=name+"-"+slot["tag"]
                receipt=actual/"checked"/(prefix+".check.json")
                ok=read(receipt)["eligible"]
                exports=actual/"checked"
                for f in [*exports.glob(prefix+".*"),*exports.glob(prefix+"?.Cu.wkb")]:
                    if ok or f==receipt:
                        (folder/"checked"/f.name).symlink_to(f.resolve())


if __name__=="__main__":
    dest,prev,prior,work,records=map(Path,sys.argv[1:6])
    restarts={path.name:path.parent for path in map(Path,sys.argv[6:])}
    collect(dest,[("old",prev,prior),("new",prev,prior),("m17",work,records)],restarts)
