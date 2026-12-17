# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Nominal M7 switching and thermal axes for the routing study."""
from time import perf_counter
from coupon6 import Fixture,NAMES,CONTACTS,terminals
from geometry7 import POP,PORTS
from prism import extrude
from joint_heat5 import board_model
from thermal46 import prism_sources
from diffusion import cycle_field


class RoutingFixture(Fixture):
    """Use the assembled nine-port mesh directly, including its host and fill."""

    def __init__(self,path,mesh,fine,pitch):
        self.assembly = extrude(mesh,PORTS,1,band=400e6,grant=9<<30,assembly=True)
        self.thermal,self.transfer = board_model(path,self.assembly,
                {k:CONTACTS.get(k,35.) for k in NAMES},pitch=pitch,h=40.)
        self.base = (prism_sources(self.assembly,6) if fine else
                     prism_sources(self.assembly,3,solver=cycle_field))
        self.history,self.previous = {},None
        self.names,self.provider = NAMES,terminals(POP)


def simulate(path,mesh,fine=False,*,full=False,pitch=None):
    t = perf_counter()
    job = RoutingFixture(path,mesh,fine,pitch or (.2 if fine else .25))
    point = job.point(13.,'screen',step=.1 if fine else .2,reuse=False)
    if full:
        point = job.point(13.,'full',initial=point['state'],step=.05,reuse=False)
    return dict(values=[point['onboard_W'],point['metrics'][4],
                        max(point['board_max_C'],*point['temperature_C'].values())],
                seconds=perf_counter()-t,residual=point['residual_K'],duty=point['duty'],
                balance=point['balance_W'],thermal=point['thermal_W'],modes=point['modes'])
