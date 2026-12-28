# Handheld meter for display lag, pixel response and flicker

The lag testers our perception lab can buy accept one resolution and explain nothing. I need an instrument that plugs into the monitor's HDMI input, generates its own test picture, and is held flat against the glass to watch a small patch of it.

The picture must reach 1920 x 1080 at 120 Hz (2.97 Gb/s on each data pair) and also run at 60 Hz. Lag, from the moment the patch is transmitted to the moment it changes, should be good to 0.1 ms. I also want the raw light waveform, with 200 kHz of bandwidth, for pixel transitions and backlight flicker.

The light range is the difficulty. A white LCD may give 1000 cd/m²; on an OLED I need to follow a step of 0.5 cd/m² near black in a single sweep.

The sensor must sit on the rear face, inside a light shroud, with the HDMI socket on an edge of the same small board. The picture generator is exactly synchronous with what we are measuring, so any leakage into the light channel averages up instead of away, and looks like a display with zero lag. With the shroud capped, the instrument must report no signal.

It should run two hours on an internal lithium cell, charge over USB-C, and send waveforms to a PC through the same port. Add a small screen module and three buttons.
