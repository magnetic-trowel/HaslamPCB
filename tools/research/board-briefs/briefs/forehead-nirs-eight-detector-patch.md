# Forehead patch for brain oxygenation, eight detectors

The small commercial forehead sensor our psychology lab relies on is no longer sold, and the last one is failing. I want to build its replacement. It shines two near-infrared wavelengths, about 760 and 850 nm, into the skin and measures what comes back a few centimetres away. The changes that matter are small and take seconds.

One emitter group sits at one end. The eight photodiodes sit at different distances from it: one at 10 mm, which sees only scalp, and the rest between 20 and 35 mm, with at least three beyond 30 mm. Every detector gives a reading for each wavelength and for darkness, ten times a second, sent over Bluetooth LE to a laptop in the same room.

By my estimate, 100 mA LED pulses give a few microamps in the nearest detector and only about a nanoamp in the furthest. I need to see a 0.1 % change at 30 mm after averaging for one second, without the 10 mm channel saturating. Room lights stay on, flicker included.

The things that fooled our earlier prototype:

- Light crept sideways through the board and under the parts, straight from LED to detector.
- The LED current pulse showed up in the far channels with the detectors taped over.
- Output drifted as the LEDs warmed. Nothing touching skin may exceed 41 °C either.

Only the optical parts may face the skin, and they must sit nearly flush. Everything else, cell included, goes on the outside, under a cover, no more than 5 mm high. The patch should stay under 65 x 35 mm. A forehead curves by about 5 mm over that length; choose a flexible circuit with stiffeners or a thin rigid board with a soft black gasket I mould.

It runs from a small single-cell lithium pouch, 400 mAh at most, for at least four hours of recording. USB-C is for charging only, and the LEDs and radio must stay off while it is plugged in. Add an on/off button and one status light that no detector can see.

This is for research with volunteers, not diagnosis. The choice of microcontroller, converter and LED drive is yours. I'll make the cover and strap.
