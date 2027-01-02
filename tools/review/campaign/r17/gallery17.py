# SPDX-License-Identifier: GPL-3.0-or-later
"""Bundle the independently graded sheets as one offline, script-free document."""
from argparse import ArgumentParser
from base64 import b64encode
from pathlib import Path
from results17 import BOARDS, SEEDS


def join(root):
    parent=root.parent
    def image(name,caption):
        raw=(root/(name+".png")).read_bytes()
        assert raw.startswith(b"\x89PNG")
        return f'<img loading="lazy" alt="{caption}" src="data:image/png;base64,{b64encode(raw).decode()}">'
    doc=(parent/"R17-winners.html").read_text(encoding="utf8")
    start=doc.index("<h1>")
    end=doc.index("<nav>",start)
    intro="""<h1>What changed on the same draft?</h1>
<p>Four circuits, two starts each. R16’s combined copper led on loss and voltage drop in seven starts. R17’s new balanced option led on both in the eighth.
The two starts share one published human reference per circuit. A change of fill after
native save makes the original a conditional reference.</p>
<p>Each first placement comes from Astra 6.3. On the revisions, the model sees
a common R16 draft. The unaided model gets native feedback, the R16-assisted
model also gets the review, and R17 tries local changes without a second model call.
The two copper options keep the R16 draft's placement. R17 can stage both.</p>
<p>Of eight starts, seven unaided and eight assisted first drawings passed.
Of eight revisions, five unaided and eight per assisted version passed.
All sixteen copper edits passed. Opens, DRC errors and failed mechanical checks
exclude a drawing. Missing field data never count as a win.</p>"""
    intro+=image("leaders-all","Common draft leaders, including copper edits and human originals")
    intro+='<details><summary>All copper directions and uncertainty</summary>'+image(
        "copper/copper-directions","Saved edits against parent and one another")+"</details>"
    for b in BOARDS:
        intro+=f'<details><summary>{b.title()} • Copper comparisons at both starts</summary>'
        for s in SEEDS:
            intro+=image(f"copper/{b}-{s}",f"{b} {s} copper edits")
        intro+='</details>'
    intro+='<h2>Placement and rerouting only</h2><p>The tables below exclude the copper edits. They pool the first drawing and the shared-draft revision per label. A best result on each axis can come from a different drawing. This is a menu comparison, not a sequential run.</p>'
    doc=doc[:start]+intro+doc[end:]
    assert doc.count("data:image/png;base64,")==26 and "<script" not in doc.lower()
    (parent/"R17-gallery.html").write_text(doc,encoding="utf8")


if __name__=="__main__":
    parser=ArgumentParser()
    parser.add_argument("root",type=Path)
    join(parser.parse_args().root)
