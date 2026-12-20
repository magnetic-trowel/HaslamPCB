# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Schedule regeneration against measured gaps in interface coverage."""
from collections import Counter
from module16q import Modules
from joint16 import require


class Regrow(Modules):
    def __init__(self,sites,*args):
        super().__init__(sites,*args)
        require(all(s.get('cases') for s in sites),'every site needs host cases')

    def select(self,records,layouts,bank,completed,active,attempted,warm,full,reserve):
        cross,info = super().select(records,layouts,bank,completed,active,attempted,warm,full,reserve)
        if reserve or full:
            return cross,info
        i = info['site']
        site = self.sites[i]
        served = Counter()
        for r in records.values():
            layout = layouts[r['layout']]
            if layout['site_id']==i and r['status']=='verified':
                served.update(layout['served'])
        jobs = [x['decision'] for x in completed+active if x['decision']['site']==i]
        attempts = Counter(j['target'] for j in jobs if 'target' in j)
        pending = {x['decision'].get('target') for x in active if x['decision']['site']==i}
        missing = [k for k in range(len(site['cases'])) if not served[k] and k not in pending]
        modern = site.get('revision',2)>=2
        if modern and missing:
            # Prefer sites whose pin tolerance leaves room for a rigid rescue.
            # Spread the early trials across opposing blockage patterns.
            def priority(k):
                h = site['cases'][k]
                y = site['anchors']['J1'][1]
                span = abs(y-h['sensitive_mm'][0][1]) if h['sensitive_mm'] else float('inf')
                depth = max(b for a,b in h['free_mm'])-y
                return attempts[k],-min(span,depth),h['tolerance_mm'],k
            missing.sort(key=priority)
        if missing and (jobs or modern) and (info['action']=='start' or len(jobs)%2==1):
            info.update(action='start',target=missing[0] if modern else min(missing,key=lambda k:(attempts[k],k)),
                        cell=self.next_cell,reason='regenerate')
            info.pop('parent_key',None)
            self.last_start = len(completed)+len(active)
            return None,info
        return cross,info
