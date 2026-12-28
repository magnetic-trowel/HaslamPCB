# 225-point LED illuminator for a computational microscope

The condenser comes out of two teaching microscopes, a grid of LEDs goes in under the stage, and the slide is photographed once per LED so that software can merge the tilted views into one picture that is both wide and sharp. The method is Fourier ptychography, and the LED board is the piece our student team is missing. We have eight weeks and about 300 euros for two assembled boards.

Last term we used a hobby video panel. It scans its rows and dims by PWM, so short exposures came out striped, and it only had a coarse grid of brightness steps.

**The array.** 15 x 15 RGB LEDs on a 4 mm pitch, facing up, 60 to 90 mm below the slide. At 70 mm the outer row reaches a tilt of about 0.37 NA, and with our 4x, 0.10 NA objective neighbouring views overlap by about 60 %, which the reconstruction needs. We assume each emitter is within 0.1 mm of where it should be relative to the mounting holes. The red, green and blue chips inside a package are not in the same place; that is OK as long as every package faces the same way and you tell us the offsets. Use a small common part, 2 mm square or less.

**The light.** In normal use exactly one colour of one LED is on, at constant current, with no modulation of any kind during the exposure. Things we care about:

- Current settable from about 0.2 to 20 mA. The nine or so central LEDs shine straight into the lens; the rest only give scattered light and are hundreds of times dimmer in the image. We'll cover the range with both current and exposure time (1 ms to 2 s).
- The same LED at the same setting repeats within 1 % over a one-hour session, after a ten-minute warm-up. LEDs differing from each other is fine, we calibrate that. LEDs drifting as the board warms is not, and red is the worst. If room temperature makes 1 % impossible for red, a board temperature reading we can correct with will do.
- Everything supposed to be off is really off. During a two-second dark-field exposure, a faint glow from one central LED would swamp the picture. All the other LEDs together should give less than 1/10,000 of the lit one. A 675-emitter matrix has plenty of leakage paths and stray capacitance to make that glow, and this is what we're most nervous about.

We'd also like patterns, such as a half disc or a ring of up to 30 LEDs in one colour, as bright as the USB budget allows, for quick phase-contrast previews. Those may be scanned if the hardware requires it, provided every exposure of 10 ms or longer contains a whole number of scans. Don't make single-LED mode worse to get this.

**Camera sync.** The camera is a monochrome industrial type with an opto-isolated trigger input that wants 5 V at about 10 mA, and an open-collector "exposure active" output. Its cable is 2 m. The board steps through a stored list of LED, colour, current and exposure, triggers the camera, waits for exposure to end, and moves on. The LED must be settled before the shutter opens and must not change until it closes. A laptop shouldn't be in the timing loop; it just uploads the list over USB and starts it. A full 225-image set should not lose more than a couple of milliseconds per frame to the electronics.

**Power and control.** One USB-C cable for both data and power, 5 V, staying inside 500 mA. Laptop ports sag to about 4.5 V on our cables, and blue LEDs need over 3 V, so look at what is left for the switches and current sinks. Any microcontroller with USB and an open toolchain will do. Any status LED goes on the back and must be possible to turn off: stray light again.

**Mechanics.** The board slides into a 3D-printed drawer under the stage. Maximum 90 x 90 mm, with the array centred and four M3 holes outside it. The front face carries only the LEDs, nothing taller than them and nothing else that shines or reflects, in matt black solder mask if the fab offers it. Everything else goes on the back with up to 8 mm height, and USB and the camera connector leave through the same edge. Heat from the regulator or drivers shouldn't sit under one corner of the array, since that corner would then drift differently from the rest.

It runs in a dark room at 18 to 28 °C. Two boards, assembled on both sides by the fab; we can solder the connectors ourselves.

You choose the matrix arrangement, how the current is set and switched, the LED part and the number of layers. We'll write the reconstruction software.
