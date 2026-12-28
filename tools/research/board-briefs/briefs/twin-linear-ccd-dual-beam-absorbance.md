# Detector board for a student double-beam spectrometer

This board is the detector for a small double-beam absorbance spectrometer, visible light only, that our teaching lab is building. One beam goes through the sample, the other through a blank, and each spectrum lands on its own linear CCD at the same moment, so when the lamp flickers it cancels. It must run before the spring practicals, so one board revision, maybe two. We'll build ten.

The sensors are settled: two Toshiba TCD1304DG, which we've already bought. They sit parallel with their pixel rows 20 mm apart, pixel 1 at the same end, on the side of the board that faces the grating. Nothing else on that side may stand more than 2 mm high. The board bolts to the optical block, at most 80 x 60 mm, and the bolts must not bend it: our focus is on that plane. The block isn't drilled yet, so place the holes where you like.

We want 0.001 absorbance noise after one second of averaging, near zero absorbance, and useful readings up to about 1.5. That means:

- 16-bit conversion of both sensors, pixel for pixel at the same instant, 500,000 pixels per second each
- the sensors' full output swing used; ours go from about 2.5 V in the dark down to roughly 0.7 V
- exposures from 10 ms to 1 s, identical on both, and up to 40 frames a second sent raw to the PC

Power and data come through one USB-C cable from whichever lab PC is free, and those have filthy 5 V. We write C for STM32, so please stay in that family. One 3.3 V trigger input and one matching output on a small header will do for a shutter.

What spoiled our breadboard was a fixed ripple pattern in the baseline. The shift gate on each CCD is about 600 pF and the clocks never stop during readout. Whatever they leak into the video looks the same every frame, so averaging doesn't touch it, and it differs between the two channels, so dividing doesn't either. We also saw ghosts of the previous bright frame, and need to pulse the shift gates repeatedly between exposures to flush them.

Amplifiers, converter, gate drivers and supplies are your choice.
