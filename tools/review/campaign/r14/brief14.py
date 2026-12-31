# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent one-shot prompt ablation. Same sealed neutral problem, additional skill text."""
from pathlib import Path
from argparse import ArgumentParser
import seed10
import run14


def main(runner, work, spool, skill, collect):
    jobs = run14.inputs(runner)
    advice = skill.read_text(encoding="utf8").partition("# First placement\n")[2].strip()
    if not advice:
        raise ValueError("missing first placement note")
    seed10.TASK += "\n" + advice + "\n\n"
    if not collect:
        prompts = {}
        for key,j in jobs.items():
            blank = runner/"common/jobs"/key/"problem.json"
            path = work/"jobs"/key/"problem.json"
            path.parent.mkdir(exist_ok=False,parents=True)
            path.write_bytes(blank.read_bytes())
            if seed10.sha(path)!=j["identity"]:
                raise ValueError("different start")
            prompts[key]=seed10.question(seed10.read(path))
        seed10.save(work/"inputs.json",jobs)
        seed10.save(work/"note.json",dict(skill_sha256=seed10.sha(skill)))
        seed10.emit(spool,prompts)
    else:
        if (seed10.read(work/"inputs.json")!=jobs or
                seed10.read(work/"note.json")["skill_sha256"]!=seed10.sha(skill)):
            raise ValueError("changed brief")
        seed10.collect(work,spool)


if __name__=="__main__":
    ap=ArgumentParser()
    for name in ("runner","work","spool","skill"):
        ap.add_argument(name,type=Path)
    ap.add_argument("--collect",action="store_true")
    main(**vars(ap.parse_args()))
