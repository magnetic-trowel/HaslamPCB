# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The criteria behind the current ratings of an inductor record.

Makers rate at 20, 30 or 50 % inductance drop and at 20, 30 or 40 K rise. `define(params, drop, rise)` writes
isat_drop_pct for isat_A and irms_rise_K for irms_A; when the record holds isat_rated_A or irms_rated_A it also writes
isat_rated_drop_pct and irms_rated_rise_K (the same criterion unless given). The checker demands them.
"""


def define(params,drop=None,rise=None,rated_drop=None,rated_rise=None,of='zero-current'):
    """of: 'zero-current' or 'nominal', the inductance that `drop` counts from."""
    for key,name,value,what in (('isat_A','isat_drop_pct',drop,f'inductance drop that defines isat_A, from the {of} value'),
                                ('isat_rated_A','isat_rated_drop_pct',rated_drop or drop,f'inductance drop that defines isat_rated_A, from the {of} value'),
                                ('irms_A','irms_rise_K',rise,'temperature rise that defines irms_A'),
                                ('irms_rated_A','irms_rated_rise_K',rated_rise or rise,'temperature rise that defines irms_rated_A')):
        if key in params:
            if not value:
                raise ValueError(f'{key} needs its criterion')
            params[name] = dict(typ=value,cond=what,src=params[key]['src'],loc=params[key]['loc'])
