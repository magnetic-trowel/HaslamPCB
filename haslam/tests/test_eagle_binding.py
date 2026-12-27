# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""No KiCad executable needed for source and terminal binding checks."""
import pytest
from haslam.board import eagle

BRD="""<eagle><drawing><board>
<elements><element name="U7" library="d" package="SOT"/><element name="L3" library="d" package="SOT"/></elements>
<signals><signal name="line"><contactref element="U7" pad="1"/><contactref element="L3" pad="1"/></signal></signals>
</board></drawing></eagle>"""
SCH="""<eagle><drawing><schematic>
<libraries><library name="d"><devicesets><deviceset name="chip"><devices>
<device package="SOT"><connects><connect gate="g" pin="SW" pad="1 2"/></connects></device>
</devices></deviceset></devicesets></library></libraries>
<parts><part name="U7" library="d" deviceset="chip"/><part name="L3" library="d" deviceset="chip"/></parts>
<sheets><sheet><nets><net name="line"><segment><pinref part="U7" gate="g" pin="SW"/>
<pinref part="L3" gate="g" pin="SW"/></segment></net></nets></sheet></sheets>
</schematic></drawing></eagle>"""
PCB="""(kicad_pcb
  (footprint "d:SOT" (property "Reference" "L3")
    (pad "1" smd rect (net "line")))
  (footprint "d:SOT" (property "Reference" "U7")
    (pad "1" smd rect (net "line"))
    (pad "2" smd rect))
)"""


def test_checked_import_preserves_everything_except_missing_functions(tmp_path):
    a,b=tmp_path/"a.brd",tmp_path/"a.sch"
    a.write_text(BRD)
    b.write_text(SCH)
    pins=eagle.source_pins(a,b)
    assert eagle.reference(pins)==[("U7","L3","line")]
    labelled=eagle.annotate(PCB,pins)
    assert labelled.count("(pinfunction")==2
    assert labelled.replace(' (pinfunction "SW")','')==PCB
    assert eagle.annotate(labelled,pins)==labelled
    for change in (PCB.replace("line","GND"),PCB.replace("L3","L1"),labelled.replace("SW","GND")):
        with pytest.raises(ValueError):
            eagle.annotate(change,pins)
    b.write_text(SCH.replace("line","GND"))
    with pytest.raises(ValueError,match="disagree"):
        eagle.source_pins(a,b)
