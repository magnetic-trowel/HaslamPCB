# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Held-out converter acceptance. Records failures and rejects substitutions."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import tempfile
from urllib.request import urlopen

HERE = Path(__file__).resolve().parent
MANIFEST = HERE.parents[2]/"bench/manifests/wide.jsonl"
PANEL = {
    "down1": "a6d083b937a0c8a986868b3d2016b6361ceb5cdf03cda1c5ebf334e6bef629f2",
    "down2": "70f852996d6f1b086688632b7bde5d8f13914dd5e0fbb7c66bd0781498529f99",
    "down3": "5c58ad16480f1b8cd4dfb5aa4c4a0762dcdacaad69ff484da64e4d8f60af7f34",
    "down4": "b82521b3bb0ab769cd442775d4c771e4655899b7a982507bf92b9d4d9adf2480",
    "up1": "5031e0e879584d2a409d21bbfe02219ddd35d15d65a061d6f2b7e656fa577c08",
    "up2": "3aef0b3e95fce39e3e886d13f6fdd6b87b31b621738bec9835f38e9d72fa7889",
    "up3": "2900a867d944209f04b191fd44053606830f3afc093b2da46375130d802e41f0",
    "up4": "48a3ecc56ed2f6d32f594492edda4f18ff1538352fc88bfae36c88ddb670daff",
    "solar1": "53ee8724136ca06496413f40133809c0b8136bdcf65beed3650c75d71220041d",
    "solar2": "dd5163ee9ceebdf03ae41e1f72172bac4c6992fee6f456c6620f9b0162f44664",
    "motor": "eb47b27d84190dde0b715277fd36adea6be54dde721f20a81ec6cddfcacbf37b",
    "linear": "848576c49949e301ca0cc9a140936d80871592daa36c3d6dba0d7feb6d1c6135",
}
SCHEMATICS = {
    "boost1":"15906565f9c02d073802901fb4edf4fd479dc0edf7d8ed5faa10d6561ee21b01",
    "boost2":"4fa563a3539d2d0bfcb613154f1e241a86d39f3fe55a575403c64f6fe14c0e1c",
    "boost3":"b54d5ee1167a3a5d2e150195f86bdfdb4bd1b7c9860c95e78c7cc651d425b8bd",
    "buck1":"dd43ccb3bc645034fe048ca12c293e7c5e7686cba6e553971f6bcb90ca871108",
    "buck2":"1c9465895a9849cae52900ab8d71c5024fdc1665b9230bcf29796de1208f5358",
    "buck3":"1fe43e4e04a7e0456068d57a1d06fa01ec8b047ad9915a19c918458419aff4a3",
    "charge1":"fd2948f9fe612d44f4f87bf70cce9e0dbcab6278b659433eb52c10889b52f15d",
    "charge2":"e696a10442f16da64d3c2093e39001e43415458514f9573a07d771de682cc348",
    "control1":"0fe3c502b2698e608842968feaa41de1618ffc7637335b99ff0a1ee5a614e572",
    "drive1":"63baf2977088fa1ad910a03c748922e2bfe14e761c580650db4f43c12ab424ea",
    "supply1":"d52dfbdd4a8b8f023d9fed707413d8c20219220c7ca08fb944246421bfaa0c47",
    "supply2":"4811a9c230f11a55009c064da309a56f233093e10cdbcabf6a8d91fb157b707d",
    "down1": "0a7d1265befc01e7acf65db74f32e9b44d79f424794c850a8e503bc7a4df3f6d",
    "down3": "c0b7e6e9afe369d0b33f268e00530f9facfe2404e259e7efc6aa4706e9e619cc",
    "down4": "7060032fd5cdb173f68f8927b1d4508cdd70e3a86e8027b5e7a3de944f61dde3",
    "linear": "1c03c696386f0a8f674c9fd311b5b53b37bc4151f102ce7c38f51c46ec100106",
    "motor": "a8fbfe0567e87ef813870700503a5daffa3c9f2b1ed3a0461d6e1942c95c63db",
    "solar1": "3e95bee96ff829d7a94d94163f9c7d7f9d1fc4d7ce3156e0840befe4d6988a40",
    "solar2": "64724c8a39459ddccb6acab530ed83bf0d7d53a6dfa823dabbeb3aebed7d15fd",
    "up1": "19c661e4c4ce7201ee514b66156b839f822dee4bf53d57caea4af875a3c80185",
    "up2": "f556bd4df8bef8ca8a0e5065c939076649ed7937e79b74d5eabe65e3954ce73e",
    "up3": "6b3c61537cd1bdc285467405b119ca43dc540d0a7d3be1278b7e1c74af40fe34",
    "up4": "734772e616849e5dae44051f5dba5c8424d4d09529250bcc7bf25ca33e3a6748",
}
HOSTS = ("down2","up3")
SEED = 2713
FOLLOWUP = {
    "buck1":"3523a897b9278e8527dbab25d62bab4783d457c19c0fe15a6da4173a89e4e47d",
    "buck2":"293c7956832c51b16caf4332b30492fb65e3e0528d89b750961079346a16a26b",
    "buck3":"15bed98f2f547233cb0ff6c709add3d1ea15fb67b9526ecae2729b0957bb462f",
    "boost1":"5301df7403d205203cabc2437c9c308d4724d291c4269f5344fdedf097567898",
    "boost2":"c196b5b0c3a2a543644724cfb10de8592b588cadd00703ee36b9e536d98ae9c2",
    "boost3":"cddd7a7bce04fa5c2c4071cb73222a329f488badcf5d0822b0529d469d8f3872",
    "charge1":"10e1a738ae31b5533e3131e0154413fe48162ba70808eabac3a17bd6f7aa107f",
    "charge2":"9c37b46d869a7b09beac201b5e0b5dec06f912ed6b7759392a8950ef7181821a",
    "drive1":"be07566e8bed9649ee80c690d2e600590687810b8a333ffe300a79cb06824901",
    "control1":"26be4b29bf6efc46d2f945e63ce0b015be7ea81e255a215598fe67aaa75b8dcf",
    "supply1":"9e9b59cf7379a7fecdb1c0b5ab121aab3cfcfe7b49267894671eb197b8ae96fd",
    "supply2":"cba763734ebbba5ca7f4a25dccfda0e19a92272650ba767e880e4c0e0cb14d94",
}
FOLLOWUP_HOSTS=("buck1","boost1","buck3","boost3")


