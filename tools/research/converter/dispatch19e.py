# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Decide whether to purchase a second evaluation from the remaining budget."""
import sys
from pathlib import Path
from report19d import cost
from haslam.stage.portfolio import Portfolio
import json


def action(folder,cap):
    report=json.loads((folder/'score.json').read_text())
    p=Portfolio(cap)
    work=cost(folder)['work']
    p.admit('joint',report,work)
    # Estimate a refill plus a second solve from the measured field cost.
    # Final eligibility always uses actual charges.
    return p.hybrid_action(dict(spread=2*cost(folder)['stages']['fields']['cpu_s'],rigid=work))


if __name__=='__main__':
    print(action(Path(sys.argv[1]),float(sys.argv[2])) or 'stop')
