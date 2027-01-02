# SPDX-License-Identifier: GPL-3.0-or-later
"""Join unchanged paired PEEC observations to a separate, signed contact refinement."""
from argparse import ArgumentParser
from pathlib import Path

from copper21 import BOARDS, HERE, PLAN, check, digest, packet, read, stamp, verify_plan
from copper_lock21 import snapshot
from copper_rails21 import CONTACTS, extract, field_scope, write
from copper_rail_readback21 import table


def levels(points):
    return " ".join(map(str,sorted({key[0] for key in points})))


def measure(root, folder):
    from grade_contacts import COARSE, g, identity, l
    work=root/"clean"
    plan=read(work/"plan/fieldplan.json")
    check(stamp(work/"plan/fieldplan.json")==PLAN,"wrong measurement plan")
    trials=table(folder,"trials")
    for board in BOARDS:
        study=work/("edit-"+board)
        judge=packet(study/"judgments.json")
        check(judge["fieldplan"]==plan["sha256"] and
              judge["manifest"]==read(study/"manifest.json")["manifest_sha256"],"wrong field study")
        records={(r["seed"],r["arm"]):r for r in judge["records"]}
        native={(r["seed"],r["arm"]):(r,q) for r,q in g.frozen(study,study/"audit.json")}
        for row in trials:
            if row["board"]!=board:
                continue
            role=row["arm"]
            p=dict(board=board,seed=row["seed"],arm=role,job=row["job"],saved=row["saved"],
                   physical=row["physical"],eligible=row["usable"],status="ineligible",scope="")
            if row["usable"]!="True":
                yield p
                continue
            key=(int(row["seed"]),role)
            raw,seat=native[key]
            chosen=records[key]
            check(chosen["job"]==row["job"]==seat["job"] and
                  chosen["file_sha"]==row["saved"] and chosen["artifact_sha"]==row["artifact"]
                  and (role=="human" or chosen["strict"]), "different registered candidate")
            p["scope"]=field_scope(chosen)
            ref=identity(raw,seat,study,work/"plan")
            if not ref:
                yield dict(p,status="missing original FV")
                continue
            binding,prior=ref
            extra=work/"contacts"/(l.digest(binding)+".json")
            p.update(source="as saved" if role=="human" else "native",
                     primary_receipt=binding["primary"],refinement_key=l.digest(binding),
                     primary_mm=" ".join(map(str,prior["pitches_mm"])))
            if not extra.is_file():
                yield dict(p,status="missing refinement")
                continue
            p["contact_receipt"]=stamp(extra)
            loads={n:v["injection_A"] for n,v in prior["rails"].items()}
            p["load_sha256"]=digest(loads)
            measurements=extract(study,chosen,plan,(raw,seat),loads,include_submitted=True)
            peec=measurements.get(("primary","peec"),{})
            refined=[measurements.get(("refined",tag)) for tag in CONTACTS]
            if peec:
                p.update(paired_mm=levels(peec),
                         peec_receipts=" ".join(peec[k]["sha256"] for k in sorted(peec)))
            if all(refined):
                shape=refined[0]
                check(all(r.keys()==shape.keys() for r in refined)
                      and {k[0] for k in shape}=={COARSE[board],prior["pitches_mm"][-1]},
                      "not the declared contact refinement")
                p.update(contact_mm=levels(shape),phases=" ".join(
                    f"{x},{y}" for x,y in sorted({k[1:] for k in shape})))
            for tag,pts in zip(("peec",*CONTACTS),[peec,*refined],strict=True):
                if not pts:
                    continue
                vals=[1e6*x["total"] for x in pts.values()]
                p[tag+"_low_uW"]=min(vals)
                p[tag+"_high_uW"]=max(vals)
                p[tag+"_samples"]=len(vals)
            p["status"]="complete" if peec and all(refined) else (
                "missing paired PEEC" if not peec else "incomplete refined FV")
            yield p


if __name__=="__main__":
    from copper_refined_readback21 import derive
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    parser.add_argument("out",type=Path)
    args=parser.parse_args()
    root=args.root.resolve()
    verify_plan(root)
    check(snapshot(root/"copper")==read(HERE/"copper-lock21.json"),"unsealed prospect")
    rows=list(measure(root,args.out))
    write(args.out/"copper-refined-loss.csv",rows)
    for category,data in derive(args.out).items():
        write(args.out/f"copper-refined-{category}.csv",data)
    for category,data in derive(args.out,contact_only=True).items():
        write(args.out/f"copper-contact-only-{category}.csv",data)
    from collections import Counter
    print("Contact refinement, supplementary only",dict(Counter(r["status"] for r in rows)))