def board_pin(key):
    return PANEL[key] if key in PANEL else FOLLOWUP[key]


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def reserve(followup=False):
    old = {r["id"] for r in json.loads((HERE/"boards19n4.json").read_text()).values()}
    rows = list(map(json.loads,MANIFEST.read_text(encoding="utf8").splitlines()))
    previous = [r for r in rows if r["id"] in old]
    if len(previous)!=len(old):
        raise ValueError("missing prior controls")
    repos = {r["repo"].lower() for r in previous}
    result = {}
    if PANEL.keys() & FOLLOWUP.keys():
        raise ValueError("duplicate panel key")
    for key,h in (PANEL | FOLLOWUP if followup else PANEL).items():
        row, = [r for r in rows if r["pcb_sha256"]==h]
        if row["repo"].lower() in repos or h in {p["pcb_sha256"] for p in previous}:
            raise ValueError("duplicate or previously used project")
        repos.add(row["repo"].lower())
        if not followup or key in FOLLOWUP:
            result[key] = row
    return result


def save(path, data):
    path.write_text(json.dumps(data,indent=2,allow_nan=False)+"\n",encoding="utf8")


def sources(root,key,row,fetch=False):
    folder = root/key/"source"
    folder.mkdir(parents=True,exist_ok=True)
    file = folder/(key+".kicad_pcb")
    sch = file.with_suffix(".kicad_sch")
    record = folder/"inputs.json"
    for path,kind in ((file,"pcb"),(sch,"sch")):
        if not path.exists() and fetch:
            import sys
            sys.path.insert(0,str(MANIFEST.parents[1]/"src"))
            try:
                from haslambench.fetch import _raw_url
            finally:
                sys.path.pop(0)
            url=_raw_url(row["repo"],row["commit"],row[kind+"_path"])
            if not url:
                raise ValueError("unexpected source")
            with urlopen(url,timeout=45) as response:
                data=response.read()
            if kind=="pcb" and sha256(data).hexdigest()!=board_pin(key):
                raise ValueError("unexpected board")
            path.write_bytes(data)
    pins=dict(board=digest(file),schematic=digest(sch),commit=row["commit"],manifest=digest(MANIFEST))
    if key in SCHEMATICS and pins["schematic"]!=SCHEMATICS[key]:
        raise ValueError("unexpected schematic")
    if pins["board"]!=board_pin(key) or (record.exists() and json.loads(record.read_text())!=pins):
        raise ValueError("changed inputs")
    if not record.exists():
        if not fetch:
            raise ValueError("missing input receipt")
        save(record,pins)
    return file



