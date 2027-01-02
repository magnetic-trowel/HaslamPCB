# SPDX-License-Identifier: GPL-3.0-or-later
"""Small offline reader for R14. Bind the narrative to the checked experiment."""

from argparse import ArgumentParser
from base64 import b64encode
from collections import Counter
from hashlib import sha256
from html import escape
from pathlib import Path

from report14 import CSS, PRIMARY, SMALL, LARGE, SEEDS, numbers, result, rows, table

# This reader describes specific measured boards. A substitute view or
# changed cohort requires rechecking both the numbers and the captions.
SOURCES={
    "primary-gates":"49843304422783c9c6b3016909c2f01cbfdaccbd30366e14fe0717aec0a27bfa",
    "arm-cost":"bb017c89a5bf67e0c024a87d676a8018eedb0ba1629a82147d67da74209a8af2",
    "graded-cohorts":"331b0b187b0010bcc5f4f074cb6d9a946cd384292878ac5c3a849f9b1a26009a",
    "comparison/axes":"38968a0147e92c23d68310ad53a55fb1959e0f208982343f8f3215dcdbaa4d30",
    "joint/counts":"e493e84b9ec82e7f38b34aff88f197ac498667157551b4221dd3ba0f30be6800",
    "leaders":"b550613ad66b5edc1c85ae9c4a155a55d697e63330102b7846183d11b9ac878a",
    "common/geometry":"788c891c48e428a9df86c4b0838fb949a6e8c51d9d70ebff86f1ad8d872da547",
    "post-edit/cases":"a3298ecac330e24399e9b8b7eccce51960dd1f70e0b781ef534e69524b4e5ee7",
    "thermal/updated/pairs":"5b5383e7d352187a508c1c45be7e3587aceb273813919dedb41538f316100aac",
}
PLATES=(
 ("sockets","00cf436247017d9a6e197e9832bd46358435037dbb6f40ae12f4157fbe8791cd",
  "Sockets","R14 saves loss and reduces magnetic transfer",
  "Among these revisions R14 lowered loss by about 64% against Astra. Astra had the lowest "
  "drive inductance and R13 the least coupling to the named receiver. The original lacks "
  "the common host's ground pour. All four drawings passed the strict geometry checks."),
 ("lights","d17d981d41dc8d2e5649192cc74a2f138c1c7f85ef8cd8335710c968638d1222",
  "Lights","The human copper conducts more efficiently",
  "The published board as saved had the lowest loss and least current concentration. "
  "R14 shortened the drive loop. The human fill changed under the host refill. "
  "This conclusion is conditional on the copper as supplied."),
 ("clip-reverse","721623383053e74babfb568839c343348cbcf9006875d7f816e4675cfc348c5d",
  "Clip","R13 reduces receiver coupling by nearly a factor of ten",
  "The R13 and R14 revisions have overlapping loss intervals. Receiver coupling "
  "falls from 34.3 fF on R14 to about 3.5 fF on R13. R14 has lower DC sensing "
  "error. The original as saved has even less receiver coupling."),
 ("alternative-rails","5ca9dd661f2dadedf5dd4498e7112d46ab4661de8ebaca27402dff29ba32c9f0",
  "Rails","R14 conducts well but adds shared resistance",
  "In this separate matched-grid test the two loss models favor R14. R13 has "
  "about 10.7 nH of drive inductance and 1.7 µΩ of shared resistance. R14 has "
  "16.1 nH and 50.5 µΩ. Astra has a lower predicted board temperature rise. "
  "This follow-up cannot replace a missing primary result."),
 ("chime-fields","466aad15828230730f62c60a164f2332daf0bbee23bdf0a57fdf180758ae7f61",
  "Chime","Astra protects the sensitive circuit",
  "Read across the top row. The shared assisted choice roughly halves copper loss "
  "but increases simulated magnetic pickup from 0.43–0.70 mV to 5.99–6.17 mV. "
  "Compare the lower row separately. This is a supplemental simulation with "
  "specified excitation. The original human PCB failed the mechanical check."),
 ("routed-lights","6d7a20ff25fd1544f2bc02ca492a07f079bb8ba84e520fcb1892675bca1fc426",
  "Routed edit","More copper can increase receiver coupling",
  "In a separate study the default edit shared by R13 and R14 lowered loss on "
  "20 of 26 routed drafts. Six lacked support. This Lights example starts from "
  "the first R14 route at a different seed. The middle options reduce current "
  "concentration and make the electrical tradeoff visible. Keep the parent."),
 ("leaders","fd49f82fce3b20851f062f7924cc8598bb5e154dbae13220a32a02807f292fcf",
  "All starts","A leader on each measured quantity",
  "Only eligible drawings enter. A separated loss leader emerged on twelve of "
  "24 starts. R14 alone led eight times, R13 twice and Astra once. One leader "
  "was shared. Two starts overlapped, two were unopposed and eight lacked "
  "measurements. Each column is an independent question about the same boards."),
 ("budget","b6c02b7ce5119704e559f01da6f06a2831f9a667dba88acea0b008d33980f57c",
  "Budget","How long until the first acceptable option?",
  "This replays completion times. Every arm gets two opportunities and can keep "
  "the first result. R13 reached 18 working routes faster. R14 reached 23 faster. "
  "Costs include the model and local pipeline. Independent grading is separate."),
)

