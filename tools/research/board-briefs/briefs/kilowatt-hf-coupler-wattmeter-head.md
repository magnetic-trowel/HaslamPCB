# In-line 1.5 kW power and SWR sensing head, 1.8 to 54 MHz

We characterise antennas and transmitters at up to 1500 W and need an in-line head that reads forward and reflected power, average and peak envelope, from 1 W to full power. The line is 50 ohm, with SO-239 sockets at each end of a shielded metal box; the board carries through line, samplers and detectors. We can wind transformers. Full power may last ten minutes.

After calibration, 5 % of reading above 10 W into a decent match is enough. Directivity matters more: 30 dB up to 30 MHz, and 25 dB is acceptable at 50 MHz. The head itself should barely disturb the match.

The line carries 5.5 A and nearly 400 V peak into a matched load, and half as much again at 3:1 SWR, a few centimetres from detectors resolving millivolts. Forward signal leaking into the reflected channel spoils these instruments.

A protection output must open the amplifier's keying line (12 V, 100 mA) within a few milliseconds when SWR exceeds a settable limit, normally 3:1, at any forward power above 50 W. It must work without software, stay open until someone resets it at the head, and open if power is lost.

A display 3 m away supplies 12 V, 200 mA at most, and receives the readings on the same cable. Expect strong RF on it. The link format is yours.