def import_eagle(file):
    """Keep the upstream source and its digest, pin a separate conversion once."""
    import shutil
    import sys
    import tempfile
    from haslam.board import eagle
    base=file.parent.parent/"imported"
    board=base/file.name
    sch=file.with_suffix(".kicad_sch")
    pins=eagle.source_pins(file,sch)
    if not base.exists():
        sys.path.insert(0,str(MANIFEST.parents[1]/"src"))
        try:
            from haslambench.fetch import _import_board
        finally:
            sys.path.pop(0)
        with tempfile.TemporaryDirectory(dir=base.parent) as tmp:
            folder=Path(tmp)/"converted"
            folder.mkdir()
            raw=Path(tmp)/(file.stem+".brd")
            shutil.copyfile(file,raw)
            converted=_import_board(raw,"auto",folder)
            converted.write_text(eagle.annotate(converted.read_text(),pins))
            save(folder/"conversion.json",dict(board=digest(file),schematic=digest(sch),
                 imported=digest(converted),pins=len(pins),links=eagle.reference(pins)))
            folder.rename(base)
    ref=json.loads((base/"conversion.json").read_text())
    if (ref["board"]!=digest(file) or ref["schematic"]!=digest(sch)
            or ref["imported"]!=digest(board) or ref["pins"]!=len(pins)
            or ref["links"]!=[list(link) for link in eagle.reference(pins)]):
        raise ValueError("changed EAGLE conversion")
    return board


def stripped(file,folder):
    from haslam.stage import mechanics
    path=folder/"cold"/file.name
    anchors=mechanics.prepare(file,path)
    save(path.parent/"anchors.json",sorted(anchors))
    return path


def memory():
    # WSL host shares its memory with other acceptance campaigns.
    path=Path("/proc/meminfo")
    if path.exists():
        available, = [int(s.split()[1]) for s in path.read_text().splitlines() if s.startswith("MemAvailable:")]
        if available<3*1024**2:
            raise MemoryError("less than 3 GiB available")


def host(file,folder):
    import os
    import subprocess
    from haslam.physics.width_check import netlist_with_estimates
    memory()
    folder.mkdir(parents=True,exist_ok=False)
    path=stripped(file,folder)
    save(path.parent/"netlist.json",netlist_with_estimates(str(path),None))
    scripts=HERE.parent/"llm-design/synth/scripts"
    out=folder/"layout"
    env=dict(os.environ,HASLAM_LAYOUT_FREEZE="1",HASLAM_LAYOUT_PARALLEL="2",HASLAM_TIME="300",HASLAM_EVAL="0",HASLAM_REVIEW="0")
    cmd=["bash",scripts/"layout.sh",path,out,str(SEED)]
    if Path("/usr/bin/time").is_file():
        cmd=["/usr/bin/time","-v","-o",folder/"resources.txt",*cmd]
    with (folder/"layout.log").open("w") as log:
        result=subprocess.run(cmd,env=env,
                              stdout=log,stderr=subprocess.STDOUT)
    save(folder/"launch.json",dict(seed=SEED,work=300,exit=result.returncode,input=digest(path)))
    result.check_returncode()

