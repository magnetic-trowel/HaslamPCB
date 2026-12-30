# SPDX-License-Identifier: GPL-3.0-or-later
"""Write relative board images, matched intervals and a public HTML index.

Construct this exchange view from an allow-list. Raw job paths, candidate CAD,
model prompts, net names, register strings and exception text stay private.
"""
import csv
from collections import Counter, defaultdict
from html import escape
from pathlib import Path

import gates12 as gates
import plan12
import render12
import lock10 as lock


AXES = {
    "dc_W": ("DC loss", "µW", 1e6),
    "max_drop_V": ("Drop", "mV", 1e3),
    "sense_V": ("Tap", "µV", 1e6),
    "concentration_A_mm2": ("RMS J", "A/mm²", 1),
    "loop_area_mm2": ("Area", "mm²", 1),
    "loop_H": ("L", "nH", 1e9),
    "copper_mutual_H": ("|M|", "pH", 1e12),
    "shared_ohm": ("|R|", "µΩ", 1e6),
    "thermal_rise_K": ("Rise", "K", 1),
    "copper/via_W": ("Plating", "µW", 1e6),
    "copper/maximum_A_mm2": ("Peak J", "A/mm²", 1),
    "portion_W/fill_only": ("Fill only", "µW", 1e6),
    "source_F": ("Source", "pF", 1e12),
    "victims_F": ("Victims", "fF", 1e15),
    "world_F": ("External", "fF", 1e15),
}
SCOPES = ("nominal","nominated","paired","all","human")
SIGNS = {"lower":"↓","higher":"↑","overlap":"~","reversal":"↕",
         "equal":"=","same":"≡","unavailable":"·"}
STYLE = """
*{box-sizing:border-box}body{margin:0 auto;padding:32px 4vw 80px;max-width:1550px;
background:#edf3f4;color:#102934;font:16px/1.5 system-ui,sans-serif}
p{max-width:90ch}a,summary{color:#106453;cursor:pointer;font-weight:650}
header{background:#132f3e;color:#f1f6fa;padding:25px 35px;border-radius:18px}
h1,h2,h3{letter-spacing:-.025em}h1{font-size:clamp(24px,4vw,46px);line-height:1.15}
nav{display:flex;gap:12px 24px;flex-wrap:wrap;padding:18px 0}
article{background:white;padding:20px;border-radius:14px;margin:20px 0}
section{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(260px,100%),1fr));
gap:20px}figure{margin:0}figure img{width:100%;height:260px;object-fit:contain;
background:#081927;border-radius:10px}figcaption{font-size:14px;padding-bottom:8px}
small{color:#445761}header small{color:#83dfc4;letter-spacing:.12em}
.pan{overflow:auto}table{border-collapse:collapse;font-size:13px;width:100%;margin:12px 0;
font-variant-numeric:tabular-nums}th,td{text-align:right;padding:9px;white-space:nowrap;
border-bottom:1px solid #d2dde0}th{background:#e0ebeb}th:first-child,td:first-child{text-align:left}
tr:hover{background:#ebf5fa}details{padding:12px 0}h2{margin-top:12px}
"""


def fields(data, key):
    return {name:row for name,row in data.items()
            if name==key or name.split("/",1)[0]==key}


def display(data, key):
    items=[]
    for name, values in sorted(fields(data,key).items()):
        method=next((k for k in ("peec","steady","coverage","land") if k in values),None)
        if method is None:
            continue
        factor=AXES[key][2]
        detail=" · ".join(f"{m} {factor*x['low']:.5g} to {factor*x['high']:.5g}"
                          for m,x in values.items())
        items.append(f'<span title="{escape(detail)}">{factor*values[method]["median"]:.4g}</span>')
    return " / ".join(items) or "—"


def table(headings, rows):
    text='<div class="pan"><table><thead><tr>'
    text+=''.join(f"<th>{h}</th>" for h in headings)+"</tr></thead><tbody>"
    for cells in rows:
        text+="<tr>"+''.join(f"<td>{x}</td>" for x in cells)+"</tr>"
    return text+"</tbody></table></div>"


def export_csv(path, rows):
    with path.open("w",encoding="utf-8",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=list(dict.fromkeys(k for row in rows for k in row)))
        writer.writeheader()
        writer.writerows(rows)


def study(status):
    if not status["strict"] and status["arm"]!="human":
        return "strict hold"
    if status["arm"]=="human":
        return "as saved" if status["submitted_human"] else "as saved · diagnostic"
    if status["measurements"].get("nominal",{}).get("complete"):
        return "primary complete"
    if any(q["complete"] for q in status["measurements"].values()):
        return "supplementary"
    return "partial" if status.get("fv_complete") else "unsupported"


def public_axis(axis, identities):
    if axis in AXES:
        return axis
    stem=axis.split("/",1)[0]
    aliases=identities.setdefault(stem,{})
    return stem+"/"+str(aliases.setdefault(axis,1+len(aliases)))


