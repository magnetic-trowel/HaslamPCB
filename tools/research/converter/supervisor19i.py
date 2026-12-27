# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Simulation contract for ESP32 supervision. Not embedded firmware."""
from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True)
class Pack:
    disconnect_v:float
    reconnect_v:float
    charge_limit_a:float
    capacity_ah:float=10.
    target_v:float=14.2

    def __post_init__(self):
        if not (0<self.disconnect_v<self.reconnect_v<self.target_v<=14.2 and
                0<self.charge_limit_a<=4.76 and 0<self.capacity_ah<float('inf')):
            raise ValueError('requires pack limits within charger envelope')


@dataclass(frozen=True)
class Telemetry:
    pv_v:float
    available_a:float
    battery_v:float
    battery_a:float  # signed average over dt, INA228 across pack branch
    temperature_c:float
    load_a:float
    healthy:bool  # BMS, TS, watchdog, readback and current data valid


@dataclass(frozen=True)
class Control:
    stored_ah:float
    load:bool=False
    enable:bool=False
    mppt:bool=False
    limit_a:float=0.


def tick(pack,last,sample,dt):
    """Request native MPPT and CC/CV. Fail closed on bad or missing evidence.
    Pack thresholds come from a qualified profile, never a layout objective.
    """
    s=sample
    if not 0<=last.stored_ah<=pack.capacity_ah or not 0<dt<float('inf'):
        raise ValueError('invalid state or interval')
    if not s.healthy or not all(map(isfinite,vars(s).values())):
        return Control(last.stored_ah)
    ah=min(pack.capacity_ah,max(0,last.stored_ah+s.battery_a*dt/3600))
    if not 0<s.battery_v<=pack.target_v:
        return Control(ah)
    load=0<=s.load_a<=5 and (s.battery_v>pack.disconnect_v if last.load else s.battery_v>=pack.reconnect_v)
    charge=(0<=s.temperature_c<=50 and 13<=s.pv_v<=23 and 0<s.available_a<=3 and
            s.battery_a<=pack.charge_limit_a)
    return Control(ah,load,charge,charge,pack.charge_limit_a if charge else 0.)
