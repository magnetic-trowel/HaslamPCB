# SPDX-License-Identifier: GPL-3.0-or-later
"""Separate the editor's decision from independent qualification. Include blanks and holds."""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
from time import perf_counter

from experiment9 import files,read,save,sha
from route12 import TRIALS,BUDGET
from sources12 import verify
import vote10


# Switch only selection, keeping the same literal model drawings as the control.
PAIRS = dict(TRIALS,rerank=TRIALS["unaided"])
# Immutable precedence. No ranking by any electrical result.
DRAFTS = ("raw","fit","retry","r11","hybrid","auto","geometry")


def assay(d):
    checks = read(d/"checks.json")
    roles = read(d/"roles.json")
    if roles["compact"]:
        checks["compact_nets"] = roles["compact"]
    if (d/"thermal.json").exists():
        checks["heat"] = read(d/"thermal.json")
    payload = dict(checks=checks,loads=read(d/"loads.json"))
    if roles["preserve_nets"]:
        payload["observe_nets"] = roles["preserve_nets"]
    return payload


def attempts(root,key,j,slots):
    for name in slots:
        folder = root/"runs"/key/name
        p = folder/"result.json"
        if not p.exists():
            skip = folder.with_suffix(".skip")
            if not skip.exists():
                raise ValueError("missing result "+key+" "+name)
            yield name,dict(status=read(skip)["status"],receipt=sha(skip)),None
            continue
        r = read(p)
        if (r["start_sha256"]!=j["pcb"] or j["seed"]!=r["seed"] or not r["source_intact"]
                or r["budget_s"]!=BUDGET["time_s"] or r["rounds"]!=BUDGET["rounds"]
                or r["pitch"]!=BUDGET["pitch_mm"] or j["pcb"]!=sha(folder/"start.kicad_pcb")):
            raise ValueError("changed trial")
        row = {k:r[k] for k in ("status","attempted","changes","budget_s","rounds","reported_s",
               "kind","stages","total_s","shared_s","peak_stage_rss_KiB","executed_s","sha256",
               "pose_sha256","pre_opens","pre_errors","opens","errors","warnings","failure",
               "failed_stage","reservation_count","reservation_declined","issues") if k in r}
        row["receipt"] = sha(p)
        path = None
        if r.get("sha256"):
            path = folder/"board.kicad_pcb"
            if files(path)!={**r["source_files"],".kicad_pcb":r["sha256"]}:
                raise ValueError("changed final board or rules")
        yield name,row,path


def event(j,name,arm,path,chosen):
    return dict(board=j["board"],seed=j["seed"],arm=arm,id=name,data=j["data"],file=str(path),
                files=files(path),stage="layout",assisted=arm!="unaided",chosen=chosen,pcb_sha256=sha(path))


def submitted(row):
    return row.get("errors")=={} and row.get("opens")==0 and row.get("sha256") is not None


def vote(root,spool):
    paths = {slot:str(root/"runs"/"{key}"/slot) for slot in PAIRS["unaided"]}
    vote10.build([dict(origin=str(root/"common"),alternatives=paths,arm="unaided",assisted=False)],spool)


def compare(root,arm,key,j,exe,priorities):
    dest = root/"nominations"/arm/key
    if (dest/"frozen.json").exists():
        return
    dest.mkdir(parents=True)
    d = Path(j["data"])
    boards,failures = {},{}
    for name,r,p in attempts(root,key,j,PAIRS[arm]):
        if submitted(r):
            boards[name] = str(p)
        else:
            failures[name] = r["status"]
    note = dict(eligible=len(boards),failures=failures,choice=None,frontier=[],priorities=priorities,
                comparison_s=0,comparison_peak_kib=0)
    if boards:
        payload = dict(boards=boards,blank=str(d/"start.kicad_pcb"),priorities=priorities,
                       pitch_mm=BUDGET["pitch_mm"],**assay(d))
        save(dest/"inputs.json",payload)
        begin = perf_counter()
        usage = dest/"compare.usage"
        cmd = ["/usr/bin/time","-f","%M %U %S","-o",usage,exe,"--portfolio",dest/"inputs.json"]
        with (dest/"choice.json").open("xb") as f,(dest/"compare.log").open("xb") as log:
            code = subprocess.run(cmd,stdout=f,stderr=log,stdin=subprocess.DEVNULL).returncode
        note["comparison_s"] = perf_counter()-begin
        if usage.is_file() and (stats:=usage.read_text().strip().splitlines()):
            fields = stats[-1].split()
            if len(fields)==3 and fields[0].isdigit():
                note["comparison_peak_kib"] = int(fields[0])
                note["comparison_cpu_s"] = sum(map(float,fields[1:]))
        if code in (0,1) and (dest/"choice.json").stat().st_size:
            r = read(dest/"choice.json")
            if r.get("recommended") is not None or set(boards)!=r["records"].keys():
                raise ValueError("missing or promoted nominee")
            for name,p in boards.items():
                if sha(Path(p))!=r["records"][name]["board_sha256"]:
                    raise ValueError("different measured copy")
            note.update(choice=r["nominee"],held=r["unresolved"],prefer=r["prefer"],frontier=r["frontier"],
                        receipt=sha(dest/"choice.json"))
        else:
            note.update(comparison_failure=code,error_sha256=sha(dest/"compare.log"))
    events = [event(j,k,arm,Path(v),k==note["choice"]) for k,v in boards.items()]
    save(dest/"frozen.json",dict(events=events,note=note))
    print(arm,"receipt",flush=True)


