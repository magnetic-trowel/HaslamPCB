# Four matched low pass gates from loose LEDs and photocells

I want a quad low pass gate for my Eurorack system: that plucky west-coast sound, four times over, with all four behaving alike. Ready-made LED/photocell couplers are scarce and vary several-fold, so I'd rather build the optics on the board. Each gate gets one LED shining on two audio photocells, plus a third cell that measures the light so a loop can correct it. If you see a better way to make them match, argue for it.

**Per gate:** audio in and out (10 V peak to peak), a 0 to 5 V control input, an offset knob, a three-way switch for filter, amplitude or both, and an indicator LED. One extra jack carries the mix of all four.

**Targets:** cutoff follows 1 V/octave from 100 Hz to 3.2 kHz, within a third of an octave after trimming, and stays there between 15 and 35 °C. With the offset right down and no control voltage, a gate is at least 45 dB down at 1 kHz.

The physics to respect:

- Photocell resistance follows light to roughly the 0.65 power, so five octaves takes about 200:1 in light. Typical cells (GL5528 or similar) are most sensitive near 540 nm.
- At 100 Hz a cell sees only hundredths of a lux. My room is 500. Light from the next gate, the panel holes or the indicators will get in, and it travels through solder mask and bare laminate too.
- Cells are far slower in dim light than in bright. The loop must be calm at both extremes, and it must leave the natural decay alone, because that decay is the pluck.

I'll 3D-print opaque covers, so give me chambers that a cover can seat over and light-tight edges. Trimming has to be possible with the covers on.

It runs from the ±12 V bus, under 80 mA per rail, and must survive a reversed ribbon. It's 14 HP wide and no more than 35 mm deep behind the panel, with jacks and controls on the one board. I'll solder the photocells myself; they contain cadmium, and this is for personal use. Two layers if you can.
