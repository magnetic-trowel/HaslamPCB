# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

from pathlib import Path
import sys,shutil,json,subprocess,time
from haslam.stage import dispatch
from haslam.route import drc
from verify19n5 import inspect_geometry
from compare19n6 import geometry,load
prev,work,out=map(Path,sys.argv[1:4])
arm=sys.argv[4]
for seed in (1733,1879):
 for n in ('buck5','buck6','boost5'):
  d=work/f'{arm}-{n}-{seed}'
  d.mkdir(exist_ok=True)
  if (out/(d.name+'.json')).exists():continue
  p=prev/n
  gen=p/'generation'
  row=json.load(open(gen/'member.json'))
  src=p/('plane.kicad_pcb' if row['plane'] else 'in.kicad_pcb')
  menu=d/'offers';menu.mkdir(exist_ok=True)
  for folder in ['offers','alternates']:
   for f in (gen/folder).glob('*.module.json'):shutil.copy2(f,menu/f.name)
  if arm=='new':
   from haslam.stage.population import continuity
   parent=json.load(open(p/row["parent"]/"fitness.json"))
   print(n,continuity(p,parent,menu),flush=True)
  dst=d/'out.kicad_pcb'
  start=time.monotonic()
  with (d/'log').open('w') as f:
   rc=subprocess.run([sys.executable,'-m','haslam.joint.cli','run',str(src),str(dst),'--seed',str(seed),'--time','90','--max-iters','0','--no-modules','--report',str(d/'report.json'),'--set','stages.stage_modules='+str(menu),*(['--set','stages.stage_pick_axes=W,displaced'] if arm=='new' else [])],stdout=f,stderr=subprocess.STDOUT).returncode
  score=dict(board=n,seed=seed,arm=arm,wall=time.monotonic()-start,exit=rc,retained=False,eligible=False)
  if dst.exists():
   srcb=load(src)
   check=drc.run(str(dst),str(d/'check.json'),cache=False)
   score.update(errors=sum(x["severity"]=="error" for x in check["violations"]),opens=len(check["unconnected_items"]),mechanical=geometry(srcb,load(dst),{f.ref for f in srcb.footprints if f.pads and f.locked})['feasible_2d'])
   for m in sorted(menu.glob('*.module.json')):
    try:w=inspect_geometry(json.load(open(m)),dst)
    except (ValueError,KeyError,AssertionError,RuntimeError):continue
    score.update(retained=True,offer=m.name,witness=w)
    break
   score['eligible']=bool(score['retained'] and score['mechanical'] and not score['opens'] and not score['errors'])
   if score['eligible']:shutil.copy2(dst,out/(d.name+'.kicad_pcb'))
  print(score,flush=True)
  (out/(d.name+'.json')).write_text(json.dumps(score))