def choices(root,arm,exe,workers):
    jobs = read(root/"common/inputs.json")
    roles = read(root/"roles/roles.json") if arm in ("r11","r12","rerank") else {}
    def one(k):
        goals = roles[jobs[k]["board"]]["priorities"] if roles else ["routing","loss"]
        compare(root,arm,k,jobs[k],exe,goals)
    with ThreadPoolExecutor(workers) as pool:
        list(pool.map(one,jobs))


def release(root,votes):
    pins = verify(root/"selection")
    jobs = read(root/"common/inputs.json")
    for name,h in read(votes/"seal.json").items():
        if sha(votes/name)!=h:
            raise ValueError("changed native-only selection")
    selections = read(votes/"picks.json")
    events = read(votes/"audit.json")
    records,full,parents = {},[],{}
    for key,j in sorted(jobs.items(),key=lambda a:(a[1]["seed"],a[0])):
        book = {}
        for slot,r,p in attempts(root,key,j,[*DRAFTS,"satellite"]):
            book[slot] = r
            if p:
                full.append(event(j,slot,"attempt",p,False))
            if slot in DRAFTS and submitted(r) and j["board"] not in parents:
                parents[j["board"]] = dict(board=j["board"],seed=j["seed"],data=j["data"],slot=slot,
                                            file=str(p),files=files(p))
        records[key] = book
        for arm in PAIRS.keys()-{"unaided"}:
            rec = read(root/"nominations"/arm/key/"frozen.json")
            selections[key+"-"+arm] = rec["note"]
            events.extend(rec["events"])
    if len(selections)!=len(jobs)*len(PAIRS):
        raise ValueError("incomplete policies")
    for key,j in jobs.items():
        for arm,slots in PAIRS.items():
            rows = [r for r in events if (r["board"],r["seed"],r["arm"])==(j["board"],j["seed"],arm)]
            clean = {n for n in slots if submitted(records[key][n])}
            if {r["id"] for r in rows}!=clean or len(rows)!=len(clean):
                raise ValueError("candidate missing from paired alternatives")
            for r in rows:
                if (r["chosen"]!=(r["id"]==selections[key+"-"+arm]["choice"])
                        or files(Path(r["file"]))!=r["files"] or r["files"][".kicad_pcb"]!=r["pcb_sha256"]
                        or r["pcb_sha256"]!=records[key][r["id"]]["sha256"]):
                    raise ValueError("selection receipt mismatch")
    role = read(root/"roles/roles.json")
    for ident,p in parents.items():
        p["priorities"] = role[ident]["priorities"]
    export = root/"routed12"
    export.mkdir(parents=True)
    save(export/"parents.json",parents)
    save(export/"missing.json",sorted(pins.keys()-parents.keys()))
    for name,rows in (("selections",selections),("runs",records),("all",full),
                      ("candidates",sorted(events,key=lambda r:(r["board"],r["seed"],r["arm"],r["id"])))):
        save(export/(name+".json"),rows)
    save(export/"sealed.json",{p.name:sha(p) for p in sorted(export.glob("*.json"))})
    print(sha(export/"sealed.json"))


if __name__=="__main__":
    a=ArgumentParser(description=__doc__)
    a.add_argument("command",choices=["vote","collect","seal",*sorted(PAIRS.keys()-{"unaided"})])
    a.add_argument("root",type=Path)
    a.add_argument("--votes",type=Path)
    a.add_argument("--exe",type=Path)
    a.add_argument("--workers",type=int,default=3)
    v=a.parse_args()
    r=v.root.resolve()
    if v.command=="vote":
        vote(r,v.votes)
    elif v.command=="collect":
        vote10.freeze(v.votes)
    elif v.command=="seal":
        release(r,v.votes)
    else:
        choices(r,v.command,v.exe,v.workers)
