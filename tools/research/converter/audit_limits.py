# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Apply explicit numerical acceptance budgets to saved, unrounded audit outputs."""
from math import isfinite
from pathlib import Path
import sys
from kit13 import read


def check(report,budgets):
    """Budget paths are JSON object keys separated by dots, using reported units."""
    if not isinstance(budgets,dict) or not budgets:
        raise ValueError('explicit error budgets required')
    failures = {}
    for path,limit in budgets.items():
        node = report
        for key in path.split('.'):
            if not isinstance(node,dict) or key not in node:
                raise ValueError('missing audit field '+path)
            node = node[key]
        if not all(type(x) in (float,int) and isfinite(x) and x>=0 for x in (limit,node)):
            raise ValueError('missing or invalid comparison '+path)
        if node>limit:
            failures[path] = (node,limit)
    if failures:
        raise ValueError(f'audit budget exceeded {failures}')


if __name__=='__main__':
    check(read(Path(sys.argv[1])),read(Path(sys.argv[2])))
