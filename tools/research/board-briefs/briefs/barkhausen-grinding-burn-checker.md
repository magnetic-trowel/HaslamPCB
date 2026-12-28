# Barkhausen noise board for spotting grinding burn

When a grinding wheel runs too hot it softens the hardened skin of a gear or shaft, and the local shop we work with only finds out by acid etching. Our tool should give them a green or red answer in about ten seconds with a probe held on the part. It is a final-year project: five of us, fourteen weeks, and budget for two board spins.

How it works: a U-shaped yoke pushes a slow alternating field through the surface, and the magnetic domains in the steel flip in tiny jumps. A pickup coil between the poles hears them as a crackle. Burned steel crackles louder. We compare the noise envelope over each magnetising cycle with that of a known good part.

Our probe exists and has a 1.5 m cable holding three things:

- Yoke winding: 3 ohm, 4 mH in the air and up to 15 mH when seated on steel. We want a sine of up to 1.5 A peak, settable from 10 to 100 Hz.
- Pickup coil: about 150 ohm and 1 mH, on its own screened pair that adds 200 pF. The crackle is 20 µV to 1 mV RMS, and we analyse 20 to 500 kHz.
- A Hall sensor between the poles, 5 V, 10 mA, output 2.5 V ± 2 V, to show where in the cycle we are.

Because the inductance changes nearly fourfold as the operator rocks the probe, control the current, not the voltage. It should stay within 2 % and must not oscillate at either extreme, or when the probe is unplugged mid-run.

The worry is an ampere-level drive and a microvolt signal sharing one cable and one lump of iron. Our bench trial with an audio class-D module was hopeless: its switching residue sat right in our band. A linear trial was better, but we could still see a tick every time the current crossed zero, repeating every cycle just like the real signal. With 1.5 A flowing and the probe on a piece of brass, the board's total noise referred to the pickup input should be under 3 µV RMS across the band. The pickup also catches tens of millivolts at the magnetising frequency, and that must not overload the first stage.

A burst is at most 3 s long, then at least 7 s of rest. Even so, please check the output stage dissipation into a mostly inductive yoke.

The PC does the maths over USB. We need the raw crackle at 14 bits or better, with current and Hall readings aligned to it within 10 µs. One second of record at 2.5 MS/s should be on the PC within 3 s of being taken. Gain needs a few steps, settable by software. For use without a PC, put a green and a red LED, a start button and a foot-switch input on the board, and leave room in the processor for our envelope code.

Supply is a cheap, noisy 24 V, 2.5 A desktop brick. The bench is next to a grinder on a variable-frequency drive, and the shaft being tested may still be clamped in the earthed machine.

The case takes a board up to 160 x 100 mm, with the probe connector on one short side and power and USB on the other. Four layers is OK. We'd like parts and boards under 120 dollars each in a run of five.