STYLE="""
body{max-width:1210px}h1{max-width:23ch}p{max-width:78ch}
nav{display:flex;gap:.4em;flex-wrap:wrap;margin:1em 0}
nav a{background:#dfefea;padding:.3em .65em;text-decoration:none}
nav a:hover,nav a:focus{outline:2px solid #116660}
section{margin:3em 0;border-top:1px solid #8aa7a6;padding-top:1.5em}
section h2{margin:.1em 0 .4em}section img{max-height:98vh;object-fit:contain}
figcaption{font-size:.9em;color:#39535d}figure{margin:0}
.top{float:right;font-size:.85em} .lead{font-size:1.13em;line-height:1.55}
@media print{body{font-size:11pt;background:white;padding:0}
nav,.top{display:none}section{break-before:page;border:none;margin:0;padding:0}
section img{max-height:70vh} .wide{overflow:visible}td,th{white-space:normal;padding:5px}
h1{font-size:26pt}h2{font-size:17pt}tr,figure{break-inside:avoid}table{font-size:9pt}}
"""


def bound(path,digest):
    content=path.read_bytes()
    if sha256(content).hexdigest()!=digest:
        raise ValueError("recheck the caption for "+path.name)
    return content


def scores(directory):
    for k,v in SOURCES.items():
        bound(directory/"data"/(k+".csv"),v)
    def data(key):
        return rows(directory/"data"/(key+".csv"))
    gates=result(data("primary-gates"))
    cost=data("arm-cost")
    body=[]
    for name,(arm,_) in PRIMARY.items():
        c,=[r for r in cost if r["scope"]=="all" and r["method"]==name and r["opportunities"]=="2"]
        first=sum(gates[b,str(s),arm] for b in LARGE|SMALL for s in SEEDS)
        body.append([name,f"{first}/24",f"{numbers(gates,name,SMALL)}/12",
                     f"{numbers(gates,name,LARGE)}/12",f"<b>{numbers(gates,name,LARGE|SMALL)}/24</b>",
                     f'{float(c["mean_s"]):.0f} s',f'{int(c["gross"]):,}',
                     f'{int(c["peak_KiB"])/1024:.0f} MiB'])
    yield table(["Arm","First pass","Simple","Complex","Either pass","Mean / start",
                 "Gross tokens","Peak stage"],body)
    axes=data("comparison/axes")
    body=[]
    for key,label in (("dc_W","Copper loss"),("concentration_A_mm2","Current concentration"),
                      ("loop_H","Drive inductance"),("copper_mutual_H","Magnetic transfer"),
                      ("shared_ohm","Shared return"),("victim_F","Receiver coupling"),
                      ("thermal_rise_K","Board rise")):
        line=[label]
        for rival in ("Astra","R13","human","as_saved"):
            v=Counter(r["decision"] for r in axes if r["phase"]=="both" and
                      r["axis"].partition("/")[0]==key and r["left"]=="R14" and r["right"]==rival)
            if sum(v.values())!=24:
                raise ValueError("missing comparison")
            line.append(f'{v["lower"]} / {v["higher"]} / {24-v["lower"]-v["higher"]}')
        body.append(line)
    yield "<p><b>Each cell gives R14 lower / higher / no decision.</b> The last number includes mixed "
    yield ("directions, ties, absent measurements and missing pairs. As saved includes strict originals. "
           "Only Sockets had matched primary loss evidence with a strict human reference.</p>")
    yield table(["Quantity","vs Astra","vs R13","vs strict human","vs human as saved"],body)


