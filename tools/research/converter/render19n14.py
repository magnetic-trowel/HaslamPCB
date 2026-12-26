# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

from pathlib import Path
import json
from haslam.board.kicad_file import load
from PIL import Image,ImageDraw,ImageFont
from haslam.board.transform import courtyard
from haslam.route.critical_recheck import pad_poly
import shapely as sh
from functools import lru_cache
ink='#142539'; teal='#007F76';rust='#B54522';amber='#F7C954'; red='#B01939'
@lru_cache(None)
def font(sz):
 for path in ('arialbd.ttf','DejaVuSans-Bold.ttf'):
  try:return ImageFont.truetype(path,sz)
  except OSError:pass
 return ImageFont.load_default()
def label(x,y,s,sz,col=ink,anchor='lm'):
 d.text((x,y),s,font=font(sz),fill=col,anchor=anchor)
def geom(g,col,inside=None,outline=None,th=2):
 if not g.is_empty:
  if hasattr(g,'geoms'):
   for gg in sorted(g.geoms,key=lambda x: -sh.Polygon(x.exterior).area if x.geom_type=='Polygon' else 0): geom(gg,col,inside,outline,th)
  elif g.geom_type=='Polygon':
   d.polygon([pt(x) for x in g.exterior.coords],fill=col,outline=outline,width=th)
   if inside:
    for ring in g.interiors:d.polygon([pt(x) for x in ring.coords],fill=inside)
def pt(p):return (round(X+(p[0]-left)*scale),round(Y+(p[1]-top)*scale))

def panel(n,col,title,metrics,*,peak=False):
 global X,Y
 b=load(n+'.kicad_pcb')
 X=60+col*1450
 r=json.load(open(n+('.dense.json' if Path(n+'.dense.json').exists() else '.0.24.audit.json')))

 label(X,156,title,38)
 msg=f"{r['opens']} open   ·   {sum(r['errors'].values())} errors   ·   {len(r['overlaps'])} envelope flags"
 label(X+1360,156,msg,26,red if not r['clean'] else teal,'rm')
 watts=max(x['values'][0] for x in r['observations'] if x['id']=='loss.copper' and x['values'][0] is not None)
 pickup=(f"{1000*max(x['values'][0] for x in r['observations'] if x['id']=='pickup.peak' and x['values'][0] is not None):.3f} mV peak" if peak else f"{metrics['series_uV'][-1]:.2f} µV at fSW")
 loop=r['loops'][0]['L_loop_nH']
 if 'fine' in metrics:
  watts,loop=metrics['fine']['loss.copper'],metrics['fine']['loop_nH']
  pickup=f"{1000*metrics['fine']['pickup.peak']:.3f} mV peak"
 label(X,219,f"{1000*watts:.4f} mW    /    {loop:.3f} nH    /    {pickup}    /    {r['vias']} vias",29)
 layers=b.stackup.copper if metrics.get("show_stack") else ["F.Cu","B.Cu"]
 for k,cu in enumerate(layers):
  side='F' if cu=='F.Cu' else 'B' if cu=='B.Cu' else None
  color=rust if side=='F' else teal if side=='B' else ['#7565BC','#387CB2'][(k-1)%2]
  Y=305+k*(H+115)
  label(X,Y-36,'TOP COPPER' if side=='F' else 'BOTTOM COPPER   /   viewed through the board' if side else 'INNER COPPER   /   '+cu,28,color)
  base='#182739'
  geom(b.outline[0],base)
  metal=sh.from_wkb(Path(n+cu+'.wkb').read_bytes())
  geom(metal,color,base)
  footprints={}
  for f in b.footprints:
   for p in f.pads:
    if cu in p.layers:geom(pad_poly(f,p),'#FFC877' if k==0 else '#8DE0D3')
   if f.side==side and f.pads:
    footprints[f.ref]=sh.union_all(courtyard(f,which='extent'))
    geom(footprints[f.ref],None,None,amber,3)
  for v in [*b.vias,*[p for f in b.footprints for p in f.pads if p.drill]]:
   x,z=pt((v.x,v.y));r=v.drill*scale/2
   d.ellipse((x-r,z-r,x+r,z+r),fill='#FCFCFC',outline=ink,width=2)

  for ref,g in footprints.items():
   if g.is_empty or not ref:continue
   x,z=pt(g.centroid.coords[0])
   size=min(31,max(16,int(.48*scale*min(g.bounds[2]-g.bounds[0],g.bounds[3]-g.bounds[1]))))
   w=font(size).getlength(ref)/2+4
   d.rounded_rectangle([x-w,z-size*.65,x+w,z+size*.65],4,fill=amber)
   label(x,z,ref,size,ink,'mm')
  geom(b.outline[0],None,None,ink,3)

def render(base,folder):
 global d,left,top,scale,H
 name=folder.name
 stats=json.loads((folder/'report.json').read_text())['rows']
 rank=json.loads((base/'rank.json').read_text())
 tags=[(rank['quiet'],"Previous low-pickup candidate")]
 if name=='buck6':
  tags.insert(0,(rank['balanced'],"Previous balanced candidate"))
  tags.append(('generation','New placement and routing'))
 else:
  tags.append((next(k for k in stats if k.endswith('-field')),'New field-guided pours'))
 b=load(str(base/'human.kicad_pcb'))
 left,top,right,bot=sh.union_all([b.outline[0]]+[p for f in b.footprints if f.pads for p in courtyard(f,which="extent")]).bounds
 scale=min(1340/(right-left),1370/(bot-top))
 H=round((bot-top)*scale)
 im=Image.new('RGB',(1450*len(tags)+40,490+2*H),'#F7F8F9');d=ImageDraw.Draw(im)
 label(58,60,dict(buck6="XT30 power module",buck5="Terminal-block buck",boost5="Display backlight boost")[name]+"    /    M19n.14",47)
 label(im.width-70,60,'Copper loss   /   Loop inductance   /   Fundamental pickup   /   Via count',32,ink,'rm')
 for i,(k,title) in enumerate(tags):
  root=folder if (folder/(k+'.0.24.audit.json')).exists() else base
  panel(str(root/k),i,title,stats[k])
 im.save(folder/'comparison.png')
 im.resize((1800,round(im.height*1800/im.width)),Image.Resampling.LANCZOS).save(folder/'preview.png')


if __name__=="__main__":
 import sys
 render(*map(Path,sys.argv[1:]))