def reference(path):
    """Read KiCad symbol pins and raw pad nets without recognizer roles or board transforms."""
    if path.parent.name=="imported":
        return json.loads((path.parent/"conversion.json").read_text())
    from haslam.board.sexpr import parse,kids,first,value
    import re
    sch=parse(path.with_suffix(".kicad_sch").read_text(encoding="utf-8-sig"))
    pcb=parse(path.read_text(encoding="utf-8-sig"))
    lib={s[1]:s for s in kids(first(sch,"lib_symbols"),"symbol")}
    parts={}
    for f in kids(pcb,"footprint"):
        props={p[1].title():p[2] for p in kids(f,"fp_text")}
        props.update({p[1]:p[2] for p in kids(f,"property")})
        pads={p[1]:first(p,"net")[-1] for p in kids(f,"pad") if first(p,"net")}
        ref=props.get("Reference")
        if not ref or not re.fullmatch(r"(?:U|IC|L|Q)\d+",ref):
            continue
        if ref in parts:
            raise ValueError("missing or duplicate reference")
        parts[ref]=(props.get("Value"),pads)
    links=set()
    controllers={}
    for symbol in kids(sch,"symbol"):
        props={p[1]:p[2] for p in kids(symbol,"property")}
        ref=props.get("Reference","")
        if not re.fullmatch(r"(?:U|IC|L|Q)\d+",ref):
            continue
        # Whitespace between a numerical winding value and H is immaterial.
        def normalized(v):
            return re.sub(r"(?<=\d)\s+(?=[pnumµ]?H$)","",v) if ref.startswith("L") else v
        if ref not in parts or normalized(parts[ref][0])!=normalized(props["Value"]):
            raise ValueError("schematic and board differ on "+ref)
        pins={}
        for unit in kids(lib[value(symbol,"lib_id")],"symbol"):
            for pin in kids(unit,"pin"):
                num=value(pin,"number")
                net=parts[ref][1].get(num)
                name=value(pin,"name")
                pins[num]=[name,net]
                if net and re.fullmatch(r"(?:SW|SWC|SWE|LX|OUT|L_HV|PH|SWITCH|SW_NODE)\d*",name,re.I):
                    for other,(_,pads) in parts.items():
                        if re.fullmatch(r"L\d+",other) and net in pads.values():
                            links.add((ref,other,net))
        controllers[ref]=dict(value=props["Value"],pins=pins)
    return dict(components=controllers,links=sorted(links))


def inspect(file,folder):
    from haslam.stage import dispatch
    from haslam.route import drc
    from collections import Counter
    memory()
    folder.mkdir(parents=True)
    row=dict(input=digest(file),verified_delivery=False)
    try:
        ref=reference(file)
        save(folder/"reference.json",ref)
        row["links"]=ref["links"]
    except Exception as exc:
        row["reference_error"]=type(exc).__name__+" "+str(exc)[:80]
    try:
        check=drc.run(str(file),str(folder/"source.drc.json"),cache=False)
        row.update(opens=len(check["unconnected_items"]),
                   errors=Counter(v["type"] for v in check["violations"] if v["severity"]=="error"))
    except Exception as exc:
        row["drc_error"]=type(exc).__name__
    save(folder/"row.json",row)
    path=stripped(file,folder)
    report=dispatch.prepare(path,folder,dict(schema=dispatch.SCHEMA,trials=8))
    save(folder/"dispatch.json",report)
    row.update(audit=audit(path,report,row.get("links")))
    save(folder/"row.json",row)
    return row


