# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""grade.py CASE BOARD OUT: benchmark joint-fixed score + independent physics + renders -> OUT/grade.json"""
import json, os, re, subprocess, sys, shutil
from pathlib import Path
R=Path(os.environ['LAYOUT_LAB']); REPO=Path(__file__).resolve().parents[4]; sys.path.insert(0,str(REPO/'bench/src'))      # LAYOUT_LAB: folder with tasks/ and cases/
from haslambench import score, tools
case,board,out=sys.argv[1],Path(sys.argv[2]).resolve(),Path(sys.argv[3]); out.mkdir(parents=True,exist_ok=True)
td=R/'tasks'/case; rec=json.loads((td/'task.json').read_text())
s=score.score_joint_task(td,board,out/'score',rec,input_kind='place-fixed')
keep='valid legal clean clean_strict unconnected completion errors errors_by_type errors_by_type_strict placement_errors outside warnings track_length_mm vias hpwl_mm integrity foreign locked_moved strict_promoted'.split()
g={k:s.get(k) for k in keep}
i=dict(g['integrity'] or {}); fk=set((g['foreign'] or {}).get('by_kind',{})); g['ok']=all(v for k,v in i.items() if not k.endswith('untouched')) and fk<={'footprint','gr_text','gr_circle','gr_line','gr_rect','gr_poly'} and g['unconnected']==0 and g['errors']==0 and not g['placement_errors'] and not g['outside'] and not (g['errors_by_type_strict'] or {})
rb=out/'score/routing/board.kicad_pcb'
if rb.exists():
    fb=out/'filled.kicad_pcb'; shutil.copy(rb,fb); shutil.copy(rb.with_suffix('.kicad_pro'),fb.with_suffix('.kicad_pro'))
    subprocess.run([*os.environ['HASLAM_KICAD_WRAP'].split(),'kicad-cli','pcb','drc','--refill-zones','--save-board','--format','json','--severity-all','-o',str(out/'drc.json'),str(fb)],capture_output=True); rb=fb
    env=dict(os.environ,OMP_NUM_THREADS='4')
    p=subprocess.run([REPO/'haslam/.venv/bin/python','-m','haslam.excite.evaluate',rb,'--cell-pitch','0.125',*(['--intent',str(R/'cases'/case/'facts.json')] if 'core' in (R/'cases'/case/'facts.json').read_text() else [])],capture_output=True,text=True,env=env)
    (out/'physics.txt').write_text(p.stdout+p.stderr)
    m=re.search(r'total harm: robust ([\d.e+-]+).*?typical ([\d.e+-]+).*?worst ([\d.e+-]+)',p.stdout+p.stderr)
    g['harm_typical'],g['harm_robust']=(float(m[2]),float(m[1])) if m else (None,None)
    ld=R/'cases'/case/'in/loads.json'
    p=subprocess.run([REPO/'haslam/.venv/bin/python','-m','haslam.review',rb,'--loads',ld,'--pitch','0.25'],capture_output=True,text=True,env=env)
    (out/'dc.json').write_text(p.stdout)
    try:
        d=json.loads(p.stdout); r=d.get('results') or d.get('nets') or {}
        g['copper_loss_mW']=round(1e3*sum(v.get('loss_W') or 0 for v in r.values()),3); g['dc_nets_failed']=[k for k,v in r.items() if v.get('loss_W') is None]
    except Exception as e: g['copper_loss_mW']=None; g['dc_error']=repr(e)[:200]
    p=subprocess.run([REPO/'haslam/.venv/bin/python','-W','ignore',Path(__file__).with_name('second.py'),rb],capture_output=True,text=True,env=env)
    try: g.update(json.loads(p.stdout.strip().split('\n')[-1]))
    except Exception as e: g['second_error']=(p.stderr or repr(e))[-300:]
    for side in ('top','bottom'):
        subprocess.run([*os.environ['HASLAM_KICAD_WRAP'].split(),'kicad-cli','pcb','render','--side',side,'-w','1100','--height','900','-o',str(out/f'{side}.png'),str(rb)],capture_output=True)
(out/'grade.json').write_text(json.dumps(g,indent=1)); print(json.dumps({k:v for k,v in g.items() if k not in('integrity','foreign')}))
