# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify content hashes for the frozen selector package and every board sidecar."""
from __future__ import annotations

import argparse
from pathlib import Path

import cold8
import verify


def references(manifest):
    """Match actual archival human copper to every start without inventing a human baseline."""
    out = {}
    for row in cold8.read(manifest):
        source=Path(row["data"])
        path=source/"human.kicad_pcb"
        if not path.is_file():
            continue
        files = {k:verify.sha(path.with_suffix(k))
                 for k in (".kicad_pcb",".kicad_pro",".kicad_dru") if path.with_suffix(k).is_file()}
        key=(row["board"],row["seed"])
        ref=dict(board=row["board"], seed=row["seed"], arm="human", chosen=True,
                 id="human", automatic=False, data=str(source), file=str(path), files=files,
                 pcb_sha256=files[".kicad_pcb"])
        if out.setdefault(key,ref)!=ref:
            raise ValueError("different human references for matched start")
    return list(out.values())


def inspect(manifest, frozen, pinned):
    if verify.sha(frozen)!=pinned:
        raise ValueError("unexpected campaign freeze")
    digests = cold8.read(frozen)
    if digests.get(manifest.name)!=verify.sha(manifest):
        raise ValueError("audit digest does not match the freeze")
    for name,expected in digests.items():
        if Path(name).name!=name or verify.sha(frozen.parent/name)!=expected:
            raise ValueError("campaign freeze mismatch")
    rows = cold8.read(manifest)
    files = []
    for i,entry in enumerate(rows):
        path = Path(entry["file"])
        if path.suffix!=".kicad_pcb" or not path.is_file():
            raise ValueError(f"missing board on row {i}")
        actual = {k:verify.sha(path.with_suffix(k))
                  for k in (".kicad_pcb",".kicad_pro",".kicad_dru") if path.with_suffix(k).is_file()}
        if actual!=entry["files"]:
            raise ValueError(f"submission or native rules changed on row {i}")
        files.append(actual)
    if verify.sha(frozen)!=pinned or digests[manifest.name]!=verify.sha(manifest):
        raise ValueError("manifest changed during provenance check")
    return dict(frozen_sha256=pinned,manifest_sha256=digests[manifest.name],digests=digests,
                submissions=files,count=len(files),unique=len({cold8.digest(f) for f in files}))


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("manifest",type=Path)
    cli.add_argument("frozen",type=Path)
    cli.add_argument("pinned_sha256")
    cli.add_argument("out",type=Path)
    cli.add_argument("--references",type=Path)
    a=cli.parse_args()
    record = inspect(a.manifest,a.frozen,a.pinned_sha256)
    cold8._write(a.out,record)
    if a.references:
        cold8._write(a.references,references(a.manifest))
    print(record["count"],record["unique"],record["manifest_sha256"])
