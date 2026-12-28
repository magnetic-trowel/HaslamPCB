# Drop-in replacement for the OM345 wideband amplifier hybrid

The OM345 is a five-pin resin-dipped amplifier hybrid that Marconi used everywhere in its 1980s and 90s signal generators and radio test sets. They fail in numbers and good ones are scarce. I repair these instruments and want a small board that solders into the original holes and works in any position.

What the host gives you is fixed. Pins are in a single row at 2.54 mm: input, common, common, supply, output, in that order. The supply is 12 V, 10.8 to 13.2 V, switched on and off by relays in some instruments. The original draws 11 to 12 mA and I want to stay at or below 13 mA. Source and load are nominally 75 ohms. The original is 14 mm wide, 8 mm high above the seating plane and 3 mm thick, and it stands upright among neighbours and screening cans; I could live with 4 mm of thickness and 10 mm of height.

Electrical targets, in 75 ohms at 12 V, with the pins seated in a test board that has a solid ground:

| | |
|---|---|
| Gain | 12 dB, +/-1 dB from 40 to 860 MHz, no more than 3 dB down at 1 GHz |
| Reverse isolation | 22 dB at 100 MHz, 19 dB at 860 MHz, or better |
| Output at 1 dB compression | +3 dBm or more at 240 MHz |
| Noise figure | 5.5 dB or better |
| Match | about 2:1 at the input, 1.5:1 at the output |

The usual substitute is a Darlington gain block with a resistor, and it is why I'm asking. Its gain curve looks right, and it passes self-test in a frequency counter. But starved to 12 mA it compresses about 6 dB sooner than the hybrid, which shows as harmonics and distorted AM in a signal generator, and a radio test set's counter goes unsteady on strong signals with more than 50 % AM. Its reverse isolation is also over 4 dB worse. That matters where the module buffers an oscillator ahead of the amplitude modulator, because whatever leaks backwards pulls the oscillator.

The original is one bipolar RF transistor with feedback. Whatever you use must be in current production. Be careful with a very fast modern transistor: it has plenty of gain at several gigahertz, the common connection reaches the host's ground through two thin pins several millimetres long, and I can't promise what impedance it sees at either end up there. It must not oscillate in any host, with any passive source or load, hot or cold.

Most originals die because one bias resistor goes open, so give the bias parts an easy life. The operating point should hold from 0 to 60 °C inside a warm instrument and across normal transistor gain spread, with no selecting or trimming. Check whether your input and output need to block DC: I can't guarantee every host has its own capacitors.

The pins have to fit the holes the old flat leads came out of, roughly 0.5 mm wide, and survive being soldered in by hand without dropping off the board. Mark pin 1 clearly. I'll order a hundred or so at a time, in a panel, on two layers if that gets there. Board thickness and whether both faces are used are up to you.
