# Replacement contrast supply for 1990s LCD panels

You know the pile: two laptops, a synth and a logic analyser, all booting happily behind a blank grey screen. In every one, the little potted converter that made the negative contrast voltage has died, and nobody sells them any more. Could you draw me a small board I can solder in its place?

It gets the machine's 5 V logic supply, good to 5 %, and makes a negative voltage for the panel. Across the pile that means somewhere from -14 V to -24 V, wheel and temperature correction included, at 10 mA or less. I'll set the middle of the range once per machine, then the original thumbwheel should move it about 2.5 V either way. The wheels are 50 k pots, all three ends available, on up to 20 cm of wire that passes the backlight inverter. They're old and scratchy. A wiper that lifts off for a moment must not send the output past -26 V.

A few hundred millivolts is a visible change of grey, and ripple shows up as crawling bands, so I'd like under 50 mV peak to peak at the panel.

These panels also go pale when cold. A thermistor on the board should push the voltage more negative as it cools, by an amount I can pick at build time from nothing to about 60 mV per degree. Rough is fine, 10 to 40 °C.

Now the part that kills glass. The drive to the pixels is kept alternating by logic that runs from the 5 V. If the contrast voltage is there without it, the crystal sees DC and is slowly ruined. So wait until the 5 V has been good for 50 ms before switching on. At power-off, be back within 2 V of ground before the 5 V has sagged to 4 V. On the quickest machine that leaves about 10 ms, and the panel itself can hold up to 4.7 µF.

The old module was 35 x 20 mm and I have 9 mm of height, with the keyboard right above. Solder pads for wires will do, since no two machines share a pinout. Two layers, parts on one side.
