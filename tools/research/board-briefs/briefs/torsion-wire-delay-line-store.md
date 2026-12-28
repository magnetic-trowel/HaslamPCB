# Drive and read board for a 1960s torsion-wire memory

Our club has the delay line out of a scrapped desk calculator. It is 47 feet of wire in a flat coil, with a pair of tiny coils at each end, two leads per end. A pulse twists one end and the twist arrives at the other 4.95 ms later. We want a board that keeps data alive in it again, for open days.

At 500 kbit/s the wire holds about 2470 bits, enough for a 64 x 38 dot picture plus sync bits. Amplify what comes out, retime it, send it round again. A microcontroller loads and edits the picture and shows it on a small OLED module on a header, with a rotary encoder for drawing and USB for a laptop. One rule: the wire is the memory. Unplug the line and the picture must be lost. Success is a picture that survives an hour without a wrong dot.

What we know about the line:

- Launch coils: about 17 uH and some tens of ohms. Allow shaped pulses up to 150 mA, rising in about half a microsecond, amplitude and width adjustable.
- Receive coils: about 64 uH, and they want some damping. The original gave 25 mV or more. Our home-made spare will be far worse, so accept 0.5 to 30 mV.
- Echoes and junk in the wire can reach a fifth of the signal, so the decision level must be adjustable.

The two ends of the wire come out side by side, on the same edge of the board. A launch pulse therefore goes out within centimetres of the pickup, often at the very instant an old bit is arriving, and leakage from it looks exactly like data.

Temperature is the other catch. The original alloy barely drifts, but the spare will be plain music wire, cut a little over length, whose delay moves by more than half a microsecond per degree, a quarter of a bit. The hall goes from 10 to 30 °C, so the timing has to follow the wire.

It runs from a 12 V plug-in supply. Bring the launch current, raw pickup, amplified signal and recovered bits out to scope points; visitors love the waveforms. Two-layer and repairable, please.
