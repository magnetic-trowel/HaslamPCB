# Spark generator for a small wire-EDM machine

This machine stops too often. It is a converted 3D printer cutting aluminium and steel under deionised water with 0.25 mm brass wire. The present generator is a capacitor, a resistor and one MOSFET. When the wire touches the work it either breaks the wire or kills the MOSFET, and we lose the job.

I want a board that runs from a 48 to 80 V, 5 A supply:

- peak current settable from 2 to 20 A
- on-time 1 to 10 µs, up to 60 kHz
- average supply current never over 5 A

It must judge every pulse as open, spark or short, and end a short before it does harm. The leads to the gap are about a metre long, so expect a microhenry: a dead short at 80 V passes 20 A in a quarter of a microsecond. A gap shorted for an hour must damage nothing.

The motion controller needs three isolated signals, 3.3 or 5 V: advance, slow down, back off. Its display already glitches when we cut, so keep our noise out of that cable.

Settings by USB or knobs. Wet hands are near the wire: an open lid switch must stop the output in hardware and leave the gap below 10 V within a second.

Fan cooling is available. Screw terminals, please, and lights that tell me what tripped.
