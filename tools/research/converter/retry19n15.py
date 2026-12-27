# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Separate single-offer follow-up on the display boost, excluded from matched results."""
from compare19n6 import *
import shutil,time
from haslam.stage import population as pop
from verify19n5 import inspect_geometry
prev,d,out=map(Path,sys.argv[1:])
d.mkdir(exist_ok=True)
r=json.load(open(prev/'generation/member.json'))
parent=json.load(open(prev/r['parent']/'fitness.json'))
for name in ('in.kicad_pcb','plane.kicad_pcb','dispatch.json'):shutil.copyfile(prev/name,d/name)
shutil.copytree(prev/r['parent'],d/r['parent'],dirs_exist_ok=True)
menu=json.load(open(d/'dispatch.json'))
staging=d/'reserve'
staging.mkdir(exist_ok=True)
offers=pop.continuity(d,parent,staging)
menu['offers']=str(staging)
for cell in menu['cells']:
 cell['offers']=[offers[cell['cell']]] if cell['cell'] in offers else []
for k,v in offers.items():
 print('retained offer',k,v)
start=time.monotonic()
pop.route(d,'local',plane=parent['plane'],seed=1733,seconds=90,menu_report=menu,repair_iters=1)
r=pop.evaluate_member(d,'local')
print(time.monotonic()-start,r.get('opens'),r.get('errors'),r.get('retained'),r.get('axes'),flush=True)
if r.get('axes') and r.get('retained') and not r.get('errors') and not r.get('opens'):
 for f in (d/'local/offers').glob('*.module.json'):print(inspect_geometry(json.load(open(f)),d/'local/out.kicad_pcb'))
 out.mkdir(exist_ok=True)
 shutil.copyfile(d/'local/out.kicad_pcb',out/'new-boost5-1733.kicad_pcb')
 pop.save(out/'new-boost5-1733.json',dict(seed=1733,retry=True))