def audit(path,report,links):
    if report["input_sha256"]!=digest(path):
        raise ValueError("wrong dispatch input")
    detected=[]
    emitted=[]
    issues=[]
    for cell in report["cells"]:
        roles,nets=cell["roles"],cell["nets"]
        if cell["reason"]:
            issues.append(cell["reason"])
        if cell["topology"] not in ("buck","boost","buck_boost_4switch","floating_buck"):
            continue
        for controller in roles.get("controller",[]):
            for winding in roles.get("inductor",[]):
                detected.append((controller,winding,nets.get("sw")))
                if cell["topology"]=="buck_boost_4switch":
                    detected.append((controller,winding,nets.get("sw_out")))
        for item in cell.get("offers",[]):
            artifact=Path(report["offers"])/item["file"]
            if digest(artifact)!=item["sha256"]:
                raise ValueError("changed module offer")
            module=json.loads(artifact.read_text())
            src=module["source"]
            if src["cell"]!=cell["cell"] or src["anchor"] not in roles["controller"]:
                raise ValueError("wrong cell")
            if (not (module.get("tracks") or module.get("copper")) or
                    not set(roles.get("inductor",[])) & {s["ref"] for s in module.get("slots",[])}):
                raise ValueError("missing switching copper or winding")
            emitted.append(item["file"])
    return dict(detected=detected,offers=len(emitted),issues=issues,
                matched_exposed_pairs=(bool(links) and pair_counts(links)==pair_counts(detected)))


def pair_counts(rows):
    from collections import Counter
    return Counter(map(tuple,rows))



def regression(file,folder):
    """Read cold artifacts again. A lost recognized pair or all offers is a regression."""
    from haslam.board.kicad_file import load
    from haslam.stage import mechanics
    key=file.stem
    cold=folder/"cold"/file.name
    board,blank=load(file),load(cold)
    anchors=mechanics.anchor_parts(board,mechanics.interfaces(board))
    if (blank.tracks or blank.vias or blank.zones or
        not anchors.keys()<=mechanics.anchor_parts(blank).keys() or
        mechanics.inspect(blank,anchors)["moved"]):
        raise ValueError("routing or interface reset failed")
    report=json.loads((folder/"dispatch.json").read_text())
    ref=reference(file)
    result=audit(cold,report,ref["links"])
    result.update(anchors=len(anchors),uuid_locks=sum(k.startswith("@uuid:") for k in anchors))
    if file.parent.name=="imported" and ref["links"]:
        if not result["matched_exposed_pairs"]:
            raise ValueError("import lost an exposed switch pair")
        if not result["offers"]:
            raise ValueError("import has no routed specialist offer")
    if key in ("down1","down3","down4","up1","up3","up4","solar2") and not result["matched_exposed_pairs"]:
        raise ValueError("lost converter detection")
    if key in ("down1","down3","down4","up1","up3","up4","solar2") and not result["offers"]:
        raise ValueError("lost specialist route")
    if key=="linear" and report["cells"]:
        raise ValueError("linear circuit classified as switching")
    if key=="motor" and not any(c["topology"]=="half_bridge" for c in report["cells"]):
        raise ValueError("lost bridge identification")
    return result

def application_gates(run):
    # A geometry-only run can never establish readiness for an application.
    gates=dict(intent_scored=False,release_ready=False)
    for name in ("width","tombstone"):
        path=run/"eval"/(name+".json")
        if not path.exists():
            gates[name]="missing"
            continue
        data=json.loads(path.read_text())
        if name=="width":
            gates[name]=dict(failed=data["fail"],warned=data["warn"],plan_error=data.get("plan_error"),
                             unresolved_inputs=data.get("unresolved_inputs"),
                             returns={k:{field:r.get(field) for field in
                                         ("i_max","i_max_src","ground_injections","ground_rails","confidence")}
                                      for k,r in data["nets"].items() if r.get("ground_injections")},
                             reasons={k:data["nets"][k].get("physics_fail") for k in data["fail"]},
                             warning_details={k:{field:data["nets"][k].get(field) for field in
                                         ("confidence","i_max","physics_fail","hot_rise_c","rise_limit_c",
                                          "j_a_mm2","j_limit_a_mm2")} for k in data["warn"]})
        else:
            gates[name]=[w["ref"] for w in data["warnings"]]
    return gates


