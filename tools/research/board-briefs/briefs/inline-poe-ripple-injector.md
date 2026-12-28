# Inline box that adds known ripple to a powered Ethernet line

The 2.4 GHz modulation quality of an outdoor access point gets worse on a cheap PoE injector and recovers on a linear supply, and nobody can say why. We want to put a box in the cable, add known ripple, and watch the radio. This is a student project: design review is in five weeks, and there is about 60 euros a board for three boards.

An RJ45 goes in from the injector or switch, another goes out to the access point. The link must still run gigabit through the box and 2 m of cable each side. Power is 44 to 57 V at up to 0.6 A, on either pair set because our two sources differ. A jumper for that is fine. PoE detection must still work with the box in line.

A bench generator (50 ohm, BNC) supplies the waveform and an amplifier on the board supplies the muscle. A switch picks one of two modes:

- **Between the power conductors**, plus against minus.
- **Common to all eight wires**, relative to the chassis, which I'll strap to the access point's ground.

In both, we want up to 1 V peak to peak from 10 kHz to 1 MHz, and 0.3 V up to 5 MHz, into a loop of 25 ohms or more. Into a heavier load it may sag, as long as nothing suffers. The two must stay apart: at least 20 dB less of the unwanted mode up to 1 MHz, or we'd blame the wrong thing.

Two more BNCs go to a scope: the injected voltage actually on the line, and the ripple current. 10 % accuracy is enough.

The amplifier runs from a 12 V wall adapter. Remember that the generator and scope are earthed while the PoE line floats, so nothing may quietly tie one side of the 48 V to earth.

The part I don't know how to do is the magnetics. They carry the full DC and still have to work at 10 kHz, and data pairs run through the same box. Hot-plugging the cable will also kick something back into the amplifier.

Two or four layers, if it fits a hand-sized metal box. No microcontroller needed.
