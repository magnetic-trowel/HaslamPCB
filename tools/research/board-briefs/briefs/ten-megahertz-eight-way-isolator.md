# Eight-way 10 MHz splitter that keeps its outputs apart

One GPS-locked 10 MHz source in the workshop, eight instruments that want it. The cheap box I bought had a dead output, four others came out upside down, and pulling one cable upset the rest.

One BNC in, 50 ohm, sine, +10 dBm from my receiver. Eight BNCs out, each a clean sine at +13 dBm into 50 ohm, within half a dB. Harmonics 40 dB down. All eight in step with each other to one degree.

The main job is isolation. Short an output, leave it open, or let some counter spit rubbish back, and the other seven mustn't notice: 80 dB between outputs, and 100 dB from any output back to the input, at 10 MHz. I'm told good amplifier stages manage that and then leak it all away through the supply they share.

It mustn't spoil the source either. Added phase noise no worse than -135 dBc/Hz at 1 Hz off the carrier and -160 at 10 kHz.

Power is a 15 V, 1 A switching wall block, so expect muck. The box stays on all year, shut, in a warm shed, no fan, so its heat has to leave through the aluminium case.

All nine BNCs go along the back of a 1U rack box, so one board up to 220 mm long. A lamp per output shows signal is there. No screen, no processor.
