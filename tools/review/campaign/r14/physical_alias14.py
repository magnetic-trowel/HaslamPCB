# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare actual placements and copper instead of trusting file equality.

Replays only post-gate. A canonical duplicate cannot add a new choice.
Identity includes poses and attached project and rules files. The mask
check is an independent, conservative exact comparison of the filled
polygons and via structure. Neither test establishes general equivalence.
"""
from argparse import ArgumentParser
from collections import Counter, defaultdict
import csv
from pathlib import Path
from itertools import combinations

from compare14 import PRIMARY,SEEDS,SMALL,LARGE
from edits14 import write,canonical
from options14 import bundle,stamp
from registered14 import submitted


def placement_default(placement):
    """The CAD writer can materialize an absent sheet placement rule.

    Only the disabled, empty default is equivalent. Keep all configured
    sources, unknown options and copper restrictions in the digest.
    """
    return (isinstance(placement,dict) and set(placement)=={"enabled","sheetname"}
            and placement["enabled"] is False and placement["sheetname"]=="")


def bare_fingerprint(snapshot,rules):
    """Use the same protected-geometry check with native empty defaults."""
    from copy import copy
    from dataclasses import replace
    from haslam.review.trade import preserved
    from haslam.review.summary import digest

    if snapshot.board.zones:
        raise ValueError("placement normalization requires zero copper zones")
    normalized=copy(snapshot)
    normalized.board=copy(snapshot.board)
    normalized.board.keepouts=[
        replace(x,placement=None) if not x.footprint and placement_default(x.placement) else x
        for x in snapshot.board.keepouts]
    poses=sorted((f.ref,f.x,f.y,f.rot,f.side) for f in snapshot.board.footprints)
    return digest([rules,poses,preserved(normalized,normalized.board.nets)])


def observe(board,source):
    import shapely as sh
    from haslam.review.dc import Snapshot
    from haslam.review.summary import digest
    b=Snapshot(board)
    if bundle(board)!=source or source[".kicad_pcb"]!=b.saved.board_sha256:
        raise ValueError("changed geometry in audit")
    pose={f.ref:(f.x,f.y,f.rot%360,f.side) for f in b.board.footprints}
    if len(pose)!=len(b.board.footprints):
        raise ValueError("ambiguous component identity")
    rules={k:v for k,v in source.items() if k!=".kicad_pcb"}
    vias=[]
    for v in b.board.vias:
        part=v.to_dict()
        part.pop("uuid",None)
        vias.append(digest(part))
    polygons=defaultdict(list)
    for layer,pieces in b._shapes.items():
        for n,geom,_ in pieces:
            polygons[layer,n].append(geom)
    areas=[(layer,net,sh.union_all(geo).normalize().wkb_hex)
           for (layer,net),geo in sorted(polygons.items())]
    current=canonical(board,{})
    if not b.board.zones and any(not x.footprint and placement_default(x.placement)
                                 for x in b.board.keepouts):
        current=bare_fingerprint(b,rules)
    if bundle(board)!=source:
        raise ValueError("changed geometry during audit")
    return pose,dict(pose=digest(pose),rules=digest(rules),
        canonical=current,copper_mask=digest([pose,rules,areas,sorted(vias)]),
        vias=len(b.board.vias),tracks=len(b.board.tracks),zones=len(b.board.zones))


def inputs(ledger,runs):
    expected={(b,str(s),a) for b in SMALL|LARGE for s in SEEDS
              for seq in PRIMARY.values() for a in seq}
    rows=[]
    for r in ledger:
        b,s,a=r["board"],r["seed"],r["arm"]
        key=b,s,a
        if r["group"]!="primary" or key not in expected:
            raise ValueError("unexpected trial")
        expected.remove(key)
        folder=runs/(b+"-"+s)/a
        p=folder/"board.kicad_pcb"
        saved=submitted(folder)
        if (saved!=(r["submission"]=="submitted") or saved and
                (stamp(p)!=r["sha256"] or r["strict"] not in ("True","False"))):
            raise ValueError("stale gate")
        if r["strict"]=="True" and not saved:
            raise ValueError("missing eligibility evidence")
        rows.append((r,p))
    if expected:
        raise ValueError("incomplete design schedule")
    return rows


def compare(poses,x,y):
    a,b=poses[x["pose"]],poses[y["pose"]]
    if set(a)!=set(b) or x["board"]!=y["board"] or x["rules"]!=y["rules"]:
        raise ValueError("different parts or rules")
    delta=[k for k in a if a[k]!=b[k]]
    return dict(board=x["board"],seed=x["seed"],arm=x["arm"],other_seed=y["seed"],
        other_arm=y["arm"],same_file=x["sha256"]==y["sha256"],moved=len(delta),
        translations=sum(a[k][:2]!=b[k][:2] for k in delta),
        rotations=sum(a[k][2]!=b[k][2] for k in delta),flips=sum(a[k][3]!=b[k][3] for k in delta),
        same_canonical=x["canonical"]==y["canonical"],same_mask=x["copper_mask"]==y["copper_mask"])


def run(ledger,runs,out):
    from haslam.review.summary import digest
    with ledger.open(newline="") as f:
        tests=inputs(csv.DictReader(f),runs)
    rows,cache,poses=[],{},{}
    for r,path in tests:
        receipt={k:r[k] for k in ["board","seed","arm","strict","submission","sha256"]}
        if r["strict"]=="True":
            data=bundle(path)
            h=digest(data)
            if h not in cache:
                shape,cache[h]=observe(path,data)
                poses[cache[h]["pose"]]=shape
            receipt.update(cache[h])
        rows.append(receipt)
    strict=[r for r in rows if r["strict"]=="True"]
    pairs=[compare(poses,a,b) for a,b in combinations(strict,2) if a["board"]==b["board"]]
    for k in ("sha256","pose","canonical","copper_mask"):
        print(k,len({(r["board"],r[k]) for r in strict}))
    for scope in ("within start","different starts"):
        own=[q for q in pairs if (q["seed"]==q["other_seed"])==(scope=="within start")]
        print(scope,len(own),dict(Counter("same" if q["same_file"] else
              "saves" if q["same_canonical"] else "mask" if q["same_mask"] else
              "route" if not q["moved"] else "moved" for q in own)))
    out.mkdir()
    write(out/"designs.csv",rows)
    write(out/"poses.csv",pairs)


if __name__=="__main__":
    p=ArgumentParser()
    for k in ("ledger","runs","out"):
        p.add_argument(k,type=Path)
    run(**vars(p.parse_args()))
