# SPDX-License-Identifier: GPL-3.0-or-later
"""Attach public arm metadata after, and independently of, frozen measurements."""
from __future__ import annotations

import argparse
from pathlib import Path

import cold8
import verify


def attach(index, manifest):
    head = verify.sha(index)
    content = cold8.read(index)
    if verify.sha(manifest)!=content["manifest_sha256"]:
        raise ValueError("manifest does not match the frozen measurement")
    records = sorted(enumerate(cold8.read(manifest)),key=lambda t:not t[1]["chosen"])
    if len(records)!=len(content["candidates"]):
        raise ValueError("row count changed")
    for (number,original),row in zip(records,content["candidates"]):
        if (any(row[k]!=original[k] for k in ("board","seed","arm","chosen")) or
                verify.sha(Path(original["file"]))!=row["pcb_sha256"]):
            raise ValueError("aliased arm or submission changed")
        if "files" in original:
            entry = content["records"].get(row["code"])
            if entry and not entry.get("error") and original["files"] != entry["key"]["files"]:
                raise ValueError("submission files differ from the frozen receipt")
        row["source_ordinal"] = number
        for key in ("id","automatic"):
            if key in original:
                row[key] = original[key]
    if head!=verify.sha(index) or verify.sha(manifest)!=content["manifest_sha256"]:
        raise ValueError("inputs changed while attaching arm metadata")
    return dict(content, original_index_sha256=head)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("index",type=Path)
    parser.add_argument("manifest",type=Path)
    parser.add_argument("out",type=Path)
    args=parser.parse_args()
    if args.out.resolve() in {args.manifest.resolve(),args.index.resolve()}:
        raise ValueError("use a separate destination for labeled evidence")
    cold8._write(args.out,attach(args.index,args.manifest))
