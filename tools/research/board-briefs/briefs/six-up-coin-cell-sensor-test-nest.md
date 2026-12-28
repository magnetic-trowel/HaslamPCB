# Test bed for six coin-cell sensors at a time

Two of us make a battery room sensor, a few hundred a month, tested by hand with clip leads. We want the board under the pin plate: lay in six units, shut the lid, and within 90 seconds each nest shows green or red.

Each unit runs off 3.0 V, with 3 V logic, and has ten test pads in two rows of five, 2.54 mm pitch both ways. Seen from above your board, front edge nearest you, the rows run front to back, listed from the front:

- left: battery plus, ground, SWDIO, SWCLK, reset
- right: its own 1.8 V rail, ground, serial TX, serial RX, button

The sockets for the spring pins solder straight into your board, so positions must be dead right. Nests are three across at 40 mm centres and two deep at 55 mm. Each unit's red/green/blue LED faces down, 10 mm behind the rearmost pads on the block's centreline, about 12 mm above your board.

For each unit, in order:

- power it, load 256 kB of firmware over SWD
- check the 1.8 V rail to 2 %
- pull the button line to ground
- check each LED colour lights and is right
- send it to sleep over serial and prove it draws under 3 µA, to within 0.2 µA

The sleep test is the one that matters. A bad unit draws 8 µA, which takes years off the cell. While loading it pulls up to 100 mA, and it must not reset when you switch between the two measurements. Our lash-up passed bad units because a trickle got in through the programming and serial wires, unseen by the meter.

If a unit has a solder short across the battery pads, that nest goes red and the other five carry on.

A Windows laptop on USB logs the results and supplies the firmware, but power comes from a 5 V, 3 A plug pack. The lid has a switch, and no pin should be live with it open. Pass lights go along the front edge, clear of the lid.

Units get dropped in crooked, so expect static and wrong contacts. We make the plate and lid. How you measure is up to you.
