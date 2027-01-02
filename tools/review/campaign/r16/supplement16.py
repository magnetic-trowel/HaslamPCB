# SPDX-License-Identifier: GPL-3.0-or-later
"""Optional fine-grid comparison. Never changes the preregistered scores."""
from argparse import ArgumentParser
from pathlib import Path
from combined16 import rows
from results16 import SEEDS,group,probes,HERE,write
from assess15 import paired,trial


def supplement(root,out):
    folder=out/"both-sampler"
    terminal=rows(folder/"terminal-diagnostic.csv")
    finite=rows(folder/"fv-active.csv")
    output=[]
    for seed in SEEDS:
        roster=group(root/"grade/both-sampler",seed)
        for name,r in roster.items():
            if not r["strict"]:
                continue
            q=paired(r)
            axes=q["axes"]
            seen=set()
            for record in terminal+finite:
                if int(record["seed"])!=seed or record["arm"]!=name:
                    continue
                if record["job"]!=r["job"]:
                    raise ValueError("mismatched job")
                k,m=record["key"],record["method"]
                if "probe1" in record:
                    if record["artifact"]!=r["artifact_sha"] or sorted([float(record["pitch1"]),float(record["pitch2"])])!=sorted(q["probe_mm"]):
                        raise ValueError("different geometry or mesh")
                elif record["complete"]!="True" or record["sha256"]!=r["file_sha"]:
                    raise ValueError("incomplete FV")
                if (k,m) in seen:
                    raise ValueError("duplicate probe")
                seen.add((k,m))
                v={a:float(record[a]) for a in ("low","median","high")}
                v["count"]=int(record["count"])
                if m in axes.get(k,{}) and v!=axes[k][m]:
                    raise ValueError("conflicting primary evidence")
                axes.setdefault(k,{})[m]=v
            r["fv_mm"]=[.15,.125]
        scores,_=trial(roster,"sampler",seed,labels=probes("sampler",HERE,16),current="R16",previous="R15")
        for row in scores:
            if row["axis"].partition("/")[0] not in ("dc_W","max_drop_V","thermal_rise_K","copper_mutual_H","loop_H"):
                continue
            output.append(dict(row,scope="diagnostic only"))
    write(out/"sampler-supplement.csv",output)
    for row in output:
        if row["right"] in ("R15","Astra","human") and row["axis"]=="dc_W":
            print(row["seed"],row["right"],row["decision"],row["left_mid"],row["right_mid"])


if __name__=="__main__":
    p=ArgumentParser()
    p.add_argument("root",type=Path)
    p.add_argument("out",type=Path)
    supplement(**vars(p.parse_args()))
