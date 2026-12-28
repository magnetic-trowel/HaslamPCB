# Ring driver for an ultrasonic camera window cleaner

Cameras on farm gates and river gauges go blind with dirt, and half my call-outs are to wipe a window. The little wiper units jam with grit, then freeze, then scratch the glass. We now have a window that cleans itself by vibrating: a piezo ring glued behind a round cover glass. It needs a driver.

The piezo resonates somewhere between 25 and 40 kHz. Units differ, and the peak moves with temperature and with water or ice on the glass. The board has to find it and stay on it using only the piezo's own voltage and current. The same measurements must give a rough glass temperature, so de-icing stops before the glue softens at 80 °C. They should also show a cracked window or broken wire, so the board shuts down and reports it.

Drive is close to a sine wave, adjustable up to 100 V peak across the piezo and 0.5 A peak at resonance. That is about 25 W real, in three programs: one-second bursts for rain, up to 30 seconds for ice, and a longer pulsed one for mud. The piezo is also 2 to 5 nF at all times.

Power comes from the camera's 12 V battery, 9 to 16 V. Never draw more than 4 A, including at start-up, or the camera reboots. Idle below 1 mA. The camera talks 3.3 V I2C, and older ones only have an open-collector trigger wire, so a trigger alone must run the rain program.

The shape is fixed by the housing: a ring, 80 mm outside, 44 mm clear hole for the lens, 8 mm total height. The image sensor's flat cable passes through the hole a few millimetres from the board edge. Lines in the picture while cleaning are tolerable. A camera that locks up is not. Your own current measurement has the same noisy neighbour, 100 V switching a finger's width away.

Expect -20 to 50 °C and condensation. We will coat the board, but wet high-voltage pads are what killed our prototype. The piezo leads are soldered, and must not stay charged after a run.

Please don't build it around the dedicated lens-cleaning chipset. I can never get it; a general microcontroller will do.
