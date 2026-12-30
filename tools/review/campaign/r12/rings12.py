# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare per-pad copper layers using separate native and offline readers."""
from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path


def native(path):
    import pcbnew
    board=pcbnew.LoadBoard(str(path))
    layers=list(board.GetEnabledLayers().CuStack())
    pads=[]
    for part in board.GetFootprints():
        for pad in part.Pads():
            if pad.GetAttribute()==pcbnew.PAD_ATTRIB_NPTH or not any(pad.IsOnLayer(k) for k in layers):
                continue
            key=pad.m_Uuid.AsString()
            pads.append([key,sorted(board.GetLayerName(k) for k in layers if pad.FlashLayer(k))])
    return dict(pads=sorted(pads))


def local(path):
    from haslam_review.review.dc import Snapshot
    s=Snapshot(path)
    flags=s.connectivity
    shorts=flags["possible_shorts"]
    located={k:iter(v) for k,v in s.pads.items()}
    pads=[]
    for part in s.board.footprints:
        for pad in part.pads:
            if pad.kind=="np_thru_hole" or not set(pad.layers).intersection(s.z):
                continue
            key,_,layers=next(located[pad.net])
            if key!=part.ref+"."+pad.number or not pad.uuid:
                raise ValueError("could not bind terminal")
            pads.append([pad.uuid,sorted(layers)])
    if any(list(rest) for rest in located.values()):
        raise ValueError("unbound terminal")
    return dict(pads=sorted(pads),
                omitted=len(flags.get("omitted_pad_rings",[])),
                other_contacts=sum(not q.get("tie_ref") for q in shorts),
                tie_contacts=sum(bool(q.get("tie_ref")) for q in shorts),
                split=len(flags["split_nets"]))


def capture(run,entries):
    out={}
    for rec in entries:
        path=Path(rec["file"])
        raw=path.read_bytes()
        h=sha256(raw).hexdigest()
        if rec["pcb_sha256"]!=h:
            raise ValueError("different saved copper")
        if h in out or b"remove_unused_layers" not in raw:
            continue
        result=run(path)
        if raw!=path.read_bytes():
            raise ValueError("board changed during measurement")
        out[h]=result
    return out


def compare(ref,*panels):
    if not ref or any(p.keys()!=ref.keys() for p in panels):
        raise ValueError("unmatched panels")
    stats=[]
    for p in panels:
        sums=Counter()
        for tag in sorted(ref):
            seen=p[tag]
            pads={name:layers for name,layers in seen["pads"]}
            gold={name:layers for name,layers in ref[tag]["pads"]}
            if (set(pads)!=set(gold) or len(pads)!=len(seen["pads"])
                    or len(gold)!=len(ref[tag]["pads"])):
                raise ValueError("ambiguous pin identity")
            sums.update({k:v for k,v in seen.items() if k!="pads"})
            sums["boards"]+=1
            sums["pads"]+=len(pads)
            for name,layers in gold.items():
                sums["different_pads"]+=sorted(layers)!=sorted(pads[name])
                sums["extra_layers"]+=len(set(pads[name])-set(layers))
                sums["missing_layers"]+=len(set(layers)-set(pads[name]))
        stats.append(sums)
    return stats


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("step",choices=["local","native","compare"])
    p.add_argument("out",type=Path)
    p.add_argument("inputs",type=Path,nargs="+")
    a=p.parse_args()
    data=[json.loads(f.read_text(encoding="utf8")) for f in a.inputs]
    report=compare(*data) if a.step=="compare" else capture(
        native if a.step=="native" else local,[r for block in data for r in block])
    with a.out.open("x",encoding="utf8") as f:
        json.dump(report,f,sort_keys=True,indent=1)
        f.write("\n")
