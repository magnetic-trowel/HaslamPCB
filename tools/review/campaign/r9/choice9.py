# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Freeze blinded actions and audit queues before opening independent scores."""
import argparse
from collections import Counter
import hashlib
from pathlib import Path

from advice8 import emit, safe, short
from apply8 import parse
from haslam.review.native_warnings import evidence as warnings
from experiment9 import PCB, FIRST, CASE, checked, files, read, save, sha


DECIDE = """
One geometric proposal has already been attempted on the unchanged layout.
Choose among the eligible saved copies below. Placement is fixed for this decision.
The unchanged copy is called input. candidate refers to the earlier proposal if eligible.
Other IDs, if present, refer to independent refilled copies. All eligible boards have
zero native errors and zero terminal opens under the project rules. Inspect warnings
and trade-offs. New warning positions locate involved items on that copy, including
changes at constant counts. Check for dangling tracks and vias, necks and assembly
risks. Values from a local reviewer, when supplied, are estimates on the named
copies. Missing metrics are unknown. Reported changes use the input as reference.
There is no penalty for keeping input. Do not invent limits, sign-off or certainty.
Return only a JSON object with these fields
{"choice":"one eligible ID","why":"main reason and one trade-off in under 45 words",
 "next":"one specific further experiment or unresolved check in under 30 words"}.
"""


def ordinary(root, key):
    base, data = checked(root,key)
    part = root/"ordinary"/key
    status = read(part/"outcome.json")
    before = files(base/PCB)
    if before!=data["files"]:
        raise ValueError("source changed")
    eligible = {"input":base/PCB}
    record = dict(status=status["status"])
    from fidelity import admission9
    admission9.ordinary(base,data,part,status,record)
    if (part/"request.json").is_file():
        request = read(part/"shown.json" if (part/"shown.json").exists() else part/"request.json")
        if request:
            record["request"] = request
    if "native" in status:
        d = status["native"]
        record.update(opens=d["opens"],errors=dict(Counter(d["errors"])),warnings=d["warnings"])
        record.update(warnings(read(base/"drc.json"),read(part/"drc.json")))
    if status["selected"]=="candidate":
        if (not status["native"]["clear"] or files(part/PCB)!=status["files"] or
                any(before.get(k)!=status["files"].get(k) for k in (".kicad_pro",".kicad_dru"))):
            raise ValueError("changed or invalid proposal")
        eligible["candidate"] = part/PCB
    return eligible, record


def assisted(root,key,tag):
    directory = root/tag/key
    src, original = checked(root,key)
    receipt = read(directory/"receipt.json")
    if receipt["parent"]!=files(src/PCB):
        raise ValueError("wrong input")
    if receipt["state"]!="decided":
        return {"input":src/PCB},{"review":receipt["state"]},"input"
    from fidelity import admission9
    if not admission9.assisted(src,original,directory,receipt,candidate=root/"ordinary"/key):
        raise ValueError("stale assisted request-to-save evidence")
    trials = directory/"trials"
    saved, measured = read(trials/"result.json"),read(trials/"comparison.json")
    if (receipt["chosen"]!=saved["selected"] or receipt["chosen"]!=measured["recommended"]
            or saved["parent_sha256"]!=original["files"][".kicad_pcb"]):
        raise ValueError("review choice provenance differs")
    eligible, status = {},{}
    for name,row in saved["rows"].items():
        status[name] = dict(kind=row["kind"],state=row["status"])
        if "native" in row:
            status[name]["warnings"] = row["native"].get("warnings",{})
            status[name].update(warnings(read(src/"drc.json"),read(trials/name/"drc.json")))
        if name not in saved["boards"] or name in measured["unresolved"]:
            continue
        path = (trials/saved["boards"][name]).resolve()
        if not path.is_relative_to(trials.resolve()) or path.name!=PCB:
            raise ValueError("unexpected board location")
        native = row["native"]
        if (not native["eligible"] or native["opens"] or native["errors"]
                or files(path)!=receipt["files"][name] or sha(path)!=native["board_sha256"]
                or sha(path)!=measured["records"][name]["board_sha256"]):
            raise ValueError("stale or ineligible saved board")
        eligible[name] = path
    if receipt["chosen"] not in eligible or "input" not in eligible:
        raise ValueError("default or input was not eligible")
    # Forward the published host's measured table and decision. No held-out
    # score, timing, proprietary path, version or model identity enters the prompt.
    guide = read(directory/"host.out")["decision"]
    # The relevant paragraph comes verbatim from each shipped skill.
    # The board tools have already run. No package or model names, paths,
    # pilot results or raw author metadata are needed by the selector.
    text = (root/tag/"SKILL.md").read_text(encoding="utf-8")
    start = text.index("Compare refilled layouts with identical loads and checks.")
    finish = text.index("Keep `withheld`",start)
    advice = text[start:finish].strip()
    return eligible, dict(trials=status,measured=saved["table"],guidance=guide,
                          review_instructions=advice),receipt["chosen"]


