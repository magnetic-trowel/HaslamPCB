# Trace oxygen reader for a small canning line

Cans from a friend's brewery go stale in six weeks because air gets in somewhere near the filler. The proper instrument is out of reach, so I need a board drawn for a home-made one.

The idea is an oxygen sensing spot glued inside the sight glass just upstream. You shine red light (about 620 nm) through the glass, the spot glows back in the near infrared around 780 nm, and oxygen makes that glow die away faster. With none present it lasts about 300 µs, and somewhere near 300 ppb it's down to half that. So the thing to measure is the decay time, not the brightness. Brightness changes with bubbles and age.

I'd like 0 to 1000 ppb, with steps of 2 ppb visible near zero and errors under 5 ppb below 50. By my sums, if you flash the LED at around 500 Hz and look at the phase, 1 ppb is only about a tenth of a degree. One reading every 5 seconds is fine.

The bit that scares me is that the glow is thousands of times weaker than the LED, a few millimetres away. I'll sort out optical filters. But if any of the LED's drive signal sneaks electrically into the photodiode side, it has the same frequency and just shifts the answer. That looks exactly like oxygen. Warm-up drift does the same, so the board should check its own delay as it runs.

The board clamps to the glass, component side facing it, with the LED and photodiode in the middle so they look at the same 5 mm spot from about 4 mm away. It has to fit a round housing 60 mm across. Beer goes past at 0 to 5 °C while the room is warm and wet, so the glass side sweats, and the hall has flickering lights and motor drives. The glow also depends on temperature, so please include an input for a PT1000 strapped to the pipe on a 1 m lead, good to 0.2 °C.

Power and data over one USB-C cable to a laptop. The head comes off for hot cleaning.

LED current, detector, and analogue or software processing are your call.
