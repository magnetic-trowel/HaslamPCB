# Digital scan and image capture for a rescued analog SEM

The only image output on our three rescued scanning electron microscopes is a small tube you point a camera at. The columns still work. I want one board, in a metal box beside whichever microscope is in use, that drives the beam from a PC and records the detector signal in step with it.

**Microscope side, all BNC, cables up to 2 m**

- X and Y scan outputs, bipolar. The three machines want ±1 V, ±5 V and ±10 V full scale into 10 kΩ or more, so range must be selectable.
- X and Y inputs from the microscope's own scan unit. Unpowered, unplugged or crashed, the board connects these straight through to the outputs and the instrument behaves as if we weren't there.
- One detector video input, from the low-voltage preamp behind the photomultiplier. It is anywhere from 0 to 1 V up to ±10 V depending on the machine. Nothing here touches the high-voltage side.
- One floating contact, 30 V and 100 mA, to tell the microscope that external scan is active.

**PC side:** USB-C for data and power. The ports we use offer 5 V at 1.5 A; please stay below 900 mA.

Images go up to 2048 x 2048 pixels, with 16-bit positions. Dwell runs from 1 µs to 100 µs per pixel, averaging the detector over the dwell where there is time. At 1 µs a frame takes a little over four seconds and produces about 2 MB/s, more than full-speed USB carries. Twelve honest bits of video are plenty. PCs pause; a 100 ms hiccup must not tear the image. None of these machines has a beam blanker, so if data runs out or the scan ends, the beam must go to a chosen parking spot instead of sitting on the sample and burning it.

We also zoom by scanning a small patch of the full range, so one pixel can be a single 16-bit step: 305 µV on the ±10 V range. Mains hum of that size then puts a visible wave in every straight edge, and the PC, the microscope frame, the scan unit and the preamp each have their own idea of ground. I have measured 100 mV of 50 Hz between the scan and video BNC shells on one machine. The PC therefore has to be galvanically isolated from the microscope, and the video input must reject the difference that remains. This is for hum, not mains safety.

An isolated supply brings its own trouble: ripple on the ramps shows as fuzzy edges, and if it beats with the pixel rate it shows as stripes. I'd like noise on each scan output below 150 µV rms in a 1 MHz bandwidth on the ±10 V range. Timing counts too. The step on X and the video sample must keep a fixed relationship, within about 10 ns from pixel to pixel, on whichever side of the barrier the clock lives.

Flyback is allowed 20 µs to settle to one step. Absolute scale can be 1 % out, since we calibrate against a grid, but at full field it should not wander by more than a pixel in an hour.

The controller, converters, isolation scheme and number of floating sections are up to you. No colour, stage control or automatic focus.
