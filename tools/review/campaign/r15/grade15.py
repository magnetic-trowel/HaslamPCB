# SPDX-License-Identifier: GPL-3.0-or-later
"""R15 independent paired referee. One joint ladder per circuit across all starts."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from types import SimpleNamespace

base=Path(__file__).resolve().parents[1]/"r14"
sys.path.insert(0,str(base))
import grade14
import grade_gates
import grade_publish
import grade_registry
import gates12
import lock10 as lock

R14="e666667d647b641ed0213f2f06c3368fbc823581817260e54033e2148b153082"
PLAN="36fffc223f061312e32e60359f9b1f2d360ec7ef9bac67a36a77219f1e72e41f"
HEADER="e4fa5a5d77488d601cf6f706cecf32dbe1713149f93429867e95f128aad3a97b"
FIRST={"human":"Human","raw":"Unaided Astra","fit":"R14","capacity":"R15"}
SECOND={"human":"Human","retry":"Unaided revision","hybrid":"R14 revision","capacity2":"R15 revision"}


def render(root,*,output=None,annotations=None,subtitle=None,show_primary=False,
           supplemental=None,heat_method="steady"):
    from PIL import Image, ImageDraw, ImageFont, ImageOps
    from sheet12 import raster
    info=lock.read(root/"gallery/pareto.json")
    grades=gates12.readpacket(root/"judgments.json")
    if grades["fieldplan"]!=HEADER or info["manifest"]!=grades["manifest"]:
        raise ValueError("changed study")
    output=output or root/"plates"
    output.mkdir(exist_ok=True)
    for board,seed in sorted({(r["board"],r["seed"]) for r in grades["records"]}):
        roster={r["arm"]:r for r in grades["records"] if r["board"]==board and r["seed"]==seed}
        panels=(("",FIRST),("-second",SECOND))
        if root.name.startswith("independent-") and not show_primary:
            model=FIRST["capacity"]
            panels=(("-alternate",{"human":"Human","capacity":model+" first","alternate":model+" alternate"}),)
        for suffix,arms in panels:
            page=Image.new("RGB",(1820,1440),"#eff3f7")
            pen=ImageDraw.Draw(page)
            def title(x,y,s,size=24,color="#173247",bold=False):
                font=ImageFont.truetype("DejaVuSans"+("-Bold" if bold else "")+".ttf",size)
                pen.text((x,y),s,fill=color,font=font)
            title(30,18,f"{board.title()}    /    {seed}     •     "+("Revision" if suffix else "First attempt"),38,bold=True)
            title(30,73,subtitle or "Top copper in orange   •   Bottom in cyan   •   PEEC medians on matched meshes   •   A dash means evidence is unavailable")
            for i,(arm,label) in enumerate(arms.items()):
                x,y=30+900*(i%2),125+650*(i//2)
                title(x,y,label,31,bold=True)
                r=roster.get(arm)
                if not r:
                    title(x,y+105,"Outside this comparison" if show_primary else "No submitted board",color="#92362a")
                    continue
                good=r["submitted_human"] if arm=="human" else r["strict"]
                hold=(annotations or {}).get((board,seed,arm))
                title(x+550,y+3,hold or (("As submitted" if arm=="human" else "Strict pass") if good else "Held"),
                      color="#126358" if good and not hold else "#92362a",bold=True)
                image=info["images"][r["artifact_sha"]]
                file=root/"gallery/boards"/image["filename"]
                if lock.sha(file)!=image["sha256"]:
                    raise ValueError("changed image")
                with TemporaryDirectory() as d:
                    png=Path(d)/"board.png"
                    raster(file.read_text(),png,image["width"],image["height"])
                    with Image.open(png) as raw:
                        pic=ImageOps.contain(raw.convert("RGB"),(860,480),Image.Resampling.LANCZOS)
                pen.rectangle((x,y+47,x+860,y+527),fill="#081927")
                page.paste(pic,(x+(860-pic.width)//2,y+47+(480-pic.height)//2))
                axes=r["measurements"].get("paired",{}).get("axes",{})
                if supplemental is not None:
                    axes=supplemental.get((board,seed,arm,r["artifact_sha"]),{})
                def value(name,unit,method="peec"):
                    items=[v[method]["median"] for k,v in axes.items()
                           if k.split("/")[0]==name and method in v]
                    return f"{items[0]*unit:.3g}" if len(items)==1 else "—"
                title(x,y+540,"Copper  "+value("dc_W",1e3)+" mW     Loop  "+value("loop_H",1e9)
                      +" nH     Rise  "+value("thermal_rise_K",1,heat_method)+" K",bold=True)
                if hold:
                    note="Diagnostic only. Excluded by the mechanical check."
                elif supplemental is not None:
                    note="Supplemental fields. See the interval and coverage tables."
                else:
                    note=("See the gallery for interval and coverage checks." if good else
                          "Withheld from comparison. Inspect the native receipt.")
                title(x,y+585,note,21)
            page.save(output/f"{board}-{seed}-paired{suffix}.png")


def run(work,board,out):
    root=work/("both-"+board)
    clock=time.time()
    print("starting",board,time.ctime(),flush=True)
    with (work/(root.name+".log")).open("a") as stream:
        def call(name,*args):
            subprocess.run([sys.executable,"-u",str(base/name),*map(str,args)],
                           check=True,stdout=stream,stderr=subprocess.STDOUT)
        if not (root/"complete").is_file():
            call("grade_queue.py",work,root.name,"--board",board,"--both","--workers","3")
        if not (root/"heat.csv").is_file():
            call("grade_heat.py",work,root.name,"--reuse",work/"human","--workers","1")
        call("grade_evidence.py",root/"intervals.csv",root)
        call("grade_automated.py",root/"generated.csv",root)
    render(root)
    grade_publish.copy(root,out/root.name)
    (root/"exported").touch()
    print("finished",board,round(time.time()-clock),flush=True)


def available(work,runs,board):
    for r in lock.read(work/"plan/humans.json"):
        if r["board"]!=board:
            continue
        d=runs/f"{board}-{r['seed']}"
        for arm in grade_registry.LABELS:
            if not ((d/arm/"result.json").is_file() or (d/(arm+".skip")).is_file()):
                return False
    return True


def main(work,out,digest):
    if (lock.sha(work/"plan/fieldplan.json")!=PLAN or lock.digest(gates12.pin(work/"plan"))!=HEADER
            or digest==R14 or len(digest)!=64):
        raise ValueError("changed pre-registration")
    grade14.CONTROL=R14
    runs=work.parent/"runner/runs"
    boards={r["board"] for r in lock.read(work/"plan/humans.json")}
    waiting={b for b in boards if not (work/("both-"+b)/"exported").exists()}
    opts=SimpleNamespace(work=work,runs=runs,digest=digest)
    active={}
    with ThreadPoolExecutor(max_workers=2) as pool:
        pending=True
        while waiting or active or pending:
            for key in list(active):
                if active[key].done():
                    active.pop(key).result()
            ready=[b for b in sorted(waiting) if available(work,runs,b)]
            if pending:
                pending=grade_gates.batch(opts)
            if not pending and not (work/"primary-gates.csv").exists():
                subprocess.run([sys.executable,base/"grade_registry.py",work,work/"primary-gates.csv","primary"],check=True)
            for b in ready:
                if len(active)>=2:
                    break
                if int(Path("/proc/meminfo").read_text().split("MemAvailable:")[1].split()[0])<8200*1024:
                    break
                active[b]=pool.submit(run,work,b,out)
                waiting.remove(b)
            if waiting or active or pending:
                time.sleep(18)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("work",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("digest")
    main(**vars(p.parse_args()))
