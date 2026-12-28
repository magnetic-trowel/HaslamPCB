# Handheld resin identifier for the sorting table

Most of the bales our recycling co-op has rejected come down to one thing: somebody put PVC in with the PET. Labels are missing, the moulded triangle is worn off, and new volunteers guess. I want a handheld reader they press against a flake or bottle, and within two seconds it says PET, HDPE, PP, PS, PVC, or "don't know". A wrong answer costs me a bale. A "don't know" costs me nothing, and black plastic, which swallows the light, should always end up there.

The method is near-infrared reflection. Eight LEDs of different wavelengths between about 1000 and 1700 nm flash one at a time, and a single InGaAs photodiode, about 1 mm across, sees what comes back. We will buy these ourselves and solder them on by hand, so allow for ordinary small surface-mount or TO-46 parts. Expect 100 to 200 mA pulses in the LEDs and only tens of nanoamps in the detector, a few millimetres apart behind the same 20 mm window. Daylight leaking under the edge of a curved bottle can be a hundred times stronger than the signal.

What decides whether this is useful is repeatability. Open designs like it have stalled at around 70 % correct. On the white reference tile in the cap, I want ten readings in a row to agree within 0.3 % on every wavelength. The LEDs get dimmer and shift colour as they warm, so the fiftieth scan of the morning has to match the first; the board should know how warm they are. It should also notice when the window isn't seated and refuse to answer.

It is shaped like a computer mouse: optics on the underside, trigger button, small display and a buzzer on top. The board must stay within 55 x 90 mm. The sorting shed is dusty, 5 to 35 °C, and things get dropped.

A lithium cell should last an eight-hour shift at a scan every ten seconds, and charge over USB-C by the next morning. The same port should let us pull raw readings and load a new classifier. No wireless. The processor is your choice, but the answer must be worked out on the device.
