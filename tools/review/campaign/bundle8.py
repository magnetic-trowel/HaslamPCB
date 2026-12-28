# SPDX-License-Identifier: GPL-3.0-or-later
"""Export only the checked R8 boards, with portable model links and evidence.

Run in the trusted private campaign after examples8.py and render.py.
Never walk the model queue. Invalid or missing trials have no layout in the kit.
"""
import argparse
import csv
from hashlib import sha256
import io
import json
from pathlib import Path, PurePosixPath
import re
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

from bundle import PRIVATE, portable
from fixtures8 import read, sha


GUIDE = """# R8 comparison boards

Each row of index.csv identifies a matched experiment, a checked layout and
its location. Open board.kicad_pcb with the adjacent project and rules.
Different decisions may refer to the same geometry. There is only one copy
of each directory. Keep the original read-only. Generate a new report after
moving a board to a new environment or changing the reviewer version.

The examples pair the human design, starting route and an unaided Astra edit
with alternatives created by Haslam Review. The buck5 and analog1 examples
are developmental. The down1 and usb1 examples are separate skill trials.
The trial numbers in customers/ refer to the first round. The repeats/
directory starts a new round from the selected revision. Trials are siblings.
An empty path means an unavailable or failed layout.

Run this command from the archive root with Haslam Review installed.

```sh
haslam-review starts/down1-347/board.kicad_pcb --loads data/down1/loads.json --checks installed/down1-347/checks.json --pitch 0.5 --refine --assist > run.json
haslam-review --report run.json --next
```

The starts/ directory contains the original experiment inputs. Every layout
listed as checked underwent a separate refill, design-rule, connectivity
and circuit check. Inspect drc.json for warnings and ignored checks and
audit.json for mechanical and electrical coverage. stats.json has detailed
measurements. Loss is a sum of explicitly driven copper probes in watts.
Drop is the maximum within one probed net in volts. Different boards have
different load cases. Compare within a row group. These numbers do not
predict overall conversion efficiency or certify manufacturability.
Field estimates require the same excitation and distinct meshes. A blank
metric does not mean zero. Look at the alternatives before trading away
return quality, switch exposure, sensitive references or land balance.

This local collection excludes service messages, account identifiers and
model responses. A limited number of workstation-specific external model
and plotting paths have been replaced. portable-paths.json records those
file digests. The verified board hashes refer to pre-export board bytes.
Verify the archive with SHA256SUMS. No schematic, external model library
or fabrication approval is supplied. Original board licenses still apply.
"""

# Allow no arbitrary paths from a receipt or an external CSV.
REF = re.compile(r"^(?:checks|fresh|customers|repeats)/[a-z0-9-]+/[a-zA-Z0-9_-]+$")
KEY = re.compile(r"^([a-z0-9]+)-[0-9]+$")
ABS = re.compile(rb"(?i)(?:(?<![a-z])\b[a-z]:[/\\]|[/\\](?:mnt|users|home|windows|opt|usr)[/\\])")
SECRET = re.compile(rb"(?i)(?:\.codex[/\\]|\.cache[/\\]|access_token|authorization: bearer |session_id)")


def encoded(obj):
    return (json.dumps(obj,sort_keys=True,ensure_ascii=False,allow_nan=False,indent=1)+"\n").encode()


def safe_board(raw):
    def scrub(m):
        if ABS.search(m[3]) or PRIVATE.search(m[3]):
            return m[1]+(b"./" if m[2]==b"outputdirectory" else b"unavailable.step")+b'"'
        return m[0]
    return re.sub(rb'(?m)^([ \t]*\((model|outputdirectory)[ \t]+")([^"\r\n]*)"',scrub,portable(raw))


def checked(path):
    r=read(path/"stats.json")
    if (r.get("status")!="done" or not r.get("clean") or r.get("errors")!={}
            or r.get("opens")!=0 or r.get("contract_issues")!=[]):
        raise ValueError("not independently cleared "+str(path))
    for file,field in (("board.kicad_pcb","refilled_sha256"),("drc.json","drc_sha256"),
                       ("audit.json","audit_sha256")):
        if sha(path/file)!=r[field]:
            raise ValueError("changed "+str(path/file))
    project={ext:sha(path/("board"+ext)) for ext in (".kicad_pro",".kicad_dru")
             if (path/("board"+ext)).exists()}
    if project!=r["project_sha256"]:
        raise ValueError("unexpected project or rules")
    d=read(path/"drc.json")
    if ("error" not in d["included_severities"] or d["unconnected_items"]
            or any(item["severity"]=="error" for item in d["violations"])):
        raise ValueError("inconsistent native check")
    return r,d


