# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Cold verification of field-guided descendants against frozen M19n.12 and .13."""
import json
from pathlib import Path
from haslam.stage import population, polygon, routed_feedback, dispatch, convergence


def read(p):
    return json.loads(p.read_text())


def validate(root,base,out):
    from compare19n6 import verify,load,fills_of
    from verify19n5 import inspect_geometry
    from shutil import copyfile
    anchors={f.ref for f in load(root/"in.kicad_pcb").footprints if f.pads and f.locked}
    human=load(base/"human.kicad_pcb")
    power={n for c in dispatch.recognize(human) for n in c["nets"].values()}
    for member in sorted(root.glob("*/fitness.json")):
        row=read(member)
        k=row["tag"]
        if k!="generation" and not row.get("field_parent"):
            continue
        print(k,row.get("retained"),row.get("opens"),row.get("errors"),flush=True)
        population.save(out/(k+".fitness.json"),row)
        if row.get("errors") or not row.get("axes") or not row.get("retained") or row.get("opens"):
            continue
        src=member.parent/"out.kicad_pcb"
        assert dispatch.digest(src)==row["output"]
        p=out/(k+".kicad_pcb")
        copyfile(src,p)
        witness=[inspect_geometry(read(f),p) for f in (member.parent/"offers").glob("*.module.json")]
        assert len(witness)==len(row["selected"])
        print("witness",str(witness)[:150],flush=True)
        b=load(p)
        samples=[]
        for h in (.32,.24):
            dest=out/f"{k}.{h}.audit.json"
            r=verify(human,p,anchors,dest,h)
            if not r["clean"]:
                print("ineligible",r["errors"],r["overlaps"],flush=True)
                break
            axes=population.objectives(dict(cells=r["loops"],observations=r["observations"]))
            samples.append(dict(axes,**routed_feedback.signals(b,power)))
        if len(samples)<2:
            continue
        fills=fills_of(p)
        cold=polygon.extract(b,fills,1.,adaptive=True)
        population.save(out/(k+".cold.json"),cold)
        levels=[cold["coarse"]]
        for h in convergence.SPANS[1:]:
            levels.append(polygon.extract(b,fills,h))
            print(k,h,next(iter(levels[-1]["rows"].values()))["risk_V"],flush=True)
        population.save(out/(k+".verified.json"),dict(samples=samples,levels=levels,
                        witness=witness,interval=convergence.interval(levels)))


def replay(root,base,reference,out):
    """Re-extract parents and legal children without using prior fitness values."""
    from compare19n6 import load,fills_of
    from haslam.stage import susceptibility as su,robust_return,field_search
    from haslam.physics.peec import NearCache
    from haslam.route import arcs
    import shapely as sh
    out.mkdir(exist_ok=True,parents=True)
    validate(root,base,out)
    previous=read(base/"rank.json")
    cache=NearCache()
    keys=[previous["balanced"],previous["quiet"]]
    files=[base/(k+".kicad_pcb") for k in dict.fromkeys(keys)]
    files.extend(out/p.name.replace(".verified.json",".kicad_pcb") for p in sorted(out.glob("*.verified.json")))
    for path in files:
        b=load(path)
        fills=fills_of(path)
        f=polygon.extract(b,fills,1.,adaptive=True,cache=cache)
        field_search.metric(f)
        population.save(out/(path.stem+".incremental.json"),f)
        if path.parent==out:
            levels=[su.extract(b,fills,h) for h in (.56,.4,.3)]
            population.save(path.with_suffix(".stress.json"),dict(upper=robust_return.upper(levels),levels=levels))
        for layer in b.stackup.copper:
            gs=[g for planes in fills.values() for g in planes.get(layer,[])]
            for t in b.tracks:
                if t.layer==layer:
                    coords=arcs.arc_coords(*arcs.sme_to_csa(t.start,t.mid,t.end)) if t.mid else [t.start,t.end]
                    gs.append(sh.LineString(coords).buffer(t.width/2))
            gs.extend(sh.Point(v.x,v.y).buffer(v.size/2) for v in b.vias)
            (out/(path.stem+layer+".wkb")).write_bytes(sh.to_wkb(sh.union_all(gs,grid_size=1e-6)))
    return report(base,reference,out)

