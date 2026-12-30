# SPDX-License-Identifier: GPL-3.0-or-later
"""Unblinded read-only analysis of previously graded paired nominees, never a selector."""
import argparse,collections,json,statistics
from pathlib import Path
import rate12 as r
def counts(values):
 return dict(sorted(collections.Counter(values).items()))
def status(v):
 if v is None:return "no-record"
 if v["arm"]=="human":return "as-saved"if v.get("submitted_human")else"diagnostic-only"
 return "strict"if v["strict"]else"held"
def bundle(z):
 return {k:z[k]for k in ("board","seed","arm","id","artifact_sha","strict","mechanical","submitted_clean","submitted","refill","changed_fill")}
def paired(match,left,right,scope,menu):
 z={"board":match[0],"seed":match[1],"scope":scope,"left_arm":left[0],"right_arm":right[0],"left_status":status(left[1]),"right_status":status(right[1]),"opportunities":[]}
 for key,item in zip(("left","right"),(left,right)):
  if item[1]:z[key+"_record"]=bundle(item[1])
 if not left[1]or not right[1]:z["outcome"]="no-pair";return z
 x,y=left[1],right[1]
 z.update(r.compare(x,y,scope,True))
 if scope!="all" or not z.get("full"):return z
 for t in menu.values():
  if not t["strict"]or t["artifact_sha"]==x["artifact_sha"]:continue
  a=r.compare(t,x,scope,True)
  b=r.compare(t,y,scope,True)
  if not (a["full"]and b["full"]):continue
  z["opportunities"].append(dict(id=t["id"],arm=t["arm"],artifact_sha=t["artifact_sha"],vs_selected=a["outcome"],vs_control=b["outcome"],direction_vs_selected=a["direction"],direction_vs_control=b["direction"],change_vs_selected=a["delta"],change_vs_control=b["delta"]))
 return z
def pulse(rows,partial=False):
 strict=lambda v:v in ("as-saved","strict")
 both=[z for z in rows if all(strict(z[k+"_status"])for k in ("left","right"))]
 full=[z for z in both if z.get("full")]
 eligible=[z for z in both if z.get("direction")]if rows[0]["scope"]=="FV"else full
 if partial:eligible=[z for z in both if z.get("direction")or z.get("observations")or z.get("electric")]
 out=dict(start_records=len(rows),left=counts(z["left_status"]for z in rows),right=counts(z["right_status"]for z in rows),both=len(both),outcomes=counts(z["outcome"]for z in both),eligible=len(eligible),distinct=sum(not z["same"]for z in eligible),axes={})
 for k,kd in [("direction","delta"),("observations","observation_delta"),("electric","electric_delta")]:
  axes=sorted({a for z in eligible for a in z[k]})
  table={}
  for axis in axes:
   choices=counts(z[k].get(axis,"absent")for z in eligible)
   values=collections.defaultdict(list)
   for z in eligible:
    for method,u in z.get(kd,{}).get(axis,{}).items():values[method].append(u)
   by_method={m:dict(n=len(v),**{k:statistics.median(a[k]for a in v)for k in ("low","delta","high","left","right")})for m,v in values.items()}
   table[axis]=dict(direction=choices,median=by_method)
   if not partial and k=="direction"and rows[0]["scope"]=="all":
    table[axis]["opportunity"]=dict(covered=sum(bool(z["opportunities"])for z in eligible),policy_lower=sum(any(o["direction_vs_selected"].get(axis)=="lower"for o in z["opportunities"])for z in eligible),missed_lower=sum(z[k].get(axis)!="lower"and any(o["direction_vs_control"].get(axis)=="lower"for o in z["opportunities"])for z in eligible))
  out["axes"][k]=table
 return out
def main():
 p=argparse.ArgumentParser()
 p.add_argument("runs",type=Path,nargs="+");p.add_argument("--left",required=True);p.add_argument("--right",required=True)
 p.add_argument("--menu",default="");p.add_argument("--out",required=True,type=Path)
 a=p.parse_args()
 arms=set([a.left]+list(filter(None,a.menu.split(","))))
 groups=collections.defaultdict(list)
 plans=set();stamps=[];used=set()
 for folder in a.runs:
  raw=json.loads((folder/"judgments.json").read_text())
  plans.add((raw["fieldplan"],raw["file"],raw["program"]));stamps.append(raw["manifest"])
  for z in raw["records"]:
   key=z["board"],z["seed"]
   assert (*key,z["arm"],z["id"])not in used
   used.add((*key,z["arm"],z["id"]))
   groups[key].append(z)
 assert len(plans)==1 and a.left!=a.right
 notes={};table=[];slices=("nominal","paired","FV") if "human" in(a.left,a.right)else("nominal","nominated","all","FV")
 for scope in slices:
  batch=[]
  for tag,group in sorted(groups.items()):
   chosen={}
   for v in group:
    if v["chosen"]:
     assert v["arm"]not in chosen,(v["arm"],tag)
     chosen[v["arm"]]=v
   menu={v["artifact_sha"]:v for v in group if v["arm"]in arms and v["strict"]}
   batch.append(paired(tag,(a.left,chosen.get(a.left)),(a.right,chosen.get(a.right)),scope,menu))
  notes[scope]=pulse(batch);notes[scope]["electrical_support"]=pulse(batch,True);table+=batch
  q=notes[scope];print(scope,q["start_records"],q["both"],q["eligible"],q["outcomes"])
  print(" ",{axis:val["direction"]for axis,val in q["axes"]["direction"].items() if axis.split("/")[0]in ("dc_W","max_drop_V","thermal_rise_K","concentration_A_mm2","loop_area_mm2","copper_mutual_H","shared_ohm")})
 a.out.write_text(json.dumps(dict(plans=sorted(plans),manifests=stamps,menu=sorted(arms),left=a.left,right=a.right,definitions="Left minus right. Scopes separate. FV is auxiliary. The nested electrical_support keeps matched partial pairs wherever a metric is available without filling missing metrics. These do not establish Pareto dominance. Eligible excludes human diagnostic-only, incomplete or held. Opportunities apply only on the all-artifacts common grid and are not alternative selections. Summaries over records present only. Include separate trial failure ledger for end-to-end rates.",summary=notes,pairs=table),sort_keys=True,allow_nan=False,indent=1)+"\n")
if __name__=="__main__":main()
