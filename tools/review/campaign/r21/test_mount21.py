# SPDX-License-Identifier: GPL-3.0-or-later
from types import SimpleNamespace as Item
from unittest import TestCase
from mount21 import mounting


class MountIdentification(TestCase):
    def test_punctuation_in_library_or_value(self):
        for name in ("MOUNT-HOLE", "Mounting_Hole", "mounting hole", "Mounting.Hole.M3"):
            for lib, value in ((name, "Mechanical"), ("Vendor:Footprint", name)):
                with self.subTest(lib=lib, value=value):
                    fp = Item(lib_id=lib, value=value, pads=[Item(net="")])
                    self.assertTrue(mounting(fp))

    def test_no_automatic_override_for_connected_or_padless_parts(self):
        for nets in ((), ("GND",), ("", "Earth")):
            with self.subTest(nets=nets):
                fp = Item(lib_id="Mounting_Hole", value="M3", pads=[Item(net=n) for n in nets])
                self.assertFalse(mounting(fp))

    def test_unconnected_pad_is_not_sufficient(self):
        fp = Item(lib_id="Button", value="Jumper", pads=[Item(net=None)])
        self.assertFalse(mounting(fp))