def report_changed(root):
    path=root/"changed.json"
    if not path.exists():
        return "",[]
    doc=gates.readpacket(path)
    if doc["manifest"]!=lock.sha(root/"manifest.json"):
        raise ValueError("changed-net results on different boards")
    data=[]
    for record in doc["records"]:
        item=record["item"]
        net_ids={}
        logical={k:item[k] for k in ("board","seed","arm","before_id","after_id")}
        for key,value in logical.items():
            if key!="seed" and value is not None:
                plan12.valid_label(value)
        rows=[]
        for k,direction in sorted(record.get("direction",{}).items()):
            for model in ("panel","coverage"):
                a=record["before"].get(k,{}).get(model)
                b=record["after"].get(k,{}).get(model)
                rows.append(dict(logical,status=record["status"],axis=public_axis(k,net_ids),
                                 direction=direction,model=model,
                                 before_F=a["median"] if a else None,after_F=b["median"] if b else None,
                                 before_min_F=a["low"] if a else None,before_max_F=a["high"] if a else None,
                                 after_min_F=b["low"] if b else None,after_max_F=b["high"] if b else None))
        data.extend(rows or [dict(logical,status=record["status"])])
    return "<p>See the <a href='changed.csv'>changed-conductor probes</a> for paired edits, including ungraded attempts. Each conductor is driven by a hypothetical one-volt step. A higher capacitance matters differently on quiet rails and pulsed nodes.</p>",data


