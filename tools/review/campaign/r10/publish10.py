# SPDX-License-Identifier: GPL-3.0-or-later
"""Publish a small, path-free paired result. No drawings or model messages."""
from argparse import ArgumentParser
from collections import Counter
import hashlib
import json
from pathlib import Path
from statistics import median


def read(path):
    return json.loads(path.read_bytes())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def summary(packet,ledger_path):
    data=read(packet)
    ledger=read(ledger_path)
    if ledger["audit_sha256"]!=data["source_sha256"] or data.get("all_alternatives"):
        raise ValueError("expected a selected-endpoint packet")
    output = dict(schema="haslam.r10.drawing-summary/1",
        source=dict(ballot=ledger["audit_sha256"],ledger=sha(ledger_path),endpoints=sha(packet)),
        cost={},comparison={},starts=[])
    def compact(row):
        cost=row["cost"]
        def mean(k):
            return round(cost[k]["mean"],2)
        return dict(attempts=row["attempts"],mean_input=mean("input_tokens"),
                    mean_cached=mean("cached_input_tokens"),mean_output=mean("output_tokens"),
                    mean_local_s=mean("local_s"),mean_model_s=mean("model_s"),
                    mean_cpu_s=mean("cpu_s"),max_worker_MiB=round(cost["peak_stage_MiB"]["max"],2))
    for k in ("native","hybrid","hybridblind","hybrid1","literal1"):
        if k in ledger["summary"]:
            output["cost"][k]=compact(ledger["summary"][k])
    if ledger["cases"].keys()!=data["cases"].keys():
        raise ValueError("different cases")
    def loss(row):
        return {k:[round(r[q]*1e3,7) for q in ("low","median","high")]
                for k,r in row["axes"]["dc_W"].items() if k in ("land","wall","peec")}
    cases = data["cases"]
    for key,case in sorted(cases.items()):
        row = dict(board=case["board"],seed=case["seed"],choices={},dc_mW={},change={})
        for name in ("native","hybrid","hybridblind"):
            r=case["arms"][name]
            if not r["strict"] or ledger["cases"][key][name]["choice"]!=r["choice"]:
                raise ValueError("table requires every final selection eligible")
            row["choices"][name]=r["choice"]
            row["dc_mW"][name]=loss(r)
            if name!="native":
                basis=case["comparisons"][name+"-vs-native"]
                row["change"][name]=dict(direction=basis["direction"],outcome=basis["outcome"],
                                           switching_subtotal=basis.get("subtotal"))
        output["starts"].append(row)
    for arm in ("hybrid","hybridblind"):
        delta={}
        counter={}
        totals={}
        outcomes=Counter()
        for key,case in cases.items():
            record=case["comparisons"][arm+"-vs-native"]
            outcomes[record["outcome"]]+=1
            for axis,direction in record["direction"].items():
                counter.setdefault(axis.partition("/")[0],Counter())[direction]+=1
            for scenario,direction in (record.get("subtotal") or {}).items():
                totals.setdefault(scenario,Counter())[direction]+=1
            def estimate(name):
                return case["arms"][name]["axes"]["dc_W"]
            delta[key]={k:100*(estimate(arm)[k]["median"]/estimate("native")[k]["median"]-1)
                        for k in ("peec","land","wall")}
        families=set(v["board"] for v in cases.values())
        loo=[median(delta[k]["peec"] for k,v in cases.items() if v["board"]!=f) for f in families]
        output["comparison"][arm]=dict(outcomes=outcomes,directions=counter,
            switching_subtotal=totals,
            median_dc_percent={m:round(median(v[m] for v in delta.values()),4)
                               for m in ("peec","land","wall")},
            leave_one_circuit_out_peec_pct=[round(f(loo),4) for f in (min,max)])
    return output


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    for k in ("endpoints","ledger","output"):
        p.add_argument(k,type=Path)
    a=p.parse_args()
    result=summary(a.endpoints,a.ledger)
    a.output.write_text(json.dumps(result,sort_keys=True,indent=2,allow_nan=False)+"\n",encoding="utf8")
    print(json.dumps(result["comparison"]["hybrid"],sort_keys=True))
