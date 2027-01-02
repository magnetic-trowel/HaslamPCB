# SPDX-License-Identifier: GPL-3.0-or-later
"""Export deidentified figures and interval tables from a complete invocation."""
import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote
import gates12 as gate


def copy(study,out):
    if not (study/"complete").is_file():
        raise ValueError("awaiting all independent checks")
    gallery=study/"gallery"
    out.mkdir(exist_ok=True,parents=True)
    for f in gallery.rglob("*"):
        if f.is_dir():
            continue
        data=f.read_text()
        clean=data.replace("http://","").replace("https://","")
        if re.search(r"(?i)([a-z]:[\\/]|/(?:home|mnt|users|root|tmp)/|@gmail|@hotmail|@outlook)",clean):
            raise ValueError("review private paths before export")
        if f.suffix==".html":
            for link in re.findall(r"""(?:src|href)=['"]([^'"]+)['"]""",data):
                target=(f.parent/unquote(link.split("#")[0])).resolve()
                if not target.is_relative_to(gallery.resolve()) or not target.exists():
                    raise ValueError("unresolved gallery item")
    shutil.copytree(gallery,out/"gallery",dirs_exist_ok=True)
    if (study/"plates").is_dir():
        shutil.copytree(study/"plates",out,dirs_exist_ok=True)
    else:
        records=gate.readpacket(study/"judgments.json")["records"]
        labels=list(dict.fromkeys(r["arm"] for r in records))
        controls=[k for k in ("human","parent") if k in labels]
        agendas=[k for k in labels if k not in controls]
        groups=[agendas[i:i+4] for i in range(0,len(agendas),4)]
        for index,group in enumerate(groups):
            subprocess.run([sys.executable,Path(__file__).with_name("grade14.py"),
                            "plates",study,out/f"panel-{index+1}","--display",
                            *controls,*group],check=True)
    for file in ("heat.csv","intervals.csv"):
        if (study/file).is_file():
            shutil.copyfile(study/file,out/file)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("study",type=Path)
    p.add_argument("out",type=Path)
    args=p.parse_args()
    copy(args.study,args.out)
