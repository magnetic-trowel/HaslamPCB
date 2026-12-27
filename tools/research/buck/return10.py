# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Geometry-only return requirements in board millimetres, independent of circuit type."""
from dataclasses import dataclass
import json
from math import isfinite
from shapely import union_all
from shapely.geometry import Polygon,Point


@dataclass(frozen=True)
class Return:
    net: str
    layer: str
    outline: tuple
    sites: dict
    anchor: str

    def __post_init__(self):
        face = Polygon(self.outline)
        if (not self.net or not self.layer or not face.is_valid or not face.area or
                self.anchor not in self.sites or face.buffer(-.1).is_empty):
            raise ValueError('invalid return corridor')
        for ref,xy in self.sites.items():
            if not all(map(isfinite,xy)) or not face.covers(Point(xy)):
                raise ValueError('stitch outside return '+ref)

    def zone(self,code,clearance,minimum):
        if clearance<=0 or minimum<=0 or code<=0:
            raise ValueError('invalid pour rules')
        pts = ' '.join(f'(xy {x} {y})' for x,y in self.outline)
        return f"""  (zone (net {code}) (net_name {json.dumps(self.net,ensure_ascii=False)}) (layer {json.dumps(self.layer)}) (hatch edge 0.5)
    (connect_pads yes (clearance {clearance})) (min_thickness {minimum})
    (fill yes (thermal_gap 0.3) (thermal_bridge_width 0.3))
    (polygon (pts {pts})))"""

    def verify(self,fills,vias):
        """A single connected fill must cover the corridor and all stitch annuli."""
        copper = union_all([g for net,layer,g in fills if (net,layer)==(self.net,self.layer)])
        core = Polygon(self.outline).buffer(-.1)  # allow KiCad's rounded zone corners
        pieces = [copper] if copper.geom_type=='Polygon' else copper.geoms
        plane = next((g for g in pieces if g.covers(core)),None)
        if plane is None:
            raise ValueError('broken return')
        holes = {(round(v.x,5),round(v.y,5)):v for v in vias
                 if v.net==self.net and self.layer in v.layers}
        for ref,xy in self.sites.items():
            via = holes.get(tuple(round(x,5) for x in xy))
            if via is None or not plane.covers(Point(xy).buffer(via.size/2)):
                raise ValueError('missing return stitch '+ref)
        return plane.area
