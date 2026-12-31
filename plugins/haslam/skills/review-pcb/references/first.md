<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# First placement

Plan in free space. Mark fixed bodies, mating approaches, cutouts and
through-holes on both faces. Reserve a bay for each large or pin-dense
part before fitting small parts. Keep useful space between bays for
the bus or power path that actually has to cross there.

Start each bay at the pins. Rotate the package so banks face their
destinations in compatible pin order. Put each bypass across its own supply
and return pins with room to escape both. Keep the outgoing and returning
pulsed paths close. Leave spreading room for loaded rails without making a
fast switching node broad. Keep the first high-impedance connection short
and out of the switching corridor. Leave room for paired return vias where
they help. Avoid putting another pad directly in a required exit.

Check the arithmetic before submitting. Footprint anchors can sit at a pad
or off the body. Rotate all four corners of each local bounds rectangle
about the anchor, then translate. Check extrema on **each** face, including
rear pads of through-hole parts. For adjacent bodies compare the actual
edges, leave clearance for assembly and route access, then check the
opposite edge of any part you moved. If a bay is tight, turn or move its
cluster together. Keep interfaces fixed and place every movable part.
