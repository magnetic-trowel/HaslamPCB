# Commodore 64 power supply with synthesised 9 V AC

A Commodore 64 needs two voltages from its external supply, 5 V DC and 9 V AC. For the ones I restore for a small museum I want a replacement with no mains wiring in it. A certified 24 V, 2 A brick feeds the box; this board makes both voltages.

| Connection | Requirement |
|---|---|
| Input | 24 V DC, 5.5/2.1 mm barrel jack, reversed polarity survivable |
| Output 1 | 5 V DC, 2.5 A, 4.95 to 5.10 V at the computer's plug |
| Output 2 | 9 V AC sine, 1 A RMS, floating |
| Cable | One captive 1.2 m lead to a 7-pin DIN plug, soldered to the board |
| Controls | Power switch, 50/60 Hz selector, status LED for each output |

The two outputs must be galvanically separate, because the C64's own rectifiers tie them together inside the machine. This is functional isolation only; the brick provides safety. The 5 V window is narrow enough that cable drop alone can use it up with a power-hungry cartridge fitted. Extra wires in the cable are fine.

The AC side feeds rectifiers and large capacitors, so expect peaks of about 3 A near each crest and a heavier gulp at switch-on. Keep it between 8.7 and 9.5 V RMS at the plug from no load to 1 A. The machine misbehaves near 8.1 V, and excess turns to heat inside it.

The computer also counts these cycles for its time-of-day clock. Frequency should be within 50 ppm, and switching residue around the zero crossing must not register as extra cycles. It also produces analogue video and SID audio, so whatever carrier you use has to stay out of both.

The unforgivable failure is high voltage on the 5 V line, which silently kills RAM that is no longer made. If any one component fails, including a shorted switching transistor, 5 V must be cut off before it passes 6 V and stay off until the power is cycled. A shorted or overloaded AC output should shut down safely too.

It lives in a sealed plastic box, about 130 x 80 x 40 mm outside, with no fan, in rooms up to 35 °C. Inverter scheme, isolation and any controller are your decision.
