# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Cold vs fresh-object field acquisition from the same delivered parent."""
from pathlib import Path
import cProfile,json,sys,time
from haslam.stage import population, field_search

def profile(root,src,key):
    import shutil
    path=root/src.name
    path.mkdir(exist_ok=True)
    shutil.copytree(src/key,path/key,dirs_exist_ok=True)
    row=json.loads((path/key/"fitness.json").read_text())
    timings=[]
    results=[]
    for j in range(2):
        search=field_search.Search(path)
        with cProfile.Profile() as profile:
            t=time.process_time()
            item=search.evaluate(row)
            timings.append(time.process_time()-t)
        profile.dump_stats(str(path/f"pass{j}.prof"))
        assert item.get("reused",False)==bool(j) and "field" in item
        results.append(item["estimate"])
    assert results[0]==results[1]
    population.save(path/"profile.json",dict(cpu=timings,estimates=results))
    print(src.name,timings,results,flush=True)


if __name__=="__main__":
    root=Path(sys.argv[1])
    for p in map(Path,sys.argv[2:]):
        profile(root,p,json.loads((p/"generation/member.json").read_text())["parent"])