def page(directory):
    yield """<!doctype html><html lang="en"><head><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1">
    <meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'; base-uri 'none'">
    <title>HaslamPCB R14 · Layout comparisons</title>"""
    yield "<style>"+CSS+STYLE+"</style></head><body id='start'>"
    yield """<small>HASLAMPCB &nbsp; / &nbsp; R14 &nbsp; · &nbsp; EIGHT CIRCUITS &nbsp; · &nbsp; THREE STARTS EACH</small>
    <h1>Which layout would you build?</h1>
    <p class="lead"><b>R14 delivered a valid route on every start.</b> The two assisted
    workflows improved on unaided Astra 6.3. The extra R14 success over R13 failed to
    reproduce on four repeats. Lower loss can come with more pickup.</p>"""
    yield "<nav>"+"".join(f'<a href="#{k}">{escape(s)}</a>' for k,_,s,*_ in PLATES)+"</nav>"
    yield """<p>Each author receives the same initial model placement on a blank board, a common
    router and one revision. Independent checks require connectivity, mechanical fit,
    native DRC and stable refill. All eight circuit graphs were absent from earlier
    campaign entries. Starts on one circuit share a reference board. Gross tokens
    charge shared calls to each method. Human effort is unknown.</p>"""
    yield from scores(directory)
    yield """<p>A quantity compares each method's best available range. Different
    drawings can supply different minima. One R14 drawing beat every eligible Astra
    layout for both loss and magnetic transfer on five starts. No reverse case
    passed that joint test. Field checks use simulated loads, switching edges
    and board heat, with no hardware calibration. Each original was clean as
    saved. Three passed all gates. Plane policies differ.</p>"""
    for name,digest,label,title,note in PLATES:
        image=bound(directory/"shortlist"/(name+".png"),digest)
        yield f'<section id="{name}"><a class="top" href="#start">Back to results</a>'
        yield f'<small>{escape(label)}</small><h2>{escape(title)}</h2><p>{escape(note)}</p>'
        yield (f'<figure><img alt="{escape(title)}" loading="lazy" src="data:image/png;base64,'+
               b64encode(image).decode("ascii")+'"></figure></section>')
    yield """<p>Keep the best original and request an alternative when loop geometry
    or receiver coupling matters. Of 84 distinct clean drawings, 41 had all nine
    primary objectives. All three apparently dominated choices had a supported
    electrical advantage when electrostatic coupling was added. Thermal rise
    is a board estimate. Transfer and capacitance indicate susceptibility,
    with no measured EMI or device performance implied.</p>
    <p class="sub">Local results for the R14 paired benchmark. The 0.12.8 offline
    reviewer includes later thermal improvements tested on saved inputs.
    No additional routing credit was assigned for that replay.</p>
    </body></html>"""


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("directory",type=Path)
    p.add_argument("out",type=Path)
    a=p.parse_args()
    if a.out.suffix!=".html" or a.out.resolve().is_relative_to(a.directory.resolve()):
        raise ValueError("place the self-contained page outside the evidence directory")
    content="\n".join(page(a.directory)).encode("utf8")
    a.out.write_bytes(content)
    print(len(content),"bytes",sha256(content).hexdigest())