def drc_comparison(before,after):
    """Attribute errors to matching objects and rules. Never waive a matched error."""
    def errors(report):
        return [v for v in report["violations"] if v["severity"]=="error"]
    def signature(v):
        ids=[i.get("uuid") for i in v["items"]]
        if not ids or not all(ids):
            return None
        return v["type"],v["description"],tuple(sorted(ids))
    def summarize(report):
        return dict(errors=Counter(v["type"] for v in errors(report)),
                    opens=report.get("unconnected_count",len(report["unconnected_items"])))
    available=Counter(signature(v) for v in errors(before))
    prior,new=Counter(),Counter()
    for v in errors(after):
        key=signature(v)
        if key and available[key]:
            prior[v["type"]]+=1
            available[key]-=1
        else:
            new[v["type"]]+=1
    return dict(human=summarize(before),host=summarize(after),also_on_source=prior,unmatched=new)


def resources(path):
    """Extract timing without copying command paths or environment from GNU time."""
    if not path.is_file():
        return None
    fields={k:v for line in path.read_text().splitlines() if ": " in line
            for k,v in [line.strip().split(": ",1)]}
    seconds=0.
    for part in next(v for k,v in fields.items() if k.startswith("Elapsed (wall clock)")).split(":"):
        seconds=60*seconds+float(part)
    return dict(wall_s=seconds,cpu_s=round(sum(float(fields[k+" time (seconds)"])
                                             for k in ("User","System")),2),
                peak_process_kib=int(fields["Maximum resident set size (kbytes)"]))


def edge_changes(source,host):
    """Flag changed poses on the original outline independently of inferred locks."""
    import shapely as sh
    boundary=sh.union_all(source.outline).boundary
    def pose(f):
        return (round(f.x,6),round(f.y,6),round(f.rot%360,6),f.side)
    available=Counter((f.ref,f.lib_id,pose(f)) for f in host.footprints)
    changes=[]
    for f in source.footprints:
        if not f.pads or boundary.distance(sh.Point(f.x,f.y))>1e-6:
            continue
        key=(f.ref,f.lib_id,pose(f))
        if available[key]:
            available[key]-=1
        else:
            changes.append(dict(ref=f.ref,original=pose(f),
                                delivered=[pose(g) for g in host.footprints
                                           if (g.ref,g.lib_id)==key[:2]]))
    return changes


def via_pad_review(board):
    """Outer layer copper overlaps, independent of router permissions or net equality.

    Count each via once at its most intrusive overlap. Keep per-pad and
    per-side details for review. Coincident copper is not by itself a DRC
    error and the board geometry cannot establish assembly approval.
    """
    import shapely as sh
    from shapely import affinity
    from haslam.place.legalize import pad_shape
    pads=[]
    unknown=[]
    for f in board.footprints:
        for p in f.pads:
            if p.kind=="np_thru_hole":
                continue
            if not p.layers:
                unknown.append(f"{f.ref}.{p.number}: missing pad layers")
                continue
            for layer in ("F.Cu","B.Cu"):
                if not set(p.layers).intersection({layer,"*.Cu","F&B.Cu"}):
                    continue
                geom=pad_shape(p,layer)
                if geom.is_empty:
                    unknown.append(f"{f.ref}.{p.number}: missing copper on {layer}")
                    continue
                if f.side=="B":
                    geom=affinity.scale(geom,1,-1,origin=(0,0))
                geom=affinity.translate(affinity.rotate(geom,-f.rot,origin=(0,0)),f.x,f.y)
                pads.append((layer,f.ref,p,geom))
    tree=sh.STRtree([p[-1] for p in pads])
    severity=("center","drill_only","annulus_only")
    counts=dict.fromkeys(severity,0)
    findings=[]
    for index,v in enumerate(board.vias):
        if not v.size or not v.drill or not v.size>v.drill>0:
            unknown.append(f"via {index}: invalid diameter or drill")
            continue
        if v.type!="through" and not v.layers:
            unknown.append(f"via {index}: missing span")
            continue
        point=sh.Point(v.x,v.y)
        overlaps=[]
        for i in sorted(tree.query(point,predicate="dwithin",distance=v.size/2)):
            layer,ref,p,g=pads[i]
            if v.type!="through" and layer not in v.layers:
                continue
            d=g.distance(point)
            if d>=v.size/2-1e-9:
                continue  # tangency has zero overlap area
            hit="center" if g.covers(point) else "drill_only" if d<v.drill/2-1e-9 else "annulus_only"
            gap=(-g.boundary.distance(point) if hit=="center" else d)-v.drill/2
            overlaps.append(dict(ref=ref,pad=p.number,pad_kind=p.kind,layer=layer,overlap=hit,
                                 pad_net=p.net,drill_edge_gap_mm=round(gap,6)))
        if overlaps:
            worst=min((r["overlap"] for r in overlaps),key=severity.index)
            counts[worst]+=1
            findings.append(dict(index=index,xy_mm=[v.x,v.y],net=v.net,diameter_mm=v.size,
                                 drill_mm=v.drill,worst=worst,contacts=overlaps))
    return dict(counts=counts,findings=findings,unknown=unknown,
                scope="Outer pad copper envelopes. Mask openings, via filling, tenting and assembly approval unknown.")


