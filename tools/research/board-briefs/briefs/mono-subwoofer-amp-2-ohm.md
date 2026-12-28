# Mono subwoofer amplifier module, 400 W into 2 ohms

One board that turns a 48 V supply and a balanced line signal into power for a single 2 ohm subwoofer driver in a sealed home-cinema box. I build these cabinets a few at a time, and a separate DSP unit does all the filtering, so the module only has to amplify, protect itself and tell the DSP when it is in trouble.

I want it built on the TPA3255 with its outputs paralleled for mono. My last board ran for about twenty seconds, then the ceramic capacitors beside it burst and took the chip with them. I blame the supply connection at the chip, where tens of amps switch in nanoseconds, and I don't want to repeat it.

**Output**
- 400 W into 2 ohms at 1 % distortion from 48 V, 20 Hz to 200 Hz, in bursts of up to 10 s. That is 20 A peak through the output filter and speaker terminals.
- 100 W long-term average.
- The filter must stay well behaved with the driver unplugged and with its impedance rising above 20 ohms at resonance.
- The speaker lead is 1 m, inside the cabinet. Neither output leg is ground, so the terminal should not invite anyone to treat it as one.

**Supply**
- One 48 V, 12 A switching supply, trimmable up to 51 V, on 40 cm of heavy wire. Any lower rails are made on the board.
- Mains goes on and off at a wall switch. Neither event may thump the driver.
- A bass note draws current in pulses at twice its frequency, and this supply simply current-limits at about 14 A.

**Signal**
- Balanced input, 2 V RMS for full output, over 2 m of cable from a DSP with its own plug-in supply. Expect hum between the two grounds.
- Below 200 µV of A-weighted noise at the speaker with the input shorted.

**Control, on one small header to the DSP (3.3 V logic)**
- Mute in. An unplugged cable means muted.
- Clip, over-temperature and fault out. Clip pulses can be under a microsecond long, which my DSP's polling will miss, so stretch them to something near 50 ms.
- An analog heatsink temperature, so the DSP can turn the level down gradually. If the DSP ignores it, the module must still save itself.
- After a shorted speaker lead it stays off until mute is cycled or power is removed.

**Mechanical**
- The heat leaves through the top of the chip into a flat aluminium heatsink about 120 x 100 mm, which I can machine. At full output there is roughly 45 W to remove. Everything tall on the board competes with that heatsink for space, so tell me what pedestal height or cut-out I need.
- Supply and speaker connections on one side, signal on the opposite side. Screw terminals or bolted lugs, not push-in.
- Up to 40 °C inside the cabinet, with plenty of vibration. Heavy inductors and capacitors need more than their solder joints to hold them.

The output filter arrangement, lower supplies, input stage and board size are yours. Four layers and heavier copper are acceptable if they earn their cost. No mains, no DSP and no volume control on this board.
