# SPDX-License-Identifier: GPL-3.0-or-later
"""Self-contained evidence gallery. No scripts or external resources."""
from pathlib import Path
import sys
import base64
from html import escape


def gallery(root):
    def picture(name):
        data=(root/(name+".png")).read_bytes()
        if not data.startswith(b"\x89PNG"):
            raise ValueError(name)
        return f'<img alt="{escape(name)}" loading="lazy" src="data:image/png;base64,{base64.b64encode(data).decode()}">'
    html=["""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>HaslamPCB · R19 independent comparisons</title>
<style>
body{color:#15303d;background:#f1f6f5;font:17px/1.55 system-ui;margin:auto;padding:2% 3%;max-width:1750px}
img{width:100%;display:block;margin:16px 0} summary,a{cursor:pointer;font-weight:650;color:#075f60}
a{margin-right:18px}h1,h2{line-height:1.17}h2{margin-top:2em;border-top:1px solid #9cb5b4;padding-top:.8em}
p{max-width:85ch}details{padding:9px 12px;background:#fff;margin:.45em 0}
</style><h1>Which placements improved with copper?</h1>
<p>Four unseen circuits, two router seeds per circuit. Each author draft is shared.
The same two copper edits are available to each qualifying routed parent.
Select a family below to see all drawings and individual objectives.</p>
<p>These are independent solver comparisons. Best available options
can change with the objective. The larger R19 menu includes R18.
The frozen offline screen withheld all six joint decisions. Two Dimmer
starts lacked a shared draft. Missing and overlapping results confer no win.</p>
<nav><a href="#pfet">Load switch</a><a href="#sensors">Sensors</a>
<a href="#dimmer">Dimmer</a><a href="#bridge">Audio bridge</a><a href="#recovery">Recovery</a></nav>""",
          picture("copper/copper-directions"),'<details><summary>Compare each edit to its own parent</summary>',
          picture("copper/copper-effects"),'</details>']
    for b,title,note in [
        ("pfet","Load switch","0.8 A stress case. The published board uses its saved fill."),
        ("sensors","Four-layer sensor board","The published reference uses a ground and supply plane. Generated layouts assigned both inner planes to ground."),
        ("dimmer","LED dimmer","1.15 A load. Both literal retries started blank. See the separate recovery experiment below."),
        ("bridge","Audio bridge","A 0.37 A channel drive plus a 0.06 A supply load. Check sensitive input coupling as well as conduction.")]:
        html.append(f'<h2 id="{b}">{title}</h2><p>{note}</p>')
        if b in ("bridge","dimmer"):
            html.append("<p>Human reference on mechanical hold. It is excluded from the ranking.</p>")
        for s in (29021,65413):
            key=f"{b}-{s}"
            html.extend([picture(f"copper/{key}-loss"),
                         f'<details><summary>All routed families and edits · {s}</summary>',
                         picture("copper/"+key),'</details>',
                         f'<details><summary>First placements and revisions before copper · {s}</summary>',
                         picture(f"both-{b}/{key}-paired"),picture(f"both-{b}/{key}-paired-second"),
                         '</details>'])
    html.append("""<h2 id="recovery">Dimmer after the placement fix</h2>
<p>Post-observation diagnostic. Both seeds now have valid shared drafts.
A fresh author response and a deterministic revision were requested for each.
Do not pool these results with the original panel.</p>""")
    for s in (29021,65413):
        name=f"copper/recovery/dimmer-{s}"
        html.extend([picture(name+"-loss"),'<details><summary>All recovery options</summary>',
                     picture(name),'</details>'])
    html.append("</html>")
    (root.parent/"R19-gallery.html").write_text("\n".join(html),encoding="utf8")


if __name__=="__main__":
    gallery(Path(sys.argv[1]))