def diagnose(folder):
    """Read-only matched-rule DRC and geometry checks, without a new layout or field solve."""
    from compare19n6 import geometry
    from haslam.board.kicad_file import load
    from haslam.route import drc
    from haslam.stage import mechanics
    import math
    import shutil
    case=folder.parent
    key=case.name
    record=reserve(key in FOLLOWUP)[key]
    raw=case/"source"/(key+".kicad_pcb")
    if not raw.is_file():
        raise ValueError("missing source")
    file=sources(case.parent,key,record)
    if record["pcb_path"].lower().endswith(".brd"):
        if not (case/"imported/conversion.json").is_file():
            raise ValueError("missing conversion")
        file=import_eagle(file)
    run=folder/"layout"
    final=run/file.name
    cold=folder/"cold"/file.name
    launch=json.loads((folder/"launch.json").read_text())
    receipt=json.loads((run/"eval/modules.json").read_text())
    if not receipt.get("output_sha256"):
        raise ValueError("no post-layout audit binding, cannot attribute the board to this attempt")
    if (launch["seed"]!=SEED or launch["input"]!=digest(cold)
            or receipt["output_sha256"]!=digest(final) or digest(final)==digest(file)):
        raise ValueError("changed layout or launch")
    source=load(file)
    anchors=mechanics.interfaces(source)
    row=dict(source=digest(file),output=digest(final),exit=launch["exit"],
             resources=resources(folder/"resources.txt"),application=application_gates(run),
             audit=audit(cold,receipt,reference(file)["links"]),
             reported_used=[c["cell"] for c in receipt["cells"] if c.get("used")])
    reports=[]
    with tempfile.TemporaryDirectory() as tmp:
        for name,path in (("human",file),("host",final)):
            b=load(path)
            if name=="host":
                row["edge_pose_review"]=edge_changes(source,b)
            row[name]=dict(geometry(source,b,anchors),vias=len(b.vias),via_pad_review=via_pad_review(b),
                           mm=sum(math.dist(t.start,t.end) for t in b.tracks))
            copy=Path(tmp)/name/file.name
            copy.parent.mkdir()
            shutil.copyfile(path,copy)
            for suffix in (".kicad_pro",".kicad_dru"):
                if final.with_suffix(suffix).is_file():
                    shutil.copyfile(final.with_suffix(suffix),copy.with_suffix(suffix))
            reports.append(drc.run(str(copy),str(copy.with_suffix(".json")),cache=False))
    row["drc"]=drc_comparison(*reports)
    if row["source"]!=digest(file) or row["output"]!=digest(final):
        raise ValueError("changed board during verification")
    return row