def validate_name(name):
    p=PurePosixPath(name)
    if (str(p)!=name or p.is_absolute() or ".." in p.parts or not p.parts
            or not re.fullmatch(r"[a-zA-Z0-9_.\-/]+",name)):
        raise ValueError("invalid archive path")


class Bundle:
    def __init__(self,archive):
        self.z=archive
        self.hashes={}
        self.substitutions={}
        self.index=[]
        self.seen_keys=set()

    def add(self,name,data):
        validate_name(name)
        if name.endswith(".kicad_pcb"):
            new=safe_board(data)
            if new!=data:
                self.substitutions[name]=dict(verified=sha256(data).hexdigest(),
                                              portable=sha256(new).hexdigest())
                data=new
        if name.endswith(".png"):
            if not data.startswith(b"\x89PNG\r\n\x1a\n"):
                raise ValueError("expected rendered PNG")
        elif PRIVATE.search(data) or SECRET.search(data) or ABS.search(data):
            raise ValueError("private metadata in "+name)
        digest=sha256(data).hexdigest()
        if name in self.hashes:
            if self.hashes[name]!=digest:
                raise ValueError("conflicting entry")
            return
        self.hashes[name]=digest
        entry=ZipInfo(name,date_time=(2026,1,1,0,0,0))
        entry.create_system=3
        entry.external_attr=0o100644<<16
        self.z.writestr(entry,data,compress_type=ZIP_DEFLATED)

    def include(self,path,expected=None):
        data=path.read_bytes()
        if expected and sha256(data).hexdigest()!=expected:
            raise ValueError("changed "+str(path))
        self.add(path.as_posix(),data)

    def original(self,key):
        board,=KEY.fullmatch(key).groups()
        initial=Path("starts")/key
        base,drc=checked(Path("checks")/key/"start")
        for ext in (".kicad_pcb",".kicad_pro",".kicad_dru"):
            if ext in base["input_files"]:
                self.include(initial/("board"+ext),base["input_files"][ext])
        for filename in ("loads.json","checks.json","fixed.json","roles.json"):
            self.include(Path("data")/board/filename,base["sources"][filename])
        self.include(Path("installed")/key/"checks.json")

    def layout(self,key,label,branch,expected=None):
        if not REF.fullmatch(branch):
            raise ValueError("invalid branch name")
        board,=KEY.fullmatch(key).groups()
        root=Path(branch)
        if root.parts[1] not in (board,key):
            raise ValueError("wrong group")
        row,drc=checked(root)
        source=read(Path("checks")/key/"start/stats.json")
        if (row["board"]!=board or row["contract_sha256"]!=source["contract_sha256"]
                or row["sources"]!=source["sources"] or expected and expected!=row["refilled_sha256"]):
            raise ValueError("changed example, netlist or conditions")
        for name in ("board.kicad_pcb","stats.json","audit.json","drc.json"):
            self.include(root/name)
        for ext in row["project_sha256"]:
            self.include(root/("board"+ext))
        samples=[row["dc"][p] for p in ("0.5","0.25")]
        warnings=sum(v["severity"]=="warning" for v in drc["violations"])
        self.index.append(dict(key=key,label=label,path=branch+"/board.kicad_pcb",
            status="checked",opens=row["opens"],errors=sum(row["errors"].values()),
            warnings=warnings,ignored=len(drc["ignored_checks"]),
            verified_sha256=row["refilled_sha256"],loss_coarse_W=samples[0]["sum_probe_loss_W"],
            loss_fine_W=samples[1]["sum_probe_loss_W"],
            drop_fine_V=max(r["drop_V"] for r in samples[1]["nets"].values())))

    def finish(self,guide=GUIDE):
        buffer=io.StringIO(newline="")
        writer=csv.DictWriter(buffer,fieldnames=list(dict.fromkeys(k for row in self.index for k in row)))
        writer.writeheader()
        writer.writerows(self.index)
        self.add("index.csv",buffer.getvalue().encode())
        self.add("README.md",guide.encode())
        self.add("portable-paths.json",encoded(self.substitutions))
        self.add("SHA256SUMS","".join(f"{h}  {n}\n" for n,h in sorted(self.hashes.items())).encode())


