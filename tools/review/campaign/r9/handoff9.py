# SPDX-License-Identifier: GPL-3.0-or-later
"""One fresh geometric proposal from the common draft and offline feedback.

The new session sees the original request, before any native outcome, plus
compact measurements on the parent. Never read a trial or selection score.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import re
import shutil

from advice8 import END, emit, safe, short
from apply8 import parse, request
from experiment9 import FIRST, CASE, PCB, checked, execute, read, save, sha, translate

ADVICE = """
A rough edit follows the board. Submit one better edit of the same original.
The read-only check compares simultaneous additions and existing copper.
Sum limits bind both widths together. A width ceiling must also leave
room at endpoints and on every other constraint. Additions use zero-based indices.
A displaced fill may break return connectivity or thermal spokes. A zone
outline is not proof of a solid connection. Check the current path on both ends.
Use the measured loss distribution. Mean current and AC RMS are different.
A short bottleneck matters in proportion to I²R. Extra switch metal costs
charge and may increase pickup. Avoid empty, dangling or redundant features.
Use only the original opaque track labels. Include the entire edit.
"""


def public(v, reverse):
    if isinstance(v,list):
        return [public(x,reverse) for x in v]
    if isinstance(v,dict):
        result = {}
        for k,x in v.items():
            if k=="uuid":
                if x and x[:8] in reverse:
                    result["track"]=reverse[x[:8]]
            elif "sha256" not in k and k!="schema":
                result[k]=public(x,reverse)
        return result
    return v


def prompt(geometry, edit, meta, pre, quick):
    reverse = {v:k for k,v in meta["trackids"].items()}
    before = {k:quick[k] for k in ("largest_rail","total_uW","fine","costs_uW","switching",
              "largest_exclusive_stroke","coupling_coverage","blocked_measurements") if k in quick}
    visible = {k:pre[k] for k in ("conflicts","conflict_count","displaced_fill_candidates","blocked_by")
               if k in pre}
    info = public(dict(rough_edit=edit,offline_checks=visible,original_measurements=before),reverse)
    content = safe(FIRST+CASE+ADVICE+"\n"+short(geometry)+"\n"+short(info)+END)
    if re.search(r"https?://|haslam[.]|kicad_pcb|[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}",content,re.I):
        raise ValueError("unblinded or unsupported payload")
    return content


def prepare(run, out, exe, workers):
    out.mkdir(parents=True)
    keys = read(run/"first"/"manifest.json")

    def build(key):
        source,meta = checked(run,key)
        response = run/"first"/"queue"/(key+".1.json")
        if sha(response.with_suffix(".in"))!=meta["prompt_sha256"]:
            raise ValueError("primary request changed")
        work = out/"starts"/key
        shutil.copytree(source,work)
        roles = read(Path(meta["data"])/"roles.json")
        try:
            draft = request(parse(read(response)),read(work/"loads.json"),roles)
            translated = translate(draft,meta["trackids"])
        except (ValueError,TypeError,ArithmeticError):
            draft,translated = {},{}
        def geometry(x):
            return {k:v for k,v in x.items() if k in ("geometry","tracks","width")}
        save(work/"rough.json",geometry(translated))

        def ask(task,*opts):
            argv = [exe,"-I","-m","haslam_review.review",work/PCB,"--checks",work/"r9.json",
                    "--loads",work/"loads.json",*opts]
            t = execute(work,task,argv)
            if t["exit"] not in (0,1):
                if task=="screen":
                    return dict(blocked_by=["Check edit grammar and dimensions."])
                raise ValueError(f"{key} {task} review failure")
            value = read(work/(task+".out"))
            if value.get("board_sha256")!=meta["files"][".kicad_pcb"]:
                raise ValueError("feedback from another board")
            return value
        pre = ask("screen","--preflight","--edit",work/"rough.json","--limit",0)
        quick = ask("measure","--pitch",.5,"--refine","--guide","traces","--next")
        message = prompt(read(work/"geometry.json"),geometry(draft),meta,pre,quick)
        new = dict(meta,prompt_sha256=sha256(message.encode()).hexdigest())
        new["shared_input"] = dict(first_sha256=meta["prompt_sha256"],response_sha256=sha(response),
                              original_files=meta["files"],program_sha256=sha(Path(__file__)))
        print(key,pre.get("conflict_count"),len(message),flush=True)
        return key,message,new

    with ThreadPoolExecutor(workers) as pool:
        records = list(pool.map(build,keys))
    save(out/"inputs.json",{k:row for k,_,row in records})
    emit(out/"first",{k:m for k,m,_ in records})
    for key in keys:
        checked(out,key)


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("output",type=Path)
    p.add_argument("python",type=Path)
    p.add_argument("--workers",type=int,default=2)
    args = p.parse_args()
    prepare(args.root.resolve(),args.output.resolve(),args.python.absolute(),args.workers)