def decision(root,key,tag):
    base, info = checked(root,key)
    geometry = read(base/"geometry.json")
    fileset, first = ordinary(root,key)
    initial = read(base/"drc.json")
    choices = dict(unchanged_warnings=info["native"]["warnings"],first_edit=first,
                   unchanged_details=warnings(initial,initial))
    auto = read(root/"ordinary"/key/"outcome.json")["selected"]
    instructions = DECIDE
    if tag=="retry":
        from retry9 import ATTEMPTS,evidence
        revisions = {}
        for i in ATTEMPTS:
            name,row,board = evidence(root,key,i,info)
            revisions[name] = row
            if board is not None:
                fileset[name] = board
        choices["other_attempts"] = revisions
        instructions = DECIDE.replace("One geometric proposal has","Four proposals from the same input have")
    elif tag:
        fileset, feedback, auto = assisted(root,key,tag)
        choices.update(feedback)
    choices["eligible"] = sorted(fileset)
    prompt = safe(FIRST+CASE+instructions+"\n"+short(geometry)+"\n"+short(choices))
    if any(x in prompt for x in ("http://","https://","haslam.review.","kicad_pcb","SWITCHING_GUIDANCE")):
        raise ValueError("unblinded or unsupported feedback")
    frozen = {n:dict(path=str(p.relative_to(root)),files=files(p)) for n,p in fileset.items()}
    return prompt, dict(key=key,tag=tag,options=frozen,automatic=auto)


def prepare(root,folder,r8,r9,*,retry=False):
    messages, mapping = {},{}
    arms = [("ordinary",None),("r8",r8),("r9",r9)]
    if retry:
        arms.append(("retry","retry"))
    for key in sorted(read(root/"first"/"manifest.json")):
        for arm,tag in arms:
            s, row = decision(root,key,tag)
            job = "select-"+hashlib.sha256(s.encode()+b"/"+arm.encode()+key.encode()).hexdigest()[:20]
            if job in mapping:
                raise ValueError("duplicate job")
            mapping[job] = dict(row,arm=arm,sha256=hashlib.sha256(s.encode()).hexdigest())
            messages[job] = s
            print(job,key,arm,len(row["options"]),row["automatic"],len(s),flush=True)
    emit(folder,messages)
    save(folder/"private.json",mapping)

def checked_answer(raw,names):
    value = parse(raw)
    if (value.keys()!={"choice","why","next"} or not all(
            isinstance(v,str) and v.strip() for v in value.values()) or value["choice"] not in names):
        raise ValueError("unavailable choice or malformed response")
    return value


def freeze(root, folder):
    records = []
    catalog = []
    jobs = read(folder/"private.json")
    if sorted(jobs)!=sorted(read(folder/"manifest.json")):
        raise ValueError("decision set differs")
    for job,case in sorted(jobs.items()):
        key, tag, arm = case["key"],case["tag"],case["arm"]
        prompt, row = decision(root,key,tag)
        digest = hashlib.sha256(prompt.encode()).hexdigest()
        if (digest!=case["sha256"] or digest!=sha(folder/"queue"/(job+".1.in"))
                or row["options"]!=case["options"] or row["automatic"]!=case["automatic"]):
            raise ValueError("choice or prompt changed after dispatch")
        _, metadata = checked(root,key)
        raw = read(folder/"queue"/(job+".1.json"))
        entry = dict(key=key,job=job,arm=arm,usage=raw.get("usage"),wall_s=raw["duration"],
                     automatic=row["automatic"],prompt=digest,status="decided")
        try:
            value = checked_answer(raw,case["options"])
            entry.update(value)
        except (ValueError,TypeError,OverflowError):
            entry.update(choice="input",status="invalid")
        records.append(entry)
        for id,opt in row["options"].items():
            selected = entry["choice"]==id
            path = root/opt["path"]
            if files(path)!=opt["files"]:
                raise ValueError("changed board awaiting verification")
            catalog.append(dict(board=metadata["board"],seed=metadata["seed"],
                                arm=arm if selected else arm+"-"+id,chosen=selected,
                                id=id,automatic=id==entry["automatic"],file=str(path),
                                pcb_sha256=opt["files"][".kicad_pcb"],
                                files=files(path),data=metadata["data"]))
        print(key,arm,entry["status"],entry["automatic"],entry["choice"],flush=True)
    save(folder/"choices.json",records)
    save(folder/"audit.json",catalog)
    save(folder/"frozen.json",{k:sha(folder/k) for k in (
        "choices.json","audit.json","manifest.json","digests.json","private.json")})


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode",choices=("prepare","freeze"))
    p.add_argument("root",type=Path)
    p.add_argument("folder",type=Path)
    p.add_argument("--r8",default="r8-01")
    p.add_argument("--r9")
    p.add_argument("--retry",action="store_true")
    a = p.parse_args()
    if a.mode=="prepare":
        if not a.r9:
            p.error("specify frozen --r9 tag")
        prepare(a.root.resolve(),a.folder.resolve(),a.r8,a.r9,retry=a.retry)
    else:
        freeze(a.root.resolve(),a.folder.resolve())
