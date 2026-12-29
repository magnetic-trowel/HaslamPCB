# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""drawing_facts.py BOARD..: signal track, copper on the back, signal vias, vias in small pads, crystal nets, print clashes. Runs under KiCad's Python."""
import pcbnew,glob,re,math,sys,os
from collections import defaultdict
mm=pcbnew.ToMM
print(f"{'board':20}{'sigmm':>7}{'airmm':>7}{'ratio':>6}{'backmm':>7}{'maxB':>6}{'sigvia':>7}{'inpad':>6}{'xtal':>18}{'txtclash':>9}")
for p in sys.argv[1:]:
    run=os.path.basename(os.path.dirname(os.path.abspath(p)))
    b=pcbnew.LoadBoard(p); g=max(b.GetNetsByNetcode().values(),key=lambda n:sum(1 for q in b.GetPads() if q.GetNetCode()==n.GetNetCode() and n.GetNetCode())).GetNetCode()
    L=defaultdict(float);B=defaultdict(float);V=defaultdict(int); inpad=0
    smd=[q for q in b.GetPads() if q.GetAttribute()==pcbnew.PAD_ATTRIB_SMD]
    for t in b.GetTracks():
        n=t.GetNetCode()
        if t.GetClass()=='PCB_VIA':
            V[n]+= n!=g
            for q in smd:
                if q.HitTest(t.GetPosition()):
                    s=q.GetBoundingBox(); inpad+= min(mm(s.GetWidth()),mm(s.GetHeight()))<1.8 and len(list(q.GetParentFootprint().Pads()))<=3; break
        elif n!=g:
            L[n]+=mm(t.GetLength())
            if t.GetLayer()==pcbnew.B_Cu: B[n]+=mm(t.GetLength())
    air=0; X=set()
    P=defaultdict(list)
    for q in b.GetPads():
        if q.GetNetCode() and q.GetNetCode()!=g: P[q.GetNetCode()].append(q.GetPosition()); 
        if re.match(r'(Y|X)\d',q.GetParentFootprint().GetReference()) and q.GetNetCode()!=g: X.add(q.GetNetCode())
    for n,ps in P.items():
        ps=[(mm(q.x),mm(q.y)) for q in ps]; inn=[ps[0]]; out=ps[1:]
        while out:
            d,k=min((math.dist(a,c),j) for a in inn for j,c in enumerate(out)); air+=d; inn.append(out.pop(k))
    texts=[t for f in b.GetFootprints() for t in [f.Reference()] if t.IsVisible()]+[t for t in b.GetDrawings() if t.GetClass()=='PCB_TEXT']
    boxes=[(t.GetLayer(),t.GetBoundingBox()) for t in texts]; clash=0
    for i,(l,x) in enumerate(boxes):
        if l not in (pcbnew.F_SilkS,pcbnew.B_SilkS): continue
        cu=pcbnew.F_Cu if l==pcbnew.F_SilkS else pcbnew.B_Cu
        clash+= any(q.IsOnLayer(cu) and q.GetBoundingBox().Intersects(x) for q in b.GetPads()) or any(m==l and y.Intersects(x) for m,y in boxes[:i])
    x=' '.join(f"{L[n]:.0f}/{B[n]:.0f}/{V[n]}" for n in X if n)
    print(f"{run:20}{sum(L.values()):7.0f}{air:7.0f}{sum(L.values())/air:6.2f}{sum(B.values()):7.0f}{max(B.values(),default=0):6.0f}{sum(V.values()):7d}{inpad:6d}{x:>18}{clash:9d}")
