# SPDX-License-Identifier: GPL-3.0-or-later
"""Portable evidence gallery. Never rank proposals by a hidden utility."""
from pathlib import Path
from html import escape
import base64
import csv
import sys

TITLES = {"socket":"Regulator socket", "edge":"M.2 interface",
          "camera":"Camera interposer", "video":"Video interface and boost supply"}
LABELS = {"raw":"First Astra", "fit":"R20 fit", "capacity":"Prewired",
          "hybrid":"R20 evolution", "retry":"Unaided revision", "capacity2":"R21 coached"}
SEEDS = ("41843","79357")


def sensitivity(root, board):
    """Show common method envelopes only. A range is not a confidence interval."""
    from collections import defaultdict
    grouped = defaultdict(list)
    for filename in ("mount-contact","host-contact","refit-contact","contact-audit"):
        path = root/"data"/(filename+".csv")
        if not path.exists():
            continue
        with path.open() as f:
            for r in csv.DictReader(f):
                if r["board"]!=board or r["assay"]!="contact" or not r["loss_W"]:
                    continue
                key = r["study"],r["seed"],r["arm"]
                if key[0] in ("both-"+board,"independent-host-video","independent-mount-camera",
                              "independent-refit-video"):
                    grouped[key].append(r)
    blocks=[]
    for study in sorted({q[0] for q in grouped}):
        if study=="both-camera":
            continue
        label={"independent-mount-camera":"Corrected mounts",
               "independent-host-video":"Complete parts library",
               "independent-refit-video":"Refitted layouts only"}.get(study,"Original host")
        blocks.append("<h3>"+label+" · DC sensitivity (µW)</h3><div><table><tr><th>Seed</th>")
        labels={"human":"Human",**LABELS}
        blocks.extend("<th>"+v+"</th>" for v in labels.values())
        blocks.append("</tr>")
        for seed in SEEDS:
            blocks.append("<tr><th>"+seed+"</th>")
            for arm in labels:
                rows=grouped[study,seed,arm]
                methods={r["method"] for r in rows}
                cell="—"
                if methods=={"land","wall","overlay_land","overlay_wall"} and len(rows)==4:
                    low=min(float(r["low_W"]) for r in rows)*1e6
                    high=max(float(r["high_W"]) for r in rows)*1e6
                    cell=f"{low:.1f}–{high:.1f}"
                blocks.append("<td>"+cell+"</td>")
            blocks.append("</tr>")
        blocks.append("</table></div>")
    if blocks:
        blocks.append("<p>Supplemental contact-resolved finite-volume ranges across four methods. "
                      "Only measured conductors under the specified load. A dash means no complete "
                      "comparison in this cohort. Keep different host versions separate.</p>")
    return "".join(blocks)


def make(root):
    with (root/"paired-gates.csv").open() as f:
        gates = {(r["board"],r["seed"],r["arm"]):r for r in csv.DictReader(f)}
    with (root/"paired-actions.csv").open() as f:
        briefs = {(r["board"],r["seed"]):r for r in csv.DictReader(f)}
    used = set()
    def image(p):
        png=p.read_bytes()
        if not png.startswith(b"\x89PNG") or p in used:
            raise ValueError(p)
        used.add(p)
        return (f'<img alt="{escape(p.stem)}" loading="lazy" src="data:image/png;base64,'
                +base64.b64encode(png).decode()+'">')
    def detail(p):
        return "<details><summary>"+escape(p.stem.replace("-"," "))+"</summary>"+image(p)+"</details>"
    def state(r):
        if r["strict"]=="True":
            return '<td class="pass">Passed</td>'
        if r["anchors"]=="False":
            return '<td>Mount moved</td>'
        return '<td>Held</td>' if r["submitted"]=="True" else '<td>Absent</td>'

    parts = ['''<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>HaslamPCB R21 · Paired layouts</title><style>
body{margin:auto;background:#f2f6f5;color:#122f40;font:17px/1.5 system-ui;max-width:1680px;padding:2% 3%}
h1,h2{line-height:1.14} h2{border-top:1px solid #8bb6bc;padding-top:.8em;margin-top:1.7em}
p{max-width:85ch}img{display:block;width:100%;margin:14px auto}
details{background:white;padding:10px 13px;margin:.5em 0}a,summary{font-weight:650;color:#076768;cursor:pointer}
a{margin-right:14px}div{overflow:auto}table{border-collapse:collapse;width:100%;background:white}
th,td{text-align:left;padding:8px;border:1px solid #d1e2de}td.pass{background:#c6eee2;color:#0a554c}
</style><h1>Does physics feedback improve placement?</h1>
<p>Four new four-layer boards. Two starts per design. Tables show independent gates before copper edits.
Held means a saved submission failed at least one gate. Absent includes skipped and failed attempts.
A pass alone does not establish field convergence.</p>
<p>Compare the two Astra revisions on the same starting draft. Other panels show what later copper edits can add.
Different objectives can favor different designs. A retrospective menu leader need not be the automatic recommendation.</p>
<p>Simulation only. A saved human layout is a conditional reference. The loads and probes test board conductors.
No total product efficiency, signal-integrity qualification, emissions compliance or production approval is implied.</p><nav>''']
    parts.extend(f'<a href="#{b}">{title}</a>' for b,title in TITLES.items())
    parts.append('</nav>')
    plates = sorted(p for p in root.rglob("*.png") if "gallery" not in p.parts)
    for b,title in TITLES.items():
        parts.append(f'<h2 id="{b}">{title}</h2><div><table><tr><th>Seed</th><th>Advice</th>')
        parts.extend(f"<th>{name}</th>" for name in LABELS.values())
        parts.append("</tr>")
        for s in SEEDS:
            brief = briefs.get((b,s),{})
            info = ("Measured" if brief.get("measured")=="True" else
                    "Geometry" if brief.get("brief")=="True" else "None")
            parts.append(f"<tr><th>{s}</th><td>{info}</td>")
            parts.extend(state(gates[b,s,a]) for a in LABELS)
            parts.append("</tr>")
        parts.append("</table></div>")
        parts.append(sensitivity(root,b))
        if b=="socket":
            parts.append(image(root/"socket-comparison.png"))
        if b=="video":
            parts.append(image(root/"video-loops.png"))
        if b=="video" and (root/"recovery/video-recovered.png").exists():
            parts.append(detail(root/"recovery/video-recovered.png"))
        for s in SEEDS:
            name = f"{b}-{s}"
            matches=[p for p in plates if p.stem.startswith(name) and p not in used]
            parts.append(f"<h3>Start {s}</h3>")
            if not matches:
                raise ValueError("Missing visual evidence for "+name)
            suffix={"socket":"-combined-pair","video":"-refined-loss","edge":"-paired"}.get(b,"-loss")
            lead=next((p for p in matches if p.stem==name+suffix),matches[0])
            if b=="camera" and (root/f"independent-matched-camera/{name}-paired-second.png").exists():
                lead=root/f"independent-matched-camera/{name}-paired-second.png"
                parts.append("<p>Corrected-mount diagnostic. The original Camera starts remain disqualified.</p>")
            parts.append(image(lead))
            parts.extend(detail(p) for p in matches if p!=lead)
    parts.append("<h2>Copper comparisons across boards</h2>")
    parts.extend(detail(p) for p in plates if p not in used)
    parts.append("</html>")
    dest=root.parent/"R21-gallery.html"
    with dest.open("x",encoding="utf8") as f:
        f.write("\n".join(parts))
    print(len(used),dest.stat().st_size)


if __name__=="__main__":
    make(Path(sys.argv[1]))
