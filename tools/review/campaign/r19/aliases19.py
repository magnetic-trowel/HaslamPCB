# SPDX-License-Identifier: GPL-3.0-or-later
"""Give only already isolated, held duplicate hardware stable names before any layout."""
from pathlib import Path
from argparse import ArgumentParser
import shutil

from experiment9 import read,save,sha
from sources12 import verify,capture
from corpus.identity9 import physical,fingerprint
from haslam.stage import mechanics
from haslam.board.kicad_file import load
from haslam.route.critical_write import _blocks,_uuid_of


def aliases(board):
    parts=mechanics._parts(board)
    table={}
    taken={f.ref for f in board.footprints}
    for key,f in parts.items():
        if key==f.ref:
            continue
        if key!="@uuid:"+f.uuid or any(p.net for p in f.pads):
            raise ValueError("connected or unknown duplicate")
        name="H"+f.uuid[:8].upper()
        if name in taken:
            raise ValueError("hardware alias collision")
        taken.add(name)
        table[f.uuid]=(f.ref,name)
    return table


def translate(raw,table):
    text=raw.decode("utf8")
    todo=dict(table)
    for _,a,b in reversed(_blocks(text,("footprint",))):
        block=text[a:b]
        uid=_uuid_of(block)
        if uid not in todo:
            continue
        old,new=todo.pop(uid)
        token='(property "Reference" "'+old+'"'
        if block.count(token)!=1:
            raise ValueError("unexpected reference")
        text=text[:a]+block.replace(token,'(property "Reference" "'+new+'"')+text[b:]
    if todo:
        raise ValueError("alias not applied")
    return text.encode("utf8")


def enroll(before,after):
    pins=verify(before)
    public=read(before/"public.json")
    folders={}
    ledger={}
    after.mkdir()
    for spec in public:
        board=spec["name"]
        src=Path(spec["data"])
        target=(after/"data"/board).resolve()
        shutil.copytree(src,target,ignore=shutil.ignore_patterns("fixed.json","reset.json"))
        fixed=read(src/"fixed.json")
        table=aliases(load(src/"human.kicad_pcb"))
        ledger[board]=dict(table=table,original=pins[board]["original"])
        for name in ("human","reference","start"):
            p=target/(name+".kicad_pcb")
            raw=p.read_bytes()
            if aliases(load(p))!=table:
                raise ValueError("mechanical identity changed")
            updated=translate(raw,table)
            if translate(updated,{u:(b,a) for u,(a,b) in table.items()})!=raw:
                raise ValueError("irreversible change")
            p.write_bytes(updated)
            if fingerprint(physical(p))!=pins[board]["pins"]:
                raise ValueError("changed terminals")
        for uid,(_,alias) in table.items():
            fixed[alias]=fixed.pop("@uuid:"+uid)
        if set(fixed)!=set(mechanics.anchor_parts(load(target/"start.kicad_pcb"))):
            raise ValueError("changed anchors")
        reset=read(src/"reset.json")
        reset.update(fixed=fixed,original=sha(target/"human.kicad_pcb"),start=sha(target/"start.kicad_pcb"))
        save(target/"fixed.json",fixed)
        save(target/"reset.json",reset)
        pins[board].update(inputs=capture(target),original=reset["original"])
        spec["data"]=folders[board]=str(target)
    save(after/"public.json",public)
    save(after/"inputs.json",folders)
    save(after/"pins.json",pins)
    save(after/"aliases.json",ledger)
    verify(after)
    print(sha(after/"pins.json"),sha(after/"aliases.json"))


if __name__=="__main__":
    p=ArgumentParser()
    p.add_argument("before",type=Path)
    p.add_argument("after",type=Path)
    a=p.parse_args()
    enroll(a.before,a.after)
