# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline plates from the independently graded, saved physical designs."""
from pathlib import Path
from html import escape
import base64
import sys


def make(root):
    cards=[]
    def image(rel):
        p=root/(rel+".png")
        data=p.read_bytes()
        if not data.startswith(b"\x89PNG") or p in cards:
            raise ValueError(rel)
        cards.append(p)
        return f'<img alt="{escape(rel)}" loading="lazy" src="data:image/png;base64,{base64.b64encode(data).decode()}">'
    def group(title,*items):
        return "<details><summary>"+escape(title)+"</summary>"+"".join(image(s) for s in items)+"</details>"
    boards=[
        ("balancer","Switching balancer","One of two starts produced an eligible routed parent. Compare the current-setting node against switching-loop inductance. This is the two-layer control."),
        ("radio","CC1101 radio","The receiver here is the digital clock. RF matching and antenna performance remain unknown. The published project ignores a copper-edge check."),
        ("indicators","LED line driver","Compare power distribution, logic pickup and current concentration. The supplemental plane trials preserve the fit's outer traces and part positions."),
        ("atten","RF attenuator","Local supply pulse only. Both original attempts left a supply pad open. Both Astra revisions closed the board. Check the copper-edge warnings."),
        ("modem","LoRa modem","All automatic layouts were held on mechanical identity in the primary comparison. Supplemental mounting-hole and plane studies do not award a human comparison.")]
    parts=['''<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>HaslamPCB R20 · Paired layouts</title><style>
body{margin:auto;background:#eff5f5;color:#122f40;font:17px/1.5 system-ui;max-width:1650px;padding:2% 3%}
h1,h2{line-height:1.14} h2{border-top:1px solid #8bb6bc;padding-top:.8em;margin-top:1.7em}
p{max-width:86ch} img{display:block;width:100%;margin:14px auto} details{background:white;padding:10px 13px;margin:.5em 0}
a,summary{font-weight:650;color:#076768;cursor:pointer}a{margin-right:14px}
</style><h1>Where does the hybrid help?</h1>
<p>Five new designs. Two starts each. All 60 primary opportunities are recorded, including failed attempts. Of 43 submissions, 19 passed the independent gates, representing 11 distinct placements across seven starts.</p>
<p>The first plate for each start compares copper loss. Open the additional plates for other objectives, alternatives and blank starts. These are best available options per metric. R20 retains prior eligible families. A menu leader need not be the automatic selection or the best choice for a particular application.</p>
<p>Simulation only. Loads and probes are imposed. The results measure board conductors, not total converter efficiency, antenna performance, emissions compliance or production readiness. See the evidence tables for missing coverage and warnings.</p><nav>''']
    parts.extend(f'<a href="#{b}">{title}</a>' for b,title,_ in boards)
    parts.append('<a href="#other">Other comparisons</a></nav>')
    for b,title,note in boards:
        parts.append(f'<h2 id="{b}">{title}</h2><p>{note}</p>')
        for s in (37217,81533):
            name=f"{b}-{s}"
            parts.append(image(f"copper/{name}-loss"))
            if (root/f"copper/{name}-retry-growth.png").exists():
                parts.append(image(f"copper/{name}-retry-growth"))
            parts.append(group(f"Every eligible family and edit · {s}","copper/"+name))
            parts.append(group(f"Before copper optimization · {s}",f"both-{b}/{name}-paired",f"both-{b}/{name}-paired-second"))
            if b in ("modem","indicators"):
                parts.append(group(f"Supplementary layer experiment · {s}",f"planes/{name}-planes"))
    parts.append('<h2 id="other">Other comparisons</h2>')
    for path in sorted(root.rglob("*.png")):
        if path not in cards and "gallery" not in path.parts and (
                "copper" in path.parts or "return-widths" in path.parts or path.parent.name.startswith("independent-")):
            parts.append(group(path.stem.replace("-"," "),path.relative_to(root).with_suffix("").as_posix()))
    parts.append("</html>")
    dest=root.parent/"R20-gallery.html"
    with dest.open("x",encoding="utf8") as f:
        f.write("\n".join(parts))
    print(len(cards),dest.stat().st_size)


if __name__=="__main__":
    make(Path(sys.argv[1]))
