# Plug-in replacement for the U180 hybrid in a 3458A voltmeter

U180, the ceramic converter hybrid, has drifted in two of our calibration lab's six 3458A voltmeters, and nobody sells spares. I need a plug-in board; we will fit a socket.

U180 steers precision currents into the integrator. I'll accept 0.13 ppm noise at 100 line cycles (a good original manages 0.07) and want linearity within 0.1 ppm on the 10 V range.

**Fit.** Pins are on a 2.54 mm grid. Odd pins 1 to 63 form a square ring, nine per side, counter-clockwise from above with corners at 1, 17, 33 and 49. Each even pin is directly outside the odd pin before it (2 on the 1-16 side, 18 on the 17-32 side). The raised board can extend past the outer pins by 22 mm on the 1-16 side, 5 mm on 17-32, 1.5 mm on 33-48 and 19 mm on 49-64, but leave out a 20 x 15 mm corner beyond pin 17 and 12 x 3 mm beyond pin 49. The cover is 20 mm above the host board.

**Supplies and references**
- 49: 5 V logic. 52 and 53: switch supply, about +4.4 V and -0.6 V.
- 4, 8, 64: +12 V reference. 10, 14: -12 V reference.
- 57, 58: analog ground. 1, 5, 7, 12, 17, 20, 22, 30, 34-38, 48, 50, 59-63: ground.
- 13, 28, 29, 31, 32, 39, 41: unused.

**Resistors**
- 50 k from 6 to 11, the measuring input.
- 7 k from 3 to 2 and 5 k from 2 to 4 (reference gain; the ratio matters).
- Equal pair, about 10 k: 4 to 9 and 9 to 10.
- 24 k from 14 to 15, 10 k from 15 to 16.
- Ladder: 18, 37.5 k, node A, 37.5 k, node B, 37.5 k, 23; plus 16.7 k from 19 to A and from 21 to B.

**Switches**
- Bank 1 feeds sum node 56, bank 2 feeds 55. Each has an 80 k and a 20 k from each reference. Every resistor switches between its sum node and analog ground.
- 25, 26, 27 and 24 (ladder, joined to 23 on the host) switch between sum node 54 and ground. 51 connects to 54 to zero the integrator, otherwise to ground.

**Logic** (5 V CMOS, 20 MHz clock on 33, outputs change on its falling edge; allow 20 ns from inputs to that edge)
- 47 enables the 80 k resistors and 46 the 20 k. 40 (bank 1) and 42 (bank 2) choose polarity: high for +12 V.
- 45 alone selects 26, 44 alone 25, 43 alone 27; any two or more select the ladder.
- 43 to 47 all low: zero.

**What went wrong before.** A technician built one with everything in a programmable chip. Linearity was poor: each switch edge moved by picoseconds depending on what the other outputs were doing. A fixed delay calibrates out; one that depends on the pattern does not. Temperature is the other half. The 50 k and four 80 k resistors must track well under 1 ppm/°C beside warm logic. Absolute value hardly matters. Some thin-film arrays also add noise of their own, so justify your choice.

Switches, resistors and logic are your choice. If the logic is programmable, I need to load it in-circuit. Six layers is fine. Bring the clock and four 80 k switch controls to test points.
