# 5 W class-E Morse transmitter for 40 metres, no processor

A keyed CW transmitter for 7.0 to 7.3 MHz that licensed students build in a two-evening class and then carry up hills. No microcontroller, no display. Success is a clean signal, a final transistor that survives beginners, and a circuit simple enough to explain on a whiteboard.

**Connections**

| Port | What it carries |
|---|---|
| DC in | 9 to 13.8 V; a 3-cell lithium pack on summits, a bench supply in class |
| Key | straight key, contact to ground, 2 m lead |
| Clock in | 3.3 V logic square wave at the operating frequency from an external synthesiser |
| Antenna | BNC, 50 ohm |
| Receiver | 50 ohm, connected to the antenna whenever we are not sending |

An on-board crystal in a socket is the alternative to the external clock, chosen with a jumper.

**Output**

- 5 W into 50 ohm at 13.8 V. Power falls with the square of the supply, so about 2 W at 9 V is expected and fine.
- Final stage efficiency of 75 % or better at full power, and under 0.8 A total from the supply.
- Harmonics and other spurious at least 50 dB below the carrier. The legal limit is 43 dB; I want margin for coils wound by students.

**Keying**

- Rise and fall of about 5 ms, smoothly shaped, at up to 25 words per minute.
- No audible chirp. With the key up, our own receiver must not hear the oscillator or clock either. With a crystal these two wishes pull against each other.
- The keying stage has to stand rapid dots, a sloppy key, and a key held down for a minute.
- The receiver port must never see more than 10 mW while we transmit. It should come back within half a second of the last dot. No relay clicking on every dot, please.

**What it has to survive**

- Key down for ten seconds at 13.8 V with the antenna open, shorted, or simply wrong. In normal running the drain already peaks near 50 V, and a bad load pushes it well beyond that.
- Reversed battery leads.
- Key down with no clock. This must not park the final transistor hard on across the supply.

**Known trouble**

The drain waveform depends on the transistor's own capacitance and whatever the board adds, so the builder needs a way to see it on an ordinary scope and trim the network. The transistor's gate needs a fast, heavy pulse of current every cycle, right next to an oscillator that must stay steady.

On an earlier published design, leakage through the off keying transistor slowly charged the final's drain after each transmission and changed how loud the receiver was. I don't want to meet that again.

**Build**

- Through-hole parts wherever they exist, common enough to buy 30 sets, on two layers. Students will wind the toroids.
- No larger than 100 x 70 mm and 30 mm tall, to fit a jacket pocket. DC and key on one short end, antenna and receiver on the other.
- 0 to 40 °C. Any heatsink fits inside that height.

Transistor, driver, drain protection, filter and antenna changeover are your choice. Sidetone, a receiver and other bands are out of scope.
