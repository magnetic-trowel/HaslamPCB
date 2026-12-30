# SPDX-License-Identifier: GPL-3.0-or-later
"""Supplementary zero-pad obstacle evidence. Independent of primary eligibility."""
from pathlib import Path
import collections,itertools,json,math,sys,argparse,hashlib
import shapely as sh
from shapely import affinity
from haslam.board import kicad_file as reader,transform
from haslam.place.legalize import hole_shape
import gates12 as g
from gates12 import l
NM=1e-6
def place(fp,poly):
 return sh.set_precision(transform.place_geom(poly,fp.x,fp.y,fp.rot,fp.side),NM)
def fab(fp,node,side):
 # Fab primitives stored in board-side local coords; do not flip these twice.
 chains=[];rings=[];errors=0
 for elem in node:
  if not isinstance(elem,list)or not elem or elem[0]not in reader.FP_SHAPES or side+".Fab"not in reader._shape_layers(elem):continue
  try:o,r=reader.shape_pieces(elem,reader.geom.ARC_TOL)
  except (ValueError,IndexError,TypeError):errors+=1;continue
  chains+=o;rings+=r
 if not chains and not rings:return None,errors
 polys,flags=reader.geom.polygons(chains,rings,eps=reader.COURTYARD_CHAIN_EPS)
 errors+=int(bool(flags["open_ends"]or flags["degenerate"]or flags["overlap"]or flags["gap"]>NM))
 if not polys:return None,errors+1
 poly=affinity.rotate(sh.union_all(polys),-fp.rot,origin=(0,0))
 return sh.set_precision(affinity.translate(poly,fp.x,fp.y),NM),errors
def declarations(fp,node):
 result={};unknown=[];faces=set()
 for face in "FB":
  local=fp.courtyard if face==fp.side else fp.courtyard_back
  if local:
   faces.add(face);result[face]=("court",place(fp,sh.union_all(local)))
  else:
   geom,n=fab(fp,node,face)
   if n:unknown.append("unclosed_or_complex_fab")
   if geom is not None and not geom.is_empty:
    faces.add(face);result[face]=("fab",geom)
 if any(q.startswith(("bad_graphic","courtyard_"))for q in fp.flags):unknown.append("malformed_or_repaired")
 model=any(reader.kids(node,"model"))
 if not faces:
  if model:unknown.append("model_no_outline")
  elif any(q.endswith(".Fab")or q.endswith(".CrtYd")for q in fp.draws):unknown.append("no_closed_outline")
  elif fp.draws and all(q.endswith(".SilkS")for q in fp.draws):unknown.append("silkscreen_only")
  else:unknown.append("no_declared_envelope")
 if fp.pads and fp.side not in result and fp.body:
  result[fp.side]=("fallback",place(fp,sh.union_all(fp.body)))
 return result,sorted(set(unknown)),model
def collect(path):
 text=Path(path).read_text(encoding="utf-8");tree=reader.parse_board(text)
 nodes=[t for t in tree if isinstance(t,list)and t and t[0]in ("module","footprint")]
 b=reader.from_tree(tree,Path(path),text_length=len(text),rules=False)
 byid={key:node for (key,_),node in zip(reader.footprint_keys(nodes),nodes,strict=True)}
 assert set(byid)=={fp.uuid for fp in b.footprints}
 return b,byid
def inspect(path,inventory=False):
 b,nodes=collect(path)
 items=[];stamps=[];regions=[];holes=[];owned=[];bodies=[]
 outline=sh.union_all(b.outline,grid_size=NM)
 for index,fp in enumerate(b.footprints):
  zero=not fp.pads
  if inventory and not zero:continue
  parts,issues,model=declarations(fp,nodes[fp.uuid])
  if zero:
   keep=[k for k in b.keepouts if k.footprint==fp.uuid]
   zones=[k for k in b.zones if k.footprint==fp.uuid]
   identity=l.digest([fp.ref,fp.value,fp.lib_id,fp.side,round(fp.rot%360,6)%360,round(fp.x,6),round(fp.y,6),model,sorted(fp.draws),sorted((k,v[0],sh.normalize(v[1]).wkb_hex)for k,v in parts.items())])
   stamps.append(identity)
   items.append(dict(index=index,side=fp.side,model=model,faces={k:v[0]for k,v in parts.items()},evidence=issues,keepouts=len(keep),zones=len(zones),
     edge_cuts=len(fp.edge_cuts),on_board=bool(fp.on_board),identity=identity))
   owned.extend(keep)
  if inventory:continue
  for side,(kind,poly)in parts.items():
   regions.append((index,zero,side,kind,poly,fp.uuid))
  for pad in fp.pads:
   if pad.drill:
    poly=place(fp,hole_shape(pad));holes.append((index,pad.kind,poly))
 z=dict(source_fingerprint=l.digest(sorted(stamps)),objects=items)
 if inventory or not items:return z
 z["supplement"]=check(regions,outline,holes,b.keepouts,owned)
 return z
