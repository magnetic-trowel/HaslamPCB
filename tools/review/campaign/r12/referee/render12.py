# SPDX-License-Identifier: GPL-3.0-or-later
"""Reconstruct stable, local SVG drawings from the submitted KiCad copper snapshot."""
from pathlib import Path
import html,math,re
import shapely as sh
import run10 as r,lock10 as l,native10 as n
r.independent()
def fmt(v):
 return f"{v:.4f}".rstrip('0').rstrip('.')or"0"
def path(g):
 if g is None or g.is_empty:return ""
 if not isinstance(g,sh.Polygon):return "".join(path(t)for t in sh.get_parts(g)if t.geom_type!="LineString"and t.geom_type!="Point")
 return "".join("M"+" ".join(fmt(x)+","+fmt(y)for x,y in list(ring.coords)[:-1])+"Z"for ring in [g.exterior,*g.interiors])
def dot(x,y,r,style):
 return f'<circle cx="{fmt(x)}" cy="{fmt(y)}" r="{fmt(r)}" {style}/>'
def draw(row,strict,dest):
 job=row["job"];artifact=l.digest(row["lock"]["files"]);name=artifact[:24]+".svg";target=dest/name
 code=r.fingerprint("native");current=r.read_cached(strict/job,code,job,"native")
 ref,_,_=r.native_sources(strict/job,current);src=ref.parent/"candidate.kicad_pcb"
 assert l.sha(src)==row["lock"]["files"][l.PCB]
 fills=n.saved_copper(l.read(ref.parent/"islands.json")[0])[0]
 b=n.load(src)
 outline=sh.union_all(b.outline)
 left,top,right,bottom=outline.bounds
 width,height=right-left,bottom-top
 unit=max(width,height)/1450
 scale=1.24/unit
 margin=15*unit;w=round((width+2*margin)*scale);h=round((height+2*margin)*scale)
 canvas=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="{fmt(left-margin)} {fmt(top-margin)} {fmt(width+2*margin)} {fmt(height+2*margin)}">']
 add=canvas.append
 def shape(g,style):
  data=path(g)
  if data:add(f'<path d="{data}" fill-rule="evenodd" {style}/>')
 border=path(outline)
 add(f'<defs><clipPath id="board"><path d="{border}" clip-rule="evenodd"/></clipPath></defs>')
 shape(outline,'fill="#101e2d" stroke="#425a6f" stroke-width="0.11"')
 add('<g clip-path="url(#board)">')
 # Low-contrast pours keep the actual tracks distinguishable on either face.
 copper=list(b.stackup.copper)
 order=[*copper[-2:0:-1],copper[-1],copper[0]]
 colors={copper[0]:("#bc6956","#ff9267"),copper[-1]:("#218799","#5be0e6")}
 for layer in order:
  wash,solid=colors.get(layer,("#716597","#b8a3fe"))
  add(f'<g opacity="{.48 if layer in colors else .25}" fill="{wash}">')
  for nets in (fills,b.copper):
   for k,ls in nets.items():
    for g in ls.get(layer,[]):shape(g,'')
  add('</g>')
 for layer in order:
  solid=colors.get(layer,("","#ae97e0"))[1]
  add(f'<g stroke="{solid}" stroke-linecap="round" stroke-linejoin="round" fill="none" opacity=".96">')
  for t in b.tracks:
   if t.layer!=layer:continue
   coords=n.track_coords(t)
   d='M'+" ".join(f'{fmt(x)},{fmt(y)}' for x,y in coords)
   add(f'<path d="{d}" stroke-width="{fmt(t.width)}"/>')
  add('</g>')
 labels=[];padshapes=[];drills=[]
 for f in sorted(b.footprints,key=lambda t:t.side):
  if not f.pads:continue
  pads=[]
  for a in f.pads:
   use=[layer for layer in copper if layer in a.layers]
   if not use:continue
   g=n.transform.place_geom(n.pad_shape(a,use[0]),f.x,f.y,f.rot,f.side)
   if g is None or g.is_empty:continue
   pads.append(g)
   if a.kind!="np_thru_hole":padshapes.append((g,use[0]==copper[0]))
   if a.drill:drills.append((a.x,a.y,a.drill/2))
  if not pads:continue
  g=sh.union_all([n.transform.place_geom(j,f.x,f.y,f.rot,f.side)for j in(f.body or f.courtyard)])
  if g.is_empty:g=sh.union_all(pads).convex_hull
  style='fill="#0b151e" fill-opacity=".56" stroke="#d7e2eb" stroke-opacity=".93" stroke-width="0.06" stroke-linejoin="round"'
  if f.side=="B":style+=' stroke-dasharray=".19 .12"'
  shape(g,style)
  if re.fullmatch(r'[A-Za-z]{1,5}[0-9]{1,4}[A-Za-z]?',f.ref):
   center=g.centroid
   labels.append((f.ref,center.x,center.y,g.area))
 for g,front in sorted(padshapes,key=lambda x:x[1]):
  shade="#f4d490" if front else "#99c0ce"
  shape(g,f'fill="{shade}" stroke="#122333" stroke-width="0.026"')
 for v in b.vias:
  add(dot(v.x,v.y,v.size/2,'fill="#a2c7ce" stroke="#0a263b" stroke-width=".04"'))
  drills.append((v.x,v.y,v.drill/2))
 for x,y,rad in drills:
  add(dot(x,y,rad,'fill="#070e16" stroke="#070e16" stroke-width=".01"'))
 add('</g>')
 # All labels are computed from reference designators, never free-form CAD text.
 occupied=[];lmarks=[];leaders=[]
 for name0,cx,cy,area in sorted(labels,key=lambda v:(-v[3],v[0])):
  if not re.fullmatch(r"[A-Za-z_]+[0-9]+[A-Za-z0-9_]*",name0):name0="P"+str(len(occupied)+1)
  size=unit*(21 if len(labels)<50 else 17.5)
  ww=(len(name0)*.66+.52)*size;hh=size*1.24
  pos=None
  for j in range(11):
   m=1 if j==0 else 12
   options=[]
   for z in range(m):
    a=z*2*math.pi/m
    x=min(max(cx+j*hh*.56*math.cos(a),left-margin*.5+ww/2),right+margin*.5-ww/2)
    y=min(max(cy+j*hh*.56*math.sin(a),top-margin*.5+hh/2),bottom+margin*.5-hh/2)
    collision=any(abs(x-u)<(ww+pw)/2+.09*size and abs(y-v)<(hh+ph)/2+.09*size for u,v,pw,ph in occupied)
    if not collision:options.append((math.hypot(x-cx,y-cy),x,y))
   if options:
    dist,x,y=min(options);pos=(x,y);break
  if pos is None:continue
  occupied.append((x,y,ww,hh))
  if dist>hh*.8:
   leaders.append(f'<path d="M{fmt(x)},{fmt(y)} L{fmt(cx)},{fmt(cy)}" stroke="#ecf5fc" stroke-width="{fmt(.055*size)}" fill="none"/>')
  lmarks.append(f'<rect x="{fmt(x-ww/2)}" y="{fmt(y-hh/2)}" width="{fmt(ww)}" height="{fmt(hh)}" rx="{fmt(size*.17)}" fill="#091522" opacity=".92"/>')
  lmarks.append(f'<text x="{fmt(x)}" y="{fmt(y+.35*size)}" fill="#f1f6fb" text-anchor="middle" font-family="DejaVu Sans, sans-serif" font-weight="bold" font-size="{fmt(size)}">{html.escape(name0)}</text>')
 canvas.extend(leaders);canvas.extend(lmarks);add('</svg>')
 target.write_text("".join(canvas),encoding="utf-8")
 return dict(filename=name,sha256=l.sha(target),board=row["board"],artifact=artifact,tags=len(occupied),refs=len(labels),width=w,height=h)
