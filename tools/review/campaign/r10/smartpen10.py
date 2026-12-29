# SPDX-License-Identifier: GPL-3.0-or-later
"""Run a literal drawing through an isolated, offline review wheel.

Fit the pose once, then resolve the anchors and preflight solids. Permit
ordinary net adjustments down to fabrication minima as a trial, never as
an electrical rating. Preserve explicit sensitive copper. No common router.
"""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from shutil import copyfile

from bridge import Stages
from draw10 import shape
from experiment9 import read,save,sha,restore,files,PCB
from haslam.review import drawing,stage
from haslam.review.checks import protected
from haslam.review.dc import Snapshot
from haslam.review.summary import digest
from ink10 import trial,literal
from pilot import inputs,verify
from vote10 import informed


class Assist:
    def __init__(self,python,pitch=.5):
        self.python=python
        self.pitch=pitch

    def stage(self,fixture,job,directory,record):
        session=read(job/"session.json")
        if not session.get("drawing") or sha(job/"drawing.json")!=session["drawing"]:
            raise ValueError("missing or changed drawing")
        d=shape(read(job/"drawing.json"),read(job/"problem.json"))
        source=fixture/"start.kicad_pcb"
        blank=directory/source.name
        copyfile(source,blank)
        restore(source,blank)
        loads,checks,fixed,drive=inputs(fixture)
        request=dict(requested=d["requested"],fixed=fixed,drive=drive,limit=1,seed=record["seed"])
        for name,item in (("loads",loads),("checks",checks),("request",request)):
            save(directory/(name+".json"),item)
        record["stages"]={}
        runner=Stages(directory,record,self.python)
        report=runner.reviewer("layout",[blank.name,"--layout","request.json","--loads","loads.json",
                                          "--checks","checks.json"],output="layout.json",accept=(0,1))
        if report["board_sha256"]!=record["start_sha256"] or report["inputs"]["spec"]!=request:
            raise RuntimeError("wrong placement")
        notes={}
        opts=report["placement"]["alternatives"]
        if not opts:
            notes["placement"]="No legal fit. Literal attempt instead."
            save(directory/"observations.json",notes)
            _,attempt=literal(fixture,job,directory)
            return attempt
        choice=opts[0]
        moved=choice["place"]
        placed=directory/"placed.kicad_pcb"
        runner.stage(choice,placed,files(source))
        restore(source,placed)
        anchor=Snapshot(placed)
        verify(Snapshot(source),anchor,moved)
        if moved!=d["requested"]:
            notes["fitted"]=moved
        spec={k:d[k] for k in ("traces","vias","pours")}
        exact=drawing.expand(anchor,spec)
        keep=set(protected(checks))
        nets={r["net"] for layer in exact.values() for r in layer}
        users={t["net"] for t in exact["tracks"]}-keep
        allowed={t["net"] for t in exact["vias"]}-keep
        minima=anchor.board.rules.track_min
        valid={t["net"] for t in exact["tracks"] if t["width"]<minima}
        spec.update(steer=sorted(users),reseat=sorted(allowed),route_sensitive=sorted(keep&nets),
                    minimum_mm={n:minima for n in sorted(users-valid) if minima>0})
        save(directory/"path.json",spec)
        r=runner.reviewer("paths",[placed.name,"--paths","path.json","--checks","checks.json"],
                          output="paths.json",accept=(0,1))
        if (r["board_sha256"]!=sha(placed) or r["inputs"]["spec"]!=spec
                or r["inputs"]["checks"]!=checks):
            raise RuntimeError("wrong path brief")
        if r["options"]:
            option=r["options"][0]
            record["option"]=option["id"]
            receipt=runner.reviewer("draw",[placed.name,"--report","paths.json","--variant",
                option["id"],"--stage","drawn"],output="draw.json")
            child=directory/"drawn"/PCB
            if (receipt["parent_sha256"]!=sha(placed) or receipt["board_sha256"]!=sha(child)
                    or receipt["variant"]!=option["id"]):
                raise RuntimeError("wrong revision")
            copyfile(child,directory/PCB)
            actual=option["geometry"]
            if option["changes"]:
                notes["drawing_changes"]=dict(flattened_segments_indexed_from_zero=option["changes"],
                    reason="Fit proposed solids into available space. Verify electrical adequacy.")
        else:
            # A refusal is NOT an extra CAD opportunity. Give the unchanged
            # proposal on the fitted pose the one available native evaluation.
            record["option"]="fallback"
            notes["rejected"]=r["rejections"][:3]
            notes["conflicts"]=r["initial"]["conflicts"][:3]
            actual=exact
            text=drawing._compose(anchor,exact,stage._files(placed),digest(spec))
            with (directory/PCB).open("xb") as f:
                f.write(text)
        save(directory/"geometry.json",actual)
        save(directory/"observations.json",notes)
        return dict(d,requested=moved)

    def feedback(self,directory,record,eligible):
        view=read(directory/"observations.json")
        if eligible:
            runner=Stages(directory,record,self.python)
            runner.measure(self.pitch)
            view["physics"]=informed(directory)
        save(directory/"feedback.json",view)
        record["feedback"]=sha(directory/"feedback.json")


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("work",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("--python",type=Path,required=True)
    p.add_argument("--workers",type=int,default=2)
    p.add_argument("--keys",nargs="+")
    a=p.parse_args()
    inputs_map=read(a.work/"inputs.json")
    def run(k):
        trial(a.work/"jobs"/k,a.out/k,k,inputs_map[k],assist=Assist(a.python))
    with ThreadPoolExecutor(a.workers) as pool:
        list(pool.map(run,a.keys or inputs_map.keys()))