def write(root, folder, dest):
    plan=gates.pin(folder)
    runs=gates.frozen(root,root/"audit.json")
    doc=gates.readpacket(root/"judgments.json")
    if doc["manifest"]!=lock.read(root/"manifest.json")["manifest_sha256"] or doc["fieldplan"]!=lock.digest(plan):
        raise ValueError("mismatched field report")
    dest.mkdir(parents=True,exist_ok=True)
    art=dest/"boards"
    art.mkdir(exist_ok=True)
    grouped=defaultdict(list)
    diagrams={}
    attempts=[]
    identities=defaultdict(dict)
    measurements=[]
    for (_,rec),u in zip(runs,doc["records"],strict=True):
        for k in ("arm","id","board"):
            plan12.valid_label(u[k])
        tag=(u["board"],u["seed"])
        if any(rec[k]!=u[k] for k in ("board","seed","job","arm","id","chosen")):
            raise ValueError("mismatched row")
        grouped[tag].append(u)
        drawing=u["artifact_sha"]
        if drawing not in diagrams:
            diagrams[drawing]=render12.draw(rec,root,art)
        common={k:u[k] for k in ("board","seed","arm","id","chosen","strict","artifact_sha")}
        attempts.append(dict(common,status=study(u),mechanical=u["mechanical"],
            submitted_human=u.get("submitted_human"),fill_delta=u["changed_fill"],edit=u["edit"],
            **{stage+"_"+k:v for stage in ("submitted","refill")for k,v in u[stage].items()}))
        for scope,q in u["measurements"].items():
            for kind in ("axes","extra","electric"):
                for axis,methods in sorted(q[kind].items()):
                    for method,vals in methods.items():
                        measurements.append(dict(common,scope=scope,kind=kind,
                           pitches_mm=" ".join(map(str,q["probe_mm"])),complete=q["complete"],
                           axis=public_axis(axis,identities[tag[0]]),method=method,**vals))
    changed_note,changed=report_changed(root)
    if changed:
        export_csv(dest/"changed.csv",changed)
    export_csv(dest/"attempts.csv",attempts)
    export_csv(dest/"ranges.csv",measurements)
    pairs=[]
    comparisons=defaultdict(list)
    for q in doc["comparisons"]:
        comparisons[q["board"],q["seed"]].append(q)
        if not q["selected"]:continue
        fixed={k:q[k] for k in ("board","seed","left","right","scope","full","outcome")}
        pair=[]
        for field in ("direction","observations","electric"):
            for key,sign in sorted(q[field].items()):
                name=public_axis(key,identities[q["board"]])
                pair.append(dict(fixed,group=field,axis=name,direction=sign))
        pairs.extend(pair or [fixed])
    export_csv(dest/"directions.csv",pairs)
    lock.write(dest/"pareto.json",dict(manifest=doc["manifest"],fieldplan=doc["fieldplan"],
                    images=diagrams,fronts=doc["pareto"],submitted=doc["coverage"]))
    text=["<!doctype html><html lang='en'><head><meta charset='utf-8'>"
          "<meta name='viewport' content='width=device-width,initial-scale=1'>"
          "<title>HaslamPCB · Matched board review</title><style>"+STYLE+"</style></head><body>"]
    add=text.append
    add("<header><small>HASLAMPCB &nbsp; / &nbsp; INDEPENDENT ASSAY</small>"
        "<h1>Layout choices and their trade-offs</h1>"
        "<p>Each comparison fixes circuit, stack, outline, seed, excitation and field raster. "
        "Primary numerical evidence and supplementary meshes are listed separately.</p></header>")
    add("<nav><a href='attempts.csv'>Submitted gates</a><a href='ranges.csv'>Measurement ranges</a>"
        "<a href='directions.csv'>Pair directions</a><a href='pareto.json'>Pareto and evidence</a></nav>")
    add(changed_note)
    add("<p>Counts cover submitted, selected artifacts. Consult the attempt ledger for unsubmitted starts, "
        "the original cost and the number of proposals tried. Human references repeat across seeds and keep "
        "their submitted copper. Separate refill and mechanical flags are recorded.</p>")
    add(table(["Arm","Selected","Unique files","Strict","FV","Primary","Supplement enabled","With human"],
         [[k,v["labels"],v["distinct"],v["strict"],v["fv"],v["full"]["nominal"],v["full"]["nominated"],v["full"]["paired"]]
          for k,v in doc["coverage"].items()]))
    add("<p>Orange marks front copper, cyan back, purple inner layers and gold front pads. Faint areas are filled zones. "
        "The first line of each table identifies its common support. Values are field medians. Hover for ranges. "
        "Copper figures reflect declared currents, with kinematic drive and receiver probes. Temperature rise assumes the declared "
        "heat sources and thermal boundaries. The electrical columns estimate charge per volt. Hardware temperatures and actual emissions remain unverified.</p>")
    add("<p>Paired arrows describe the first layout relative to the second. ↓ lower, ↑ higher, ~ overlapping, ↕ reversal, "
        "= equal, ≡ identical file and · missing. A layout remains in the reported set unless another eligible measured "
        "layout dominates it on all primary axes. An unresolved pair stays visible. Supplemental electrical and hot-spot indicators are separate diagnostics.</p>")
    add("<nav>"+"".join(f"<a href='#{k}-{s}'>{k} {s}</a>"for k,s in sorted(grouped))+"</nav>")
    for (name,seed),rows in sorted(grouped.items()):
        key=name+"-"+str(seed)
        geom=plan["footprint_support"][name]
        add(f'<article id="{key}"><small>{geom["footprints"]} parts · {geom.get("free","?")} free · '
            f'{geom["layers"]} layers · {geom.get("nets","?")} nets</small><h2>{name} · {seed}</h2>')
        for selected in (True,False):
            eligible=[r for r in rows if r["chosen"]==selected]
            if not eligible:continue
            if not selected:add("<details><summary>Other submitted drawings</summary>")
            add("<section>")
            for z in eligible:
                im=diagrams[z["artifact_sha"]]["filename"]
                label=z["arm"]+" / "+z["id"]
                add(f"<figure><figcaption><b>{label}</b> · {study(z)}</figcaption>"
                    f"<a href='boards/{im}'><img loading='lazy' src='boards/{im}' alt='{label}'></a></figure>")
            add("</section>")
            if not selected:add("</details>")
        instances=set()
        for scope in SCOPES:
            items=[v for v in rows if scope in v["measurements"] and (v["chosen"] or scope=="all")]
            if not items:continue
            marker=tuple((v["arm"],v["id"],tuple(v["measurements"][scope]["probe_mm"]))for v in items)
            if marker in instances:continue
            instances.add(marker)
            add("<details"+(" open"if scope!="all"else"")+"><summary>"+scope.capitalize()+" evidence</summary>")
            metrics=[]
            for z in items:
                q=z["measurements"][scope]
                d={**q["axes"],**q["extra"],**q["electric"]}
                label=z["arm"]+" / "+z["id"]
                metrics.append([label," / ".join(map(str,q["probe_mm"]))or "FV only"]+[display(d,k)for k in AXES])
            add(table(["Agent / choice","mm"]+[f"{m}<br>{unit}"for m,unit,_ in AXES.values()],metrics))
            front=doc["pareto"].get(key+"/"+scope)
            if front and front["artifacts"]:
                surviving=[z["arm"]+"/"+z["id"]for z in items if z["artifact_sha"]in front["surviving"]and z["arm"]!="human"]
                add(f'<p>{len(front["surviving"])} of {front["artifacts"]} distinct complete proposals remained. '+", ".join(surviving)+".</p>")
            matches=[q for q in comparisons[name,seed]if q["scope"]==scope and (q["selected"] or scope=="all")]
            if matches:
                opts=[]
                for q in matches:
                    dirs={**q["direction"],**q["observations"],**q["electric"]}
                    opts.append([q["left"]+" vs "+q["right"],q["outcome"]]+[
                        " ".join(SIGNS[v]for _,v in sorted(fields(dirs,k).items()))or "·" for k in AXES])
                add(table(["First vs second","Primary axes"]+[a[0]for a in AXES.values()],opts))
            add("</details>")
        add("</article>")
    add("</body></html>")
    (dest/"index.html").write_text("\n".join(text),encoding="utf-8")
