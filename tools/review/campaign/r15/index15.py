# SPDX-License-Identifier: GPL-3.0-or-later
"""Portable, script-free view of each decision, including all attempts."""
from argparse import ArgumentParser
from pathlib import Path
from base64 import b64encode
from html import escape
from collections import Counter
import csv

from assess15 import BOARDS,SEEDS

AXES={"dc_W":"Copper loss","max_drop_V":"Voltage drop","concentration_A_mm2":"Concentration",
      "loop_H":"Drive loop","copper_mutual_H":"Magnetic pickup","victim_F":"Receiver C",
      "world_F":"Exterior C","thermal_rise_K":"Board rise"}
NAMES={"raw":"Astra 1","retry":"Astra 2","fit":"R14 1","hybrid":"R14 2","capacity":"R15 1",
       "capacity2":"R15 2","human":"Human*"}
STYLE="""body{margin:3% auto;padding:0 3%;max-width:1440px;background:#edf3f4;color:#12323b;
font:17px/1.45 system-ui,sans-serif}p{max-width:80ch}h1{font-size:clamp(30px,4vw,60px);
line-height:1.14;letter-spacing:-.03em}section{background:white;border-radius:12px;
margin:20px 0;padding:2%}h2,h3{margin:.5em 0}details{margin-top:1em}summary{cursor:pointer}
img{width:100%;height:auto}table{border-collapse:collapse;width:100%;font-size:15px}
td,th{text-align:left;padding:9px;border-bottom:1px solid #cedee0;min-width:110px}
div{overflow:auto}a{color:#06655c;margin-right:18px}strong{color:#075f5a}
.missing,.unresolved,.empty,.unopposed{color:#65797c;font-size:14px}
.separated{font-weight:bold;color:#05695b}nav{padding:1em 0}small{color:#435760}"""


def table(lines):
    return '<div><table>'+''.join(lines)+'</table></div>'


def page(root,boards=BOARDS,seeds=SEEDS,edition=15,diagnostic=()):
    current,previous=f"R{edition}",f"R{edition-1}"
    names={k:v.replace("R15",current).replace("R14",previous) for k,v in NAMES.items()}
    with (root/"analysis/leaders.csv").open() as f:
        decisions=list(csv.DictReader(f))
    with (root/"analysis/axes.csv").open() as f:
        scores=list(csv.DictReader(f))
    out=['<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" '
         f'content="width=device-width,initial-scale=1"><title>{current} • Paired layouts</title><style>'+STYLE+
         f'</style><body><small>HASLAMPCB &nbsp; / &nbsp; {current} &nbsp; / &nbsp; PLACEMENT</small>'
         '<h1>Where did earlier physics help?</h1><p>Four circuits, two starts per circuit. Each method '
         'keeps both attempts. The first placement request is shared. Separate revisions see only their own feedback. '
         'The unit of generalization is the circuit.</p>',
         '<nav>'+''.join(f'<a href="#{b}">{b.title()}</a>' for b in boards)+'</nav>']
    if diagnostic:
        out.append('<section><h2>Installed-layer diagnostic</h2><p>'
                   +', '.join(b.title() for b in diagnostic)
                   +' use an independent comparison of enabled copper layers. The original strict '
                    'checker held those layouts because a native save dropped disabled layer declarations. '
                    'This separate view does not promote them into the primary score.</p></section>')
    out.append(f'<section><h2>{current} against each alternative</h2><p>Each cell shows the number of paired starts '
               f'with a lower or higher {current} value. The rest include overlap, conflicting methods, missing evidence '
               'and failed routes. The best value can come from either drawing on each axis.</p>')
    lines=[f'<tr><th>Quantity</th><th>vs Astra</th><th>vs {previous}</th><th>vs Human*</th></tr>']
    for axis,title in AXES.items():
        cells=[]
        for name in ("Astra",previous,"as_saved"):
            c=Counter(x["decision"] for x in scores if x["right"]==name and x["axis"].split("/")[0]==axis)
            if sum(c.values())!=len(boards)*len(seeds):
                raise ValueError("incomplete experiment")
            cells.append(f'<td><strong>{c["lower"]} lower</strong> · {c["higher"]} higher</td>')
        lines.append('<tr><th>'+title+'</th>'+''.join(cells)+'</tr>')
    out.extend([table(lines),'<p>* Human originals passed as submitted. Check each panel for refill eligibility. '
                'Changed fills are conditional references. Both seeds reuse the same human drawing.</p>'
                '<p>Every highlighted result requires nonoverlapping ranges and agreement across the required methods. '
                'These are simulated tests at imposed loads. Magnetic transfer and exterior capacitance are indicators '
                'of coupling, not radiated emissions measurements. Heat sensitivity cannot replace missing primary heat results.</p></section>'])
    for b in boards:
        out.append(f'<section id="{b}"><h2>{b.title()}</h2>'
                   '<p>Leaders across both attempts and the original. The number after a method is its attempt. '
                   'A shared drawing lists all its labels. Expand either start to inspect the routes.</p>')
        lines=['<tr><th>Quantity</th>'+''.join(f'<th>Start {s}</th>' for s in seeds)+'</tr>']
        for axis,title in AXES.items():
            cells=[]
            for s in seeds:
                r,=[r for r in decisions if r["scope"]=="as_saved" and r["board"]==b and
                    r["seed"]==str(s) and r["axis"].split("/")[0]==axis]
                result=" / ".join(names[k] for k in r["winners"].split()) or r["status"]
                cells.append(f'<td class="{r["status"]}">{escape(result)}</td>')
            lines.append('<tr><th>'+title+'</th>'+''.join(cells)+'</tr>')
        out.append(table(lines))
        for s in seeds:
            out.append(f'<details><summary>Start {s} · both attempts</summary>')
            for phase in (1,2):
                image=root/"boards"/f"{b}-{s}-{phase}.png"
                data=b64encode(image.read_bytes()).decode("ascii")
                out.append(f'<img alt="{b} {s} attempt {phase}" src="data:image/png;base64,{data}">')
            out.append('</details>')
        out.append('</section>')
    return "\n".join(out+['</body></html>'])


if __name__=="__main__":
    p=ArgumentParser()
    p.add_argument("root",type=Path)
    args=p.parse_args()
    (args.root.parent/"R15-winners.html").write_text(page(args.root),encoding="utf8")
