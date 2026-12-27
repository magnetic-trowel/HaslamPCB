# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Anytime host portfolio. Keep paid-for verified designs through failed revisions."""
from dataclasses import dataclass, field
import math
from .negotiate import frontier, compromise

AXES = ('total_W','peak_C','ground_V','flyback_W')


def valid(row):
    return bool(row.get('solves') and not row['errors'] and not row['open'] and
                not row['parity'] and not row.get('rejected'))


def point(name,row):
    values = [row['solves'][-1][k] for k in AXES]
    if not all(map(math.isfinite,values)) or min(values[0],*values[2:])<0:
        raise ValueError('invalid measurement')
    return dict(name=name,vector=values)


@dataclass
class Portfolio:
    budget: float
    used: float=0.
    events: list=field(default_factory=list)
    accepted: dict=field(default_factory=dict)

    def admit(self,name,report,work):
        if not math.isfinite(work) or work<=0:
            raise ValueError('missing work accounting')
        self.used+=work
        paid=self.used<=self.budget
        self.events.append(dict(name=name,work=work,end=self.used,eligible=paid,passed=valid(report)))
        if paid and valid(report):
            self.accepted[name]=point(name,report)
        return paid

    def choose(self,estimates):
        """Prioritize a verified ordinary reference, module, then feedback.
        Spend remaining work on exploration when the module was displaced.
        """
        done={e['name'] for e in self.events}
        if not done:
            order=['ordinary']
        elif 'module' not in done:
            order=['module']
        elif 'module' not in self.accepted:
            order=['recover','reserve']
        else:
            order=['relocate','reserve']
        for k in order:
            if k not in done and k in estimates and estimates[k]<=self.budget-self.used:
                return k
        return None

    def hybrid_action(self, estimates):
        """Reserve a rigid restart after a rejected joint assignment.
        Copper changes are separate offers, never replacements in place.
        """
        seen={e['name'] for e in self.events}
        if not seen:
            order=('joint','rigid')
        elif self.accepted:
            order=('spread',)
        else:
            order=('rigid',)
        return next((k for k in order if k not in seen and k in estimates and
                     0 < estimates[k] <= self.budget-self.used),None)

    def summary(self):
        rows=frontier(list(self.accepted.values()))
        return dict(budget=self.budget,events=self.events,axes=AXES,front=rows,
                    recommendation=compromise(rows)['name'] if rows else None,
                    lowest_loss=min(rows,key=lambda r:r['vector'][0])['name'] if rows else None)