def examples(target,b):
    with (target/"examples.csv").open(encoding="utf-8",newline="") as f:
        rows=list(csv.DictReader(f))
    names={"buck5-211","analog1-347","down1-347","usb1-211"}
    if names!={r["key"] for r in rows}:
        raise ValueError("need all four examples")
    for key in sorted(names):
        b.original(key)
        slug=key.split("-")[0]+"-review"
        b.add("images/"+slug+".png",(target/(slug+".png")).read_bytes())
    b.add("examples.csv",(target/"examples.csv").read_bytes())
    for r in rows:
        if r.get("unavailable"):
            if (not REF.fullmatch(r["branch"]) or not (Path(r["branch"])/"failed.json").is_file()):
                raise ValueError("missing evidence for unavailable layout")
            b.index.append(dict(key=r["key"],label=r["label"],status="no layout"))
            continue
        b.layout(r["key"],r["label"],r["branch"],r["sha256"])
        if float(r["loss_fine_W"])!=b.index[-1]["loss_fine_W"]:
            raise ValueError("example loss changed")
    for key in ("down1-347","usb1-211"):
        for label in ("input","trial-01","trial-02"):
            b.layout(key,"Second round "+label,"repeats/"+key+"/"+label)


def campaign(b,folder):
    starts=read(Path("starts.json"))
    with (folder/"outcomes.csv").open(encoding="utf-8",newline="") as f:
        rows=list(csv.DictReader(f))
    methods=("ordinary","driver1","driver2","driver2alt","program6","projected","real3","released")
    expected={(k,m) for k,r in starts.items() if r.get("source") for m in methods}
    for r in rows:
        if r["arm"] not in methods:
            continue
        key,label=r["key"],r["arm"]
        expected.remove((key,label))
        if r["complete"]!="True":
            raise ValueError("not a complete campaign")
        if key not in b.seen_keys:
            b.original(key)
            board=starts[key]["board"]
            b.layout(key,"Original","checks/"+key+"/start")
            ref="checks/"+board+"/human"
            if read(Path(ref)/"stats.json")["clean"]:
                b.layout(key,"Human",ref)
            else:
                b.index.append(dict(key=key,label="Human",status="flagged"))
            b.seen_keys.add(key)
        if r["failure"]:
            b.index.append(dict(key=key,label=label,status=r["failure"]))
            continue
        branch=r["realized_branch"]
        b.layout(key,label,"checks/"+key+"/"+branch)
        if float(r["probe_W"])!=b.index[-1]["loss_fine_W"]:
            raise ValueError("changed metric or candidate")
    if expected:
        raise ValueError("missing starts or methods")
    for p in (folder/"outcomes.csv",folder/"outcomes.json",Path("ledger/usage.csv"),
              Path("effects/effects.csv"),Path("effects/effects.json"),Path("effects/contributions.json")):
        b.add("measurements/"+p.name,p.read_bytes())


def export(target,output,scores=None):
    tmp=output.with_suffix(".tmp")
    if output.exists() or tmp.exists():
        raise ValueError("choose a fresh output")
    tmp.touch(exist_ok=False)
    try:
        with ZipFile(tmp,"w") as archive:
            b=Bundle(archive)
            examples(target,b)
            if scores:
                campaign(b,scores)
            b.finish()
        with ZipFile(tmp) as archive:
            if (archive.testzip() or set(archive.namelist())!=set(b.hashes)
                    or any(sha256(archive.read(n)).hexdigest()!=v for n,v in b.hashes.items())):
                raise ValueError("corrupt archive")
        tmp.replace(output)
    finally:
        tmp.unlink(missing_ok=True)
    print(output.name,output.stat().st_size,sha(output))
    print(len(b.hashes),"files",sum(n.endswith(".kicad_pcb") for n in b.hashes),
          "boards",len(b.substitutions),"portable path replacements")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("examples",type=Path)
    p.add_argument("output",type=Path)
    p.add_argument("--scores",type=Path)
    opt=p.parse_args()
    export(opt.examples,opt.output,opt.scores)
