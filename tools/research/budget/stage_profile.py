# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Per-run stage profile of budget-alloc experiments: one row per run with board size, stage seconds, budgets, stop
reasons, and outcome. Usage: stages.py OUT.json EXP..."""
import csv, gzip, json, os, re, sys
B = os.path.expanduser('~/haslam-baselines/boards'); X = os.path.expanduser('~/haslam-baselines/experiments')
out = []
for e in sys.argv[2:]:
    arms = json.load(open(f'{X}/{e}/arms.json')); inv = {v: k for k, v in arms.items()}
    for r in csv.DictReader(open(f'{X}/{e}/results.csv')):
        m = r['method_id'][:12]
        if m not in inv or r['status'] != 'ok' or not r['run']: continue
        p = f"{B}/{r['board']}/runs/{r['run']}/adapter.log.gz"
        if not os.path.exists(p): continue
        rep, prob = None, None
        for line in gzip.open(p, 'rt', errors='replace'):
            if line.startswith('{"seed"'):
                try: rep = json.loads(line)
                except ValueError: pass
            mm = re.search(r'place: problem: (\d+) movable, (\d+) fixed, (\d+) nets', line)
            if mm and prob is None: prob = tuple(map(int, mm.groups()))
        if not rep or not rep.get('iterations'): continue
        it = rep['iterations'][0]; s = it.get('stages') or {}; pl = s.get('place') or {}; ro = s.get('route') or {}
        st = ro.get('stops') or {}
        fin = [x for x in rep['iterations'][1:] if x.get('finish')]
        f = lambda k: float(r[k]) if r.get(k) not in (None, '') else None
        out.append(dict(exp=e, arm=inv[m], board=r['board'], att=r['attempt'], T=rep.get('time_s'),
            pads=f('pads'), fps=f('footprints'), layers=f('layers'), movable=prob and prob[0], nets=prob and prob[2],
            place_s=pl.get('seconds'), place_b=pl.get('budget_s'), anneal=(pl.get('stops') or {}).get('anneal'),
            route_s=ro.get('seconds'), router_s=ro.get('router_s'), ar=(st.get('autorouter') or '').upper(),
            repair=st.get('repair'), rounds=st.get('repair_rounds'), it0_unc=it.get('unconnected'), it0_err=it.get('errors'),
            fin_s=sum(x.get('seconds') or 0 for x in fin), fin_n=len(fin), fin_kept=sum(1 for x in fin if x.get('accepted')),
            fin_stops=[(x.get('route') or {}).get('stops') if isinstance(x.get('route'), dict) else None for x in fin],
            unc=f('unconnected'), err=f('errors'), clean=r['clean'] == 'True', cpu=f('cpu_s'),
            phys=f('physics_total')))
json.dump(out, open(sys.argv[1], 'w'))
print(len(out))
