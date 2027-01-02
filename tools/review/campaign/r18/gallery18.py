# SPDX-License-Identifier: GPL-3.0-or-later
"""Bundle the independently graded sheets as one offline, script-free document."""
from argparse import ArgumentParser
import csv
from html import escape
from base64 import b64encode
from pathlib import Path
from results18 import BOARDS, SEEDS


def join(root):
    parent=root.parent
    def image(name,caption):
        raw=(root/(name+".png")).read_bytes()
        assert raw.startswith(b"\x89PNG")
        return f'<img loading="lazy" alt="{caption}" src="data:image/png;base64,{b64encode(raw).decode()}">'
    doc=(parent/"R18-winners.html").read_text(encoding="utf8")
    start=doc.index("<h1>")
    end=doc.index("<nav>",start)
    intro="""<h1>What changed on the same draft?</h1>
<p>Four circuits, two starts each. Compare objectives individually. The two starts share one published human reference per circuit. A refill change makes a published layout conditional. Codec’s original failed the separate geometry check and is excluded from wins.</p>
<p>Each first placement comes from Astra 6.3. On the revisions, the model sees
a common R17 draft and native feedback. R17 and R18 each try a local revision without
a second model call. Both versions then try the combined and balanced copper variants on
their respective revisions. These are additional opportunities. The table reports
independent leaders among available drawings. The portable skill does not know these
rankings during selection.</p>
<p>Of eight starts, two unaided and eight per assisted version passed.
Of eight revisions, six unaided and eight per assisted version passed.
Open connections, DRC errors and mechanical failures exclude a layout. Missing field data never count as a win.</p>"""
    intro+=image("leaders-all","Common draft leaders, including copper edits and human originals")
    intro+='<details><summary>All copper directions and uncertainty</summary>'+image(
        "copper/copper-directions","Saved edits against parent and one another")+"</details>"
    with (root/"selection.csv").open() as stream:
        checks=list(csv.DictReader(stream))
    intro+='<section><h2>What the skill would inspect first</h2><p>Each portfolio includes the draft and both sets of revised drawings and copper edits. The skill used local measurements alone. A hold or failed handoff means no selection. This table uses the frozen run. Columns compare the first inspection to the common draft using independent fields.</p>'
    intro+='<table><tr><th>Start</th><th>First inspection</th><th>Loss</th><th>Self L</th><th>Pickup</th><th>Victim C</th><th>Rise</th></tr>'
    for b in BOARDS:
        for s in SEEDS:
            rows={r["axis"].split("/")[0]:r for r in checks if r["board"]==b and r["seed"]==str(s) and r["opponent"]=="fit"}
            choice=rows["dc_W"]["first"]
            intro+=f'<tr><th>{b.title()} {s}</th><td>{escape(choice or rows["dc_W"]["state"])}</td>'
            for axis in ("dc_W","loop_H","copper_mutual_H","victim_F","thermal_rise_K"):
                result=rows[axis]["decision"] if choice else "—"
                intro+=f'<td>{escape(result)}</td>'
            intro+="</tr>"
    intro+="</table></section>"
    for b in BOARDS:
        intro+=f'<details><summary>{b.title()} • Human, Astra and assisted choices</summary>'
        for s in SEEDS:
            for kind in ("loss","pickup"):
                intro+=image(f"direct/{b}-{s}-{kind}",f"{b} {s} {kind} leaders")
        intro+='</details>'
        intro+=f'<details><summary>{b.title()} • Copper comparisons at both starts</summary>'
        for s in SEEDS:
            intro+=image(f"copper/{b}-{s}",f"{b} {s} copper edits")
        intro+='</details>'
    intro+='<h2>Placement and rerouting only</h2><p>The tables below exclude the copper edits. They pool the first drawing and the shared-draft revision per label. A best result on each axis can come from a different drawing. This is a menu comparison, not a sequential run.</p>'
    doc=doc[:start]+intro+doc[end:]
    assert doc.count("data:image/png;base64,")==42 and "<script" not in doc.lower()
    (parent/"R18-gallery.html").write_text(doc,encoding="utf8")


if __name__=="__main__":
    parser=ArgumentParser()
    parser.add_argument("root",type=Path)
    join(parser.parse_args().root)