def report(base,reference,out):
    """Check historical and expanded archives using separate all-pairs code."""
    from haslam.stage import promotion
    import numpy as np
    hist=read(base/"final.json")
    rank=read(base/"rank.json")
    boxes=dict(hist["bounds"])
    vectors={k:v[-1] for k,v in hist["samples"].items()}
    rows={}
    screens={}
    levels={}
    def peak(x):
        return max(v["risk_V"] for v in x["rows"].values())
    for k in sorted({rank["quiet"],rank["balanced"]}):
        levels[k]=[read(reference/f"{k}.{h}.json") for h in convergence.SPANS]
        screens[k]=rank["scores"][k]["fundamental_V"]
    for file in sorted(out.glob("*.verified.json")):
        k=file.name[:-len(".verified.json")]
        data=read(file)
        boxes[k]=promotion.box(data["samples"])
        vectors[k]=data["samples"][-1]
        levels[k]=data["levels"]
        screens[k]=read(out/f"{k}.stress.json")["upper"]
    for k,runs in levels.items():
        cached=out/f"{k}.incremental.json"
        inc=read(cached) if cached.exists() else read(out/f"{k}.field.json")["field"]
        old=out/f"{k}.cold.json"
        cold=read(old) if old.exists() else runs[0]
        diff=[]
        for a,b in [(inc["coarse"],runs[0])]+([(inc,cold)] if old.exists() else []):
            assert a["rows"].keys()==b["rows"].keys()
            for key,v in a["rows"].items():
                w=b["rows"][key]
                for name in ("z","electric","risk_V"):
                    diff.append(float(np.linalg.norm(np.subtract(v[name],w[name]))/
                                      max(1e-20,np.linalg.norm(w[name]))))
                assert v["C"].keys()==w["C"].keys()
                diff.append(max(abs(v["C"][n]-w["C"][n]) for n in v["C"])/max(w["C"].values()))
        values=[peak(r) for r in runs]
        rows[k]=dict(series_uV=[v*1e6 for v in values],local_uV=peak(inc)*1e6,
            error_percent=100*abs(peak(inc)/values[-1]-1),last_percent=100*abs(values[-2]/values[-1]-1),
            reuse=inc["coarse"]["reused"],pairs=inc["coarse"]["pairs"],local_reuse=inc["reused"],
            local_pairs=inc["pairs"],max_cache_error=max(diff),seconds=inc["seconds"],
            metrics=vectors[k],held_out=convergence.interval(runs)["held_out"])
    def front(matrix):
        return sorted(k for k,v in matrix.items() if not any(
            all(w[t][1]<=v[t][0] for t in v) and any(w[t][1]<v[t][0] for t in v)
            for w in matrix.values()))
    axes=list(next(iter(boxes.values())))
    assert all(set(v)==set(axes) for v in [*boxes.values(),*vectors.values()])
    before=front(hist["bounds"])
    assert before==sorted(hist["front"])
    after=front(boxes)
    assert after==sorted(k for k,b in boxes.items() if not any(
        promotion.dominates(a,b) for a in boxes.values()))
    projections={}
    for label,keys in (("all",axes),("power",["loop_nH","loss.copper","pickup.peak"])):
        points={k:{t:[v[t],v[t]] for t in keys} for k,v in vectors.items()}
        old=front({k:v for k,v in points.items() if k in hist["bounds"]})
        exact=front(points)
        assert set(exact)<=set(after)
        projections[label]=dict(before=old,after=exact)
    # Older receipts predate the operating-point stamp. Check common port
    # names and compare only matched historical excitations separately.
    stamps=[]
    for k in levels:
        path=out/f"{k}.0.24.audit.json"
        ev=read(path if path.exists() else base/f"{k}.dense.json")
        assert ev["clean"]
        stamps.append(sorted((q["subject"],q["name"],str(q["typ"])) for q in ev["ledger"]
                   if q["name"] in ("I_A","V_V","f_sw_Hz")))
    assert stamps[0] and all(x==stamps[0] for x in stamps)
    bands={k:convergence.interval(v) for k,v in levels.items()}
    assert len({tuple(sorted(v[0]["rows"])) for v in levels.values()})==1
    separated=[[a,b] for a,x in bands.items() for b,y in bands.items()
               if x["held_out"] and y["held_out"] and x["high_V"]<y["low_V"] and screens[a]<screens[b]]
    reversals=[[a,b] for a,b in separated if rows[a]["local_uV"]>=rows[b]["local_uV"]]
    result=dict(before=before,after=after,exact=projections,rows=rows,screen_V=screens,
                separated=separated,reversals=reversals)
    population.save(out/"report.json",result)
    return result


if __name__=="__main__":
    import sys
    replay(*map(Path,sys.argv[1:]))
