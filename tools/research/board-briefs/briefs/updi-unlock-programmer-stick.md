# USB stick that rescues AVRs whose UPDI pin was given away

I have a jam jar of tinyAVR boards that are perfectly healthy and completely unreachable. At some point I set a fuse to use the programming pin as a reset button or an extra I/O, and from then on my serial adapter got silence. The chips can be brought back with a high-voltage pulse on that pin, but my old programmer can't make one. I'd like a USB stick that does the rescue, then carries on as an everyday programmer over the same wire.

The computer end is USB, bus powered. The target end is a short lead, up to 20 cm, with ground, target supply, UPDI and a separate RESET line. The programming signal is a half-duplex UART on one wire, at the target's own supply voltage, anywhere from 1.8 to 5.5 V. I'd like the full 900 kbaud these parts allow from 2.7 V up, and a solid 225 kbaud below that or on a bad lead.

There are two kinds of chip in the jar, and mixing them up is deadly:

| Family | Where the pulse goes | Level | Destroyed above |
|---|---|---|---|
| tinyAVR 0- and 1-series | the UPDI pin itself | 11.5 to 12.5 V | 13 V |
| AVR DD and relatives | the RESET pin | about 2 V over the chip's supply | 9 V |

The newer chips' UPDI pin takes no high voltage at all. So the 12 V level must never reach one of them because of a forgotten switch or a firmware crash, and nothing above the target's supply should appear on the lead until I've asked for it. The limits apply at the end of the lead, ringing included.

Timing is tight too. The stick has to switch the target off, let its supply really collapse, switch it on, and wait for its power-on reset to finish. A pin fused as an output stays quiet for only about 9 ms after that, so the pulse has to land inside the gap. It lasts 100 µs to 1 ms, then the line is let go and the programming handshake must begin within microseconds, with the first data no more than 14 ms later. A PC can't do that through USB, so the stick needs its own microcontroller running the sequence. Pick one with a free toolchain that can be loaded over USB the first time. To the computer it should look like a serial port, so ordinary AVR tools can talk to it.

The stick supplies the target at 3.3 or 5 V, up to 200 mA, and must survive a shorted target without upsetting the laptop. Some boards bring their own power. Then it should follow their voltage, never push current into them, and ask me to cycle the supply by hand while it watches for the rise.

What worries me is the one shared wire. The UART side has to sit through 12 V unharmed, yet whatever protects it mustn't round off the edges of a 1.1 µs bit. People also hang things on this pin, such as a button, an LED or a capacitor, so limit the pulse current to a few tens of milliamps. If the voltage doesn't get there, tell me instead of trying harder.

I'd like a button for the unlock, a light for "high voltage armed" and another for good or failed. Two layers, pocket sized, parts on one side if possible. No debugging or JTAG needed.
