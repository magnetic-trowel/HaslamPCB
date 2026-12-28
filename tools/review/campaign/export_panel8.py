# SPDX-License-Identifier: GPL-3.0-or-later
"""Portable package of matched, independently checked placement trials.

Read the two content-addressed finish8 panels. Validate chosen labels
against measured reports and emit replayable manifests without logs or
service traffic. Stage in a fresh location, then check every member.
"""
import argparse
from collections import Counter
from hashlib import sha256
from pathlib import Path
import re
from zipfile import ZipFile

from bundle8 import Bundle,encoded
from fixtures8 import read,sha
from panel8 import comparison


INTRO="""# R8 placement and copper comparisons

Each folder under cases/ pairs one placement with two independent edits.
Try this in the extracted directory with the separate offline reviewer.

    haslam-review --portfolio cases/buck5-211/joint/portfolio.json --next
    haslam-review --portfolio cases/buck5-211/joint/portfolio.json --summary --limit 0
    haslam-review --portfolio cases/buck5-211/joint/portfolio.json --refine --next

The portfolios use the saved, refilled boards and the actual requests.
All trials were generated on the same parent. The second trial is a
different proposal on that parent. The pictures and index.csv show
a separate cold assessment with the full sheet method. A different
geometry reader and contact adapter give slightly different measurements
in the portable screen. The public recommendation is frozen before the
independent assessment. Load and return currents are diagnostic probes.
Sum their copper losses only for this comparison. The values are neither
total system loss nor measured converter efficiency. Drop is the maximum
within one driven net. A lower loss may still mean worse switch exposure,
return continuity, solder balance or coupling.

The 21 board and seed groups reuse human references. Within a group,
stock is the software seed and joint is the result of considering the
placement offer together with feasibility. Raw is an unaided placement
request before correction. A raw placement can fail. The same router
works on each pose. A joint start can equal a raw or stock start. The
first experiment tried one edit per parent, and public retained the
parent when the evidence was insufficient. The later two-trial check
names its provisional choice and at most one contrasting option.
An alternate indicates an observed trade, never general approval.

One row per method and input is retained. Paths are empty when the
layout is absent or failed checks. Rows with dc_complete=False are
excluded from electrical wins. Failure to resolve a contact is not an
open net. Inspect native warnings, rules, exclusions, package clearances,
component behavior, operating states and thermal limits before use.
No files in this archive are approved for production. Board source
licenses still apply. Models, schematics and the reviewer are separate.

The directory names are verified layout hashes. Machine-specific external
model and plotting paths are replaced for portability. portable-paths.json
maps affected file hashes. Use SHA256SUMS to check the resulting files.
"""

def insert(bundle,path,board):
    if sha(path)!=board:
        raise ValueError("unexpected native file")
    name="boards/"+board+"/board.kicad_pcb"
    bundle.add(name,path.read_bytes())
    for ext in (".kicad_pro",".kicad_dru"):
        side=path.with_suffix(ext)
        if side.exists():
            bundle.add("boards/"+board+"/board"+ext,side.read_bytes())
    return name


def panels(bundle,root,images):
    early,late=root/"panel",root/"supplement"
    a,b=comparison(early),comparison(late,first=early)
    if (read(early/"manifest.json")["comparison"]!=sha(root/"comparison.json")
            or read(late/"manifest.json")["contrast"]!=sha(root/"contrast.json")):
        raise ValueError("inconsistent panels")
    keys=set()
    for folder,group in ((early,a),(late,b)):
        for (case,label),rec in sorted(group.items()):
            if not re.fullmatch(r"[a-z0-9]+-[0-9]+-ordinary",case):
                raise ValueError("invalid key")
            keys.add(case)
            entry={k:v for k,v in rec.items() if not k.endswith(("_path","_board_sha256")) and k!="trial_id"}
            entry["verified_sha256"]=entry.pop("board_sha256")
            entry["path"]=""
            if rec["clean"]=="True":
                if rec["opens"]!="0" or rec["errors"]!="0" or rec["mechanical"]!="True":
                    raise ValueError("inconsistent eligibility")
                name=insert(bundle,folder/rec["path"],rec["board_sha256"])
                entry.update(path=name,portable_sha256=bundle.hashes[name])
            bundle.index.append(entry)
    for case in sorted(keys):
        for arm in ("stock","joint"):
            f=root/"posthoc"/case/arm
            old=read(f/"portfolio.json")
            decision=read(f/"decision.json")
            option=b[case,arm+"-chosen"]
            if not decision["recommended"] or decision["recommended"]!=option["trial"]:
                raise ValueError("inconsistent public choice")
            boards={}
            for k,p in old["boards"].items():
                stamp=decision["records"][k]["board_sha256"]
                name=insert(bundle,f/p,stamp)
                boards[k]="../../../"+name
                if k==option["trial"] and option["board_sha256"]!=stamp:
                    raise ValueError("different layout for public choice")
            out="cases/"+case.removesuffix("-ordinary")+"/"+arm+"/"
            bundle.add(out+"portfolio.json",encoded(dict(old,boards=boards)))
            bundle.add(out+"checks.json",encoded(old["checks"]))
            bundle.add(out+"loads.json",encoded(old["loads"]))
    for stem in ("up3","analog1","down1","buck5","usb1"):
        name=stem+"-choices.png"
        bundle.add("images/"+name,(images/name).read_bytes())
    return len(keys)


def export(root,images,out):
    tmp=out.with_suffix(".tmp")
    if out.exists() or tmp.exists():
        raise ValueError("provide a fresh destination")
    with ZipFile(tmp,"x") as z:
        b=Bundle(z)
        count=panels(b,root,images)
        b.finish(INTRO)
    with ZipFile(tmp) as z:
        if (z.testzip() or set(z.namelist())!=set(b.hashes) or
                any(sha256(z.read(k)).hexdigest()!=v for k,v in b.hashes.items())):
            raise ValueError("incomplete archive")
    tmp.replace(out)
    print(count,"starts",len(b.index),"layouts",len({r["path"] for r in b.index if r["path"]}),"files")
    print(Counter(r["status"] for r in b.index),len(b.substitutions),"portable substitutions")
    print(out.name,out.stat().st_size,sha(out))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("root","images","out"):
        p.add_argument(name,type=Path)
    export(**vars(p.parse_args()))
