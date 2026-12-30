# SPDX-License-Identifier: GPL-3.0-or-later
"""Publication-only contact sheet by smallest and largest free-count paired starts."""
import ctypes as ct,html,json,os,sys,math,argparse,re,io,hashlib
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont,ImageOps
def raster(svg,dest,w,h):
 # Render the self-generated vector scene via librsvg and Cairo.
 c=ct.CDLL("libcairo.so.2");v=ct.CDLL("librsvg-2.so.2");o=ct.CDLL("libgobject-2.0.so.0")
 ptr=ct.c_void_p;num=ct.c_int;chars=ct.c_char_p
 def api(lib,fn,restype,*types):
  f=getattr(lib,fn);f.argtypes=list(types);f.restype=restype;return f
 payload=svg.encode()
 doc=api(v,"rsvg_handle_new_from_data",ptr,chars,ct.c_size_t,ptr)(payload,len(payload),None)
 if not doc:raise ValueError("invalid vector scene")
 surface=api(c,"cairo_image_surface_create",ptr,num,num,num)(0,w,h)
 ctx=api(c,"cairo_create",ptr,ptr)(surface)
 try:
  assert api(v,"rsvg_handle_render_cairo",num,ptr,ptr)(doc,ctx)
  assert api(c,"cairo_surface_write_to_png",num,ptr,chars)(surface,os.fsencode(dest))==0
 finally:
  api(c,"cairo_destroy",None,ptr)(ctx)
  api(c,"cairo_surface_destroy",None,ptr)(surface)
  api(o,"g_object_unref",None,ptr)(doc)

def display(t):
 return ('nominal' if t["strict"] and t["measurements"].get("nominal",{}).get("complete") else "supplementary" if t["strict"] and t["measurements"].get("nominated",{}).get("complete") else "partial" if t["strict"] else "held")
def load(p):
 obj=json.loads(p.read_text())
 if "sha256"in obj:
  expected=obj.pop("sha256");assert hashlib.sha256(json.dumps(obj,sort_keys=True,allow_nan=False,separators=(",",":")).encode()).hexdigest()==expected
 return obj
def select(result,plan,arms):
 records={}
 for q in result["records"]:
  if q["chosen"]and q["arm"]in arms:
   k=(q["board"],q["seed"]);records.setdefault(k,{})[q["arm"]]=q
 groups=[(plan["footprint_support"][k[0]]["free"],k,v)for k,v in records.items()if all(x in v and v[x]["strict"]for x in arms)]
 if not groups:raise ValueError("no strict pair")
 sorted1=sorted(groups,key=lambda t:(t[0],t[1]))
 lo=sorted1[0]
 hi=min(groups,key=lambda t:(-t[0],t[1]))
 return [lo]if hi[1][0]==lo[1][0]else[lo,hi]
def sheet(run,folder,arms,out,title,more=()):
 plan=load(folder/"fieldplan.json");result={"records":[]};keys=set();plans=set()
 pictures={};locations={}
 for r in [run,*more]:
  t=load(r/"judgments.json");plans.add(t["fieldplan"]);seen=load(r/"gallery/pareto.json")
  assert t["manifest"]==seen["manifest"] and t["fieldplan"]==seen["fieldplan"]
  for row in t["records"]:
   if row["chosen"]and row["arm"]in arms:
    key=row["board"],row["seed"],row["arm"]
    assert key not in keys;keys.add(key)
    result["records"].append(row)
  for sha,info in seen["images"].items():
   if sha in pictures:assert info["sha256"]==pictures[sha]["sha256"]
   pictures[sha]=info;locations[sha]=r
 assert len(plans)==1
 flags=select(result,plan,arms)
 width=2240;height=350+len(flags)*918
 canvas=Image.new("RGB",(width,height),"#f1f5f6");page=ImageDraw.Draw(canvas)
 def label(x,y,text,h=26,bold=False,color="#142a35",maxwidth=None):
  while True:
   font=ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans"+("-Bold"if bold else"")+".ttf",h)
   if page.textlength(text,font=font)<(maxwidth or (width-x-20)):break
   h-=1
   if h<12:raise ValueError("text too long")
  page.text((x,y),text,font=font,fill=color)
 label(56,32,"HASLAMPCB     /     R12     /     MATCHED PROBES",23,True,"#236062")
 label(54,76,title,52,True)
 label(56,149,"Smallest and largest eligible boards by free component count. First paired seed. Same board scale within each row.",28)
 for row,(count,key,options)in enumerate(flags):
  board,seed=key;top=240+row*918
  label(56,top,board.title(),42,True)
  spec=plan["footprint_support"][board]
  label(585,top+15,f'{count} free  ·  {spec["footprints"]} total  ·  {spec["layers"]} layers  ·  Seed {seed}',26,True,"#3c6171")
  scope=next((t for t in ("nominal","nominated")if all(u["measurements"].get(t,{}).get("complete")for u in options.values())),None)
  if scope:assert len({tuple(t["measurements"][scope]["probe_mm"])for t in options.values()})==1
  for c,arm in enumerate(arms):
   z=options[arm];x=55+1084*c;info=pictures[z["artifact_sha"]]
   src=locations[z["artifact_sha"]]/"gallery"/"boards"/info["filename"]
   assert hashlib.sha256(src.read_bytes()).hexdigest()==info["sha256"]
   with tempfile.TemporaryDirectory()as tmp:
    png=Path(tmp)/"preview.png";raster(src.read_text(),png,info["width"],info["height"])
    q=ImageOps.contain(Image.open(png).convert("RGB"),(1005,599),Image.Resampling.LANCZOS)
   page.rounded_rectangle((x,top+79,x+1040,top+711),18,fill="#0b1926")
   canvas.paste(q,(x+(1040-q.width)//2,top+79+(632-q.height)//2))
   label(x,top+732,arm+"   /   "+z['id'],29,True,"#164f55",1040)
   if scope:
    seen=z["measurements"][scope];v=seen["axes"]
    def point(k,s):
     t=next((q for b,q in v.items()if b==k or b.startswith(k+"/")),{})
     t=t.get("peec",t.get("steady"))
     return f"{t['median']*s:.4g}"if t else "—"
    label(x,top+779,f"Loss {point('dc_W',1e6)} µW   ·   Drop {point('max_drop_V',1e3)} mV   ·   Rise {point('thermal_rise_K',1)} K",25,maxwidth=1040)
    label(x,top+821,f"Loop {point('loop_area_mm2',1)} mm²   ·   |M| {point('copper_mutual_H',1e12)} pH   ·   "+("Primary"if scope=="nominal"else"Supplement"),25,maxwidth=1040)
   else:label(x,top+783,"Matched field evidence incomplete. See separate gate record.",25,maxwidth=1040)
 label(56,height-90,"Orange front  ·  Cyan back  ·  Gold pads  ·  Purple inner planes. PEEC and thermal medians. See the gallery for interval overlap.",26)
 canvas.save(out)
if __name__=="__main__":
 import tempfile
 a=argparse.ArgumentParser();a.add_argument("run",type=Path);a.add_argument("plan",type=Path);a.add_argument("first");a.add_argument("second");a.add_argument("out",type=Path);a.add_argument("title");a.add_argument("--also",nargs="*",default=[],type=Path)
 u=a.parse_args();sheet(u.run,u.plan,[u.first,u.second],u.out,u.title,u.also)
