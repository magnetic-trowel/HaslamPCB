# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Export immutable M12 research inputs. No manufacturer approvals inferred."""
from dataclasses import asdict
from pathlib import Path
import sys
from kit13 import save,ROOT,digest

sys.path.insert(0,str(ROOT.parent/'buck'))
from fresh12 import scenarios,synthesize,build,records
from catalog9b import STACKS
from design12 import DOMAIN
from run12 import version


def export():
    from mount5 import PCB
    library = dict(kicad_header=PCB.read_text().split('  (net 0')[0],domain=DOMAIN,model_revision=version(),line_V=[11,13,15],
                   stackups=STACKS,fixtures={},components={},builds=[],
                   scope='M14 steady CCM research only. Staging lands, unselected support parts, '
                         'proxy switching and thermal models, no hardware or release qualification.')
    for process,cards in scenarios():
        library['builds'].append(dict(process=asdict(process),
                                      cases=[dict(kind=type(c).__name__,parameters=asdict(c)) for c in cards]))
    for stage in ('integrated','discrete'):
        d = synthesize(stage,5)
        parts = build(d)
        u = parts['U1']
        sources = records(parts)['sources']
        for ref,p in parts.items():
            if p['mpn']:
                library['components'][p['mpn']] = dict(package=p['package'],lands_mm=p['lands'],
                    functions=p.get('functions'),source=sources[p['mpn']],status='research fixture')
        fixture = dict(choice=asdict(d),parts=parts,stack='thin',seed=1124500 if d.integrated else 124500,
                       width_mm=.75 if d.integrated else 1.,half_mm=None if d.integrated else 3.6)
        library['fixtures'][stage] = dict(inputs=fixture,controller=u['mpn'],sha256=digest(fixture))
    return library


if __name__=='__main__':
    save(ROOT/'library13.json',export())
