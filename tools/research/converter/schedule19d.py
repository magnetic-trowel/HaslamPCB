# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Schedule a single additional trial or retain the paid incumbent."""
import sys
from pathlib import Path
from report19d import read, Portfolio


def next_trial(root,host,method,budget):
    p=Portfolio(budget)
    for suffix in ('ordinary',method,method+'2',method+'3'):
        path=root/(host+'-'+suffix)
        if not (path/'score.json').exists():
            break
        action={'ordinary':'ordinary',method:'module',method+'3':'reserve',
                method+'2':'relocate' if 'module' in p.accepted else 'recover'}[suffix]
        r=read(path)
        if not p.admit(action,r,r['cost']['work']):
            return ''
    # Estimate from completed work on this host. A pass can overrun, but
    # its observations are never eligible for that budget's result.
    avg=p.used/max(1,len(p.events))
    costs={k:avg for k in ['ordinary','module','relocate','recover','reserve']}
    action=p.choose(costs)
    return {None:'','ordinary':'ordinary','module':method,'relocate':method+'2',
            'recover':method+'2','reserve':method+'3'}[action]


if __name__=='__main__':
    print(next_trial(Path(sys.argv[1]),sys.argv[2],sys.argv[3],float(sys.argv[4])))
