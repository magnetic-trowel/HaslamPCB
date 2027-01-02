# SPDX-License-Identifier: GPL-3.0-or-later
"""Hardware identities are independent of electrical netlist terminal names."""
from types import SimpleNamespace as Record
from unittest import TestCase
from aliases19 import aliases, translate, mechanics
from corpus.start9 import free_parts


def part(key, net="", kind="thru_hole", number="1", lock=True, ref="REF**"):
    pad=Record(kind=kind,net=net,number=number,drill=.5)
    return Record(uuid=key,ref=ref,locked=lock,pads=[pad])


class Anchors(TestCase):
    def test_mechanical_instances_are_held_separately(self):
        b=Record(footprints=[part("cccceeff"),part("abcdef22"),part("33333333","S",lock=False,ref="R1")])
        fixed=mechanics.anchor_parts(b)
        self.assertEqual(set(fixed),{"@uuid:cccceeff","@uuid:abcdef22"})
        self.assertEqual([f.ref for f in free_parts(b,fixed)],["R1"])
        table=aliases(b)
        self.assertEqual(len(table),2)
        self.assertEqual(len(set(v[1] for v in table.values())),2)
        self.assertEqual(aliases(Record(footprints=b.footprints[::-1])),table)

    def test_only_reference_property_changes(self):
        b=Record(footprints=[part("12345678"),part("abcdef22")])
        raw=b'(kicad_pcb\r\n\t(footprint "a" (uuid "abcdef22") (property "Reference" "REF**") (at 3 4))\r\n\t(footprint "b" (uuid "12345678") (property "Reference" "REF**") (at 8 2))\r\n)'
        table=aliases(b)
        new=translate(raw,table)
        self.assertEqual(new,raw.replace(b"REF**",b"HABCDEF22",1).replace(b"REF**",b"H12345678"))
        self.assertEqual(translate(new,{k:(b,a) for k,(a,b) in table.items()}),raw)
        with self.assertRaises(ValueError):
            translate(raw.replace(b"12345678",b"22222222"),table)

    def test_no_alias_for_electrical_or_colliding_hardware(self):
        with self.assertRaises(ValueError):
            aliases(Record(footprints=[part("cccceeff","GND"),part("abcdef22")]))
        with self.assertRaises(ValueError):
            aliases(Record(footprints=[part("12345678"),part("12345678-ffff")]))
        with self.assertRaises(ValueError):
            aliases(Record(footprints=[part("12345678"),part("12345678")]))
