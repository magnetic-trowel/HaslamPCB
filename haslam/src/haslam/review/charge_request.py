# SPDX-License-Identifier: GPL-3.0-or-later
"""Validate probe roles for both offline receipts and numerical analysis."""
from sys import float_info


def validate(request):
    if (not isinstance(request,dict) or set(request)!={"sources"} or
            not isinstance(request["sources"],list) or not request["sources"]):
        raise ValueError("expected a nonempty sources list")
    seen=set()
    for v in request["sources"]:
        if (not isinstance(v,dict) or "net" not in v or
                set(v)-{"net","victims","reference","dv_dt_V_s"}):
            raise ValueError("expected net with optional victims, reference and dv_dt_V_s")
        victims,refs=v.get("victims",[]),v.get("reference",[])
        if not isinstance(victims,list) or not isinstance(refs,list):
            raise ValueError("victims and reference must be lists of nets")
        nets=[v["net"],*victims,*refs]
        if (not all(isinstance(n,str) and n.strip() for n in nets) or
                v["net"] in seen or len(set(nets))!=len(nets)):
            raise ValueError("use distinct named sources and disjoint probe roles within each test")
        seen.add(v["net"])
        if "dv_dt_V_s" in v:
            rate=v["dv_dt_V_s"]
            if type(rate) not in (int,float) or rate<=0 or not rate<=float_info.max:
                raise ValueError("supply a positive slew magnitude in V/s or omit dv_dt_V_s")
    return request["sources"]
