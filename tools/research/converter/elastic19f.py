# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Incremental KiCad v10 track and region editing for the rectangular host trials."""
from haslam.stage.additive import BLOCK, XY, UID, pt, pts, apply, filled, strip_blocks, uuid5, NAMESPACE_OID
from haslam.stage.corridors import route


def update(text,c):
    def mapxy(m):
        p=list(map(float,m.groups()[1:]))
        if p[c.axis]>c.at:
            p[c.axis]+=c.width
        return '('+m[1]+' '+pt(p)
    def block(match):
        kind=match[1]
        item=match[0]
        if kind=='zone':
            # Collinear extension of rectangular pours, diagonal boundaries
            # follow the interpolation between their displaced vertices.
            return XY.sub(mapxy,item)
        if kind=='segment':
            a,b=[tuple(map(float,p[1:])) for p in XY.findall(item)]
            points=route(a,b,c)
            if len(points)==2:
                return XY.sub(mapxy,item)
            parts=[]
            for i,(u,v) in enumerate(zip(points,points[1:])):
                if pt(u)==pt(v):
                    continue
                chunk=XY.sub(lambda m:'('+m[1]+' '+pt(u if m[1]=='start' else v),item)
                if i:
                    chunk=UID.sub(lambda m:'(uuid "'+str(uuid5(NAMESPACE_OID,m[1]+str(i)))+'")',chunk)
                parts.append(chunk)
            return '\n'.join(parts)
        return XY.sub(mapxy,item,count=2 if kind=='gr_line' else 1)
    return BLOCK.sub(block,text)
