# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Independent fresh flyback briefs, geometry seeds, and circuit comparisons."""
from pathlib import Path
import sys
from provider18 import create,inspect,read,save,require,search,response
from study16d import timed

CASES = [('logic',18,30,5,5,1803109),('stepup',9,15,12,4.2,1803311),
         ('low',15,24,3.3,4.95,1803521)]


def run(root,count):
    for name,lo,hi,vo,p,seed in CASES:
        folder = root/name
        out = folder/'out'
        if (out/'clock.json').exists():
            continue
        text = (f'Isolated flyback, {lo} to {hi} V DC input, {vo} V output at {p} W. '
                '95% at 0.1 W and 5% rated. Research only, 4 mm planar gap, 25 C ambient.')
        if not folder.exists():
            create(text,folder,demo=True)
            j = read(folder/'flyback.json')
            j['request'].update(vin_V=[lo,hi],vout_V=vo,rated_W=p)
            j['request']['profile'][1]['power_W'] = p
            save(folder/'flyback.json',j)
        report,job,candidates = inspect(folder)
        require(report['status']=='research_ready',str(report))
        save(folder/'report.json',report)
        j,clock = timed(lambda:search(out,job,candidates,budget=count,workers=3,seed=seed))
        save(out/'winner.json',response(out,j))
        save(out/'clock.json',clock)
        print(name,report['eligible'],len(j['ranked']),len(j['front']),clock,flush=True)


if __name__=='__main__':
    run(Path(sys.argv[1]),int(sys.argv[2]))
