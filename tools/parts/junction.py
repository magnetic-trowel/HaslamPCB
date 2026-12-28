# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""tj_max_C is an operating limit, tj_abs_max_C an absolute maximum. The generators of transistors, diodes and Zener diodes write tj_max_C for both;
`absolute` moves it for the parts named here, whose sheets print the junction temperature among the maximum ratings without the word operating."""
import re

ABSOLUTE = re.compile(r'''DTC014T\w+|DTC143ZUA|PMBT2907A|LMUN2211LT1G|1PS76SB10,115|PMEG(2010AET|3010CE[HJ]|3020E[HJP]|4010EJ),\d+|CDBU0520-HF|MMDL914T1G|NSR20F[34]0NXT5G
    |2N7002PW,115|BSS138PW,115|BSH205G2R|PMV20ENR|PMV50EPEAR|IRF7404TRPBF|BZX585-[BC]\w+|MM1W\w+|ZMM\w+''',re.X)

def absolute(rec):
    """The record, its junction limit under tj_abs_max_C if its sheet gives no operating one."""
    P = rec['params']
    if ABSOLUTE.fullmatch(rec['mpn']) and 'tj_max_C' in P:
        rec['params'] = {'tj_abs_max_C' if k=='tj_max_C' else k:v for k,v in P.items()}
        rec['gaps'].append(dict(key='tj_max_C',reason='The sheet gives only the absolute maximum, tj_abs_max_C.'))
    return rec
