# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Finite scenario screening for any circuit. All axes use physical units."""
import math
from pareto10 import prune


def select(values,objectives,*,minimum=None,maximum=None,failures=None):
    """Keep incomplete evidence distinct from known violations and dominated points."""
    low,high = minimum or {},maximum or {}
    if not objectives or set(objectives.values())-{'min','max'}:
        raise ValueError('explicit min/max objectives required')
    if any(not math.isfinite(x) for bounds in (low,high) for x in bounds.values()):
        raise ValueError('nonfinite limit')
    if any(low[k]>high[k] for k in low.keys() & high.keys()):
        raise ValueError('inconsistent limits')
    required = set(objectives)|set(low)|set(high)
    vectors,status = {},{}
    for key,row in values.items():
        missing = sorted(k for k in required if row.get(k) is None)
        if any(not math.isfinite(row[k]) for k in required.difference(missing)):
            raise ValueError('nonfinite evidence')
        reasons = list((failures or {}).get(key,()))
        for sign,bounds,label in ((1,low,'minimum'),(-1,high,'maximum')):
            reasons.extend(label+' '+k for k,v in bounds.items()
                           if k not in missing and sign*(row[k]-v)<0)
        status[key] = dict(missing=missing,violations=reasons)
        if not missing and not reasons:
            vectors[key] = [row[k] if sense=='min' else -row[k] for k,sense in objectives.items()]
    return dict(front=sorted(prune(vectors)),vectors=vectors,status=status)
