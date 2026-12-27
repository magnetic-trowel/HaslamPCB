# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Additional mechanical briefs from two library inputs. No inherited routes."""
import sys,json,re,shutil
from pathlib import Path
from haslam.stage import dispatch,population,orient

def variant(text,offsets):
    def shift(m):
        ref=re.search(r'\(property "Reference" "([^"]+)"',m[0])[1]
        if ref not in offsets:
            return m[0]
        dx,dy=offsets[ref]
        def translate(a):
            return f'(at {float(a[1])+dx:.6f} {float(a[2])+dy:.6f} {a[3] or 0})'
        return orient._AT.sub(translate,m[0],count=1)
    return orient._BLOCK.sub(shift,text)


def prepare(base,out,name):
    original,offsets={"wide":("buck5",{"J3":(-11.3,0),"J4":(11.3,0)}),
                      "shift":("buck6",{"J2":(3,0),"J3":(3,0)})}[name]
    path=out/"sources"/name
    path.mkdir(parents=True,exist_ok=True)
    for file in ("in.kicad_pcb","plane.kicad_pcb"):
        src=base/original/file
        data=variant(src.read_text(),offsets)
        (path/file).write_text(data)
        after={f.ref:f for f in dispatch.load(path/file).footprints}
        for f in dispatch.load(src).footprints:
            if f.ref in offsets:
                dx,dy=offsets[f.ref]
                assert abs(after[f.ref].x-f.x-dx)+abs(after[f.ref].y-f.y-dy)<1e-5
    src=path/"in.kicad_pcb"
    shutil.copyfile(src,path/"human.kicad_pcb") # pin identity reference only
    report=dispatch.prepare(src,path,dict(schema=dispatch.SCHEMA,trials=12))
    population.save(path/"dispatch.json",report)
    population.route(path,"n7",plane=False,seed=1831,seconds=75)
    result=population.evaluate_member(path,"n7")
    print(name,result.get("retained"),result.get("errors"),result.get("opens"),bool(result.get("axes")))

if __name__=="__main__":
    prepare(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3])