def replay(file,folder):
    """Reopen delivered bytes and run independent geometry and refilled field checks."""
    from compare19n6 import verify,comparison
    from haslam.stage import mechanics,production
    from haslam.board.kicad_file import load
    memory()
    run=folder/"layout"
    path=folder/"cold"/file.name
    final=run/file.name
    launch=json.loads((folder/"launch.json").read_text())
    if launch["seed"]!=SEED or launch["input"]!=digest(path):
        raise ValueError("changed layout launch")
    if digest(final)==digest(file):
        raise ValueError("source board returned as answer")
    replay=Path(tempfile.mkdtemp(prefix="replay-",dir=folder))
    pin=reference(file)["imported"] if file.parent.name=="imported" else board_pin(file.stem)
    if digest(file)!=pin:
        raise ValueError("changed source board")
    row=dict(output=digest(final),source_sha256=pin,exit=launch["exit"],application=application_gates(run))
    receipt=json.loads((run/"eval/modules.json").read_text())
    row.update(audit=audit(path,receipt,reference(file)["links"]))
    try:
        report,selected=production.verified(path,run)
        row["selected"]=selected
        row["retained"]={c["cell"]:c["geometry"]["retained_counts"] for c in report["cells"] if c.get("used")}
    except ValueError as exc:
        row["binding_error"]=str(exc)
    save(replay/"row.json",row)
    source=load(file)
    row["edge_pose_review"]=edge_changes(source,load(final))
    anchors=mechanics.interfaces(source)
    results=[]
    for name,board in (("host",final),("human",file)):
        memory()
        result=verify(source,board,anchors,replay/(name+".json"))
        results.append(result)
        row[name]={k:result[k] for k in ("same","feasible_2d","opens","errors","vias","mm","verified","clean")}
        if row["output"]!=digest(final) or digest(file)!=row["source_sha256"]:
            raise ValueError("changed board during verification")
        save(replay/"row.json",row)
    row["resources"]=resources(folder/"resources.txt")
    row["drc"]=drc_comparison(*(json.loads((replay/(name+".drc.json")).read_text())
                                for name in ("human","host")))
    if all(r["clean"] for r in results) and not row["edge_pose_review"]:
        row["comparison"]=comparison(*results)
    else:
        row["comparison"]=None
    save(replay/"row.json",row)
    return row

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    parser.add_argument("--fetch",action="store_true")
    parser.add_argument("--followup",action="store_true")
    parser.add_argument("--eagle-only",action="store_true",help="retry the XML imports without repeating native cases")
    options=parser.add_mutually_exclusive_group()
    for action in ("host","inspect","regression","replay","diagnose"):
        options.add_argument("--"+action,action="store_true")
    parser.add_argument("--run",type=int,default=1)
    args=parser.parse_args()
    if args.diagnose:
        print(json.dumps(diagnose(args.root.resolve()),indent=2,allow_nan=False))
        return 0  # diagnosis completed, not application acceptance
    panel=reserve(args.followup)
    failures=0
    for key,row in panel.items():
        eagle=row["pcb_path"].lower().endswith(".brd")
        if args.eagle_only and not eagle:
            continue
        if (args.host or args.replay) and key not in (FOLLOWUP_HOSTS if args.followup else HOSTS):
            continue
        try:
            file=sources(args.root.resolve(),key,row,args.fetch)
            if eagle and (args.inspect or args.regression or args.host or args.replay):
                file=import_eagle(file)
            if args.inspect:
                print(key,inspect(file,file.parents[1]/f"probe{args.run}"),flush=True)
            if args.regression:
                print(key,regression(file,file.parents[1]/f"probe{args.run}"),flush=True)
            if args.replay:
                print(key,replay(file,file.parents[1]/f"run{args.run}"),flush=True)
            if args.host:
                host(file,file.parents[1]/f"run{args.run}")
            print(key,"recorded",flush=True)
        except Exception as e:
            failures+=1
            print(key,type(e).__name__,str(e)[:100] if isinstance(e,ValueError) else "",flush=True)
    return int(failures>0)


if __name__=="__main__":
    raise SystemExit(main())