def check(regions,outline,holes,keepouts,owned):
 out=collections.defaultdict(list)
 def hit(key,a,b,**data):
  if not a.intersects(b):return
  area=sh.intersection(a,b,grid_size=NM).area
  if area>0:out[key].append(dict(**data,mm2=area))
 for j,(i,zero,side,kind,x,uuid)in enumerate(regions):
  if not zero:continue
  outside=sh.difference(x,outline,grid_size=NM).area
  if outside:out["outside_or_cutout"].append(dict(index=i,face=side,basis=kind,mm2=outside,entire=x.intersection(outline).area==0))
  for k,(t,z,face,role,y,other)in enumerate(regions):
   if i==t or z and k<j or side!=face:continue
   hit("fallback_overlap"if role=="fallback"else"declared_overlap",x,y,index=i,peer=t,face=side,basis=kind,peer_basis=role)
  for t,role,y in holes:
   if t!=i:hit("drilled_projection",x,y,index=i,peer=t,kind=role,face=side)
 for j,k in enumerate(keepouts):
  held=any(k is z for z in owned)
  if held and(k.tracks or k.vias or k.pads or k.copperpour):out["native_copper_rule_required"].append(dict(zone=j,copperpour=k.copperpour,via=k.vias,pad=k.pads,track=k.tracks))
  for i,zero,face,kind,x,uuid in regions:
   if (not zero and not held)or uuid==k.footprint or face+".Cu"not in k.layers:continue
   if k.footprints:hit("body_keepout",x,k.outline,index=i,zone=j,basis=kind,face=face)
   if k.placement and k.placement.get("enabled"):hit("placement_requires_selector",x,k.outline,index=i,zone=j,face=face)
 return dict(out)
def run(folder,out,inventory):
 entries={};labels=[];base={}
 for row,rec in g.frozen(folder,folder/"audit.json"):
  board=rec["board"];key=l.digest(rec["lock"]["files"])
  if board not in base:base[board]=inspect(l.fixture(row["data"])["source"+l.PCB],inventory=True)
  if key not in entries:
   if base[board]["objects"]:
    obj=inspect(row["file"],inventory=inventory)
    obj["preserved"]=obj["source_fingerprint"]==base[board]["source_fingerprint"]
    entries[key]=obj
   else:entries[key]=dict(objects=[],no_source_obstacle=True)
  labels.append(dict(board=board,seed=row["seed"],arm=row["arm"],id=row["id"],chosen=row["chosen"],artifact=key))
 l.write(out,dict(schema="zero-pad-diagnostic/1",code=l.sha(__file__),scope=l.sha(folder/"manifest.json"),inventory=inventory,inputs=base,labels=labels,records=entries))
def test():
 from types import SimpleNamespace
 b=sh.box(1,1,3,2)
 regions=[(0,True,"F","court",b,"f"),(1,False,"F","fab",sh.box(2,1,4,2),"p"),(2,False,"B","court",b,"b"),(3,False,"F","fallback",sh.box(0,0,1,1),"h")]
 ko=SimpleNamespace(footprint="f",layers=["F.Cu"],footprints=True,copperpour=True,pads=False,tracks=False,vias=False,outline=sh.box(2,1,4,2),placement=None)
 t=check(regions,sh.box(0,0,5,3),[(3,"hole",b)],[ko],[ko]);assert len(t["declared_overlap"])==1 and t["declared_overlap"][0]["mm2"]==1 and"fallback_overlap"not in t
 assert t["body_keepout"][0]["index"]==1 and len(t["drilled_projection"])==1 and t["native_copper_rule_required"][0]["copperpour"]
 raw=['footprint',['fp_rect',['start',0,0],['end',2,1],['layer','B.Fab']]]
 x=SimpleNamespace(x=1,y=2,rot=90,side="B",courtyard=[],courtyard_back=[],pads=[],flags=[],draws=["F.Fab"])
 d,issues,model=declarations(x,raw);assert d["B"][1].bounds==(1,0,2,2) and not issues
 x.draws=["F.SilkS"];d,issues,model=declarations(x,["footprint"]);assert d=={} and issues==["silkscreen_only"]
 print("controls OK")
if __name__=="__main__":
 p=argparse.ArgumentParser();p.add_argument("mode",choices=("test","inventory","check"));p.add_argument("folder",type=Path,nargs="?");p.add_argument("out",type=Path,nargs="?")
 k=p.parse_args()
 if k.mode=="test":test()
 if k.mode=="inventory":
  for name,path in l.read(k.folder/"fixtures.json").items():
   obs=inspect(l.fixture(path)["source"+l.PCB],inventory=True)["objects"]
   if obs:print(name,len(obs),dict(collections.Counter((str(t["faces"]),tuple(t["evidence"]),t["model"],t["on_board"])for t in obs)))
 if k.mode=="check":run(k.folder,k.out,False)
