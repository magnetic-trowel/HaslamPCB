# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Profile matched assignments without changing the timed study."""
import cProfile
import pstats
import shutil
from pathlib import Path
import sys
from joint16 import read,save,solve
from noise16i import AXES


def profile(root,arm):
    output = {}
    out = root/('profile-'+arm)
    out.mkdir(exist_ok=True)
    for rail in ['boost','crossing']:
        d = root.parent/'.m16j'/('j-'+rail)
        campaign = read(d/'joint.json')
        a = campaign['records'][campaign['front'][0]]
        r = read(d/(a['layout']+'.route'))
        r['relax'] = dict(j=6,k=7)[arm]
        shutil.copyfile(d/(r['name']+'.kicad_pcb'),out/(r['name']+'.kicad_pcb'))
        p = cProfile.Profile()
        result = p.runcall(solve,(out,r,[a['model']],AXES,{},{},set()))
        print(arm,rail,result['status'],result.get('seconds'),flush=True)
        stats = pstats.Stats(p)
        report = [(Path(file).name,name,round(time,4),round(total,4))
                  for (file,line,name),(_,_,time,total,_) in stats.stats.items()
                  if name in ('simulate','score','checked','pickup','maxwell','field','solve','diagnostics',
                              'estimate','surface','network_pair','joule','evaluate','operating','expm')]
        output[rail] = dict(assignment=campaign['front'][0],trace=sorted(report,key=lambda x:-x[-1]),
                            seconds=result['seconds'],field_s=result['field_s'])
        print(output[rail]['trace'][:15],flush=True)
    save(root/('profile-'+arm+'.json'),output)


if __name__=='__main__':
    profile(Path(sys.argv[1]),sys.argv[2])
