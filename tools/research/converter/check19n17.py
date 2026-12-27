# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Check physical retention and export search results with independent measurements."""
from pathlib import Path
import sys,time,json
from check19n16 import check,load,save


def retained(cold,hot,nets):
    def items(board):
        tracks={(t.net,t.layer,tuple(t.start),tuple(t.end),t.width,tuple(t.mid) if t.mid else None) for t in board.tracks if t.net in nets}
        vias={(v.net,v.x,v.y,v.drill,v.size,tuple(v.layers)) for v in board.vias if v.net in nets}
        return tracks|vias
    a,b=items(cold),items(hot)
    return dict(proposed=len(a),exact=len(a&b),complete=sorted({x[0] for x in a}-{x[0] for x in a-b}))


def scan(base,out,board,arm="m17"):
    if arm not in ("m17","m18","m19"):
        raise ValueError("invalid arm")
    for path in sorted(base.glob(arm+"-"+board+"-*/slots.json")):
        root=path.parent
        for slot in json.loads(path.read_text()):
            d=root/slot["tag"]
            target=out/(root.name+"-"+d.name+".check.json")
            if target.exists():
                continue
            row=check(root,d,out)
            record=json.loads((d/"member.json").read_text())
            warm=record.get("neighborhood")
            if warm and warm.get("nets") and (d/"out.kicad_pcb").exists():
                row["neighborhood"]=retained(load(d/"warm.kicad_pcb"),load(d/"out.kicad_pcb"),set(warm["nets"]))
            print(target.name,row["eligible"],row.get("neighborhood"),flush=True)
            save(target,row)


if __name__=="__main__":
    base,out=map(Path,sys.argv[1:3])
    board=sys.argv[3]
    arm="m19" if "--m19" in sys.argv else "m18" if "--m18" in sys.argv else "m17"
    start=time.monotonic()
    while True:
        scan(base,out,board,arm)
        if "--watch" not in sys.argv or len(list(out.glob(arm+"-"+board+"-*.check.json")))>=4:
            break
        if time.monotonic()-start>3600:
            raise TimeoutError(board)
        time.sleep(5)
