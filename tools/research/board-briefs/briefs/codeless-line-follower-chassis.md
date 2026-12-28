# Line-following robot with no code, for a school workshop

A robot follows black tape on a white floor with no processor in it. Each of my fourteen-year-old pupils will build one, then learn with a multimeter why it works.

The circuit board is the chassis. It carries four AA cells in a holder, two 6 V, 500 rpm micro gear motors with 32 mm wheels, a front skid and the floor sensors, within 100 x 100 mm for cost. Every part is through-hole and solderable by a beginner in two 50-minute lessons.

Steering must be proportional plus some derivative, with trimmers for gain, damping and speed. It should hold 19 mm tape round a 150 mm radius bend at 0.3 m/s.

Three things decide success:

- **Light.** Sun through a window is full of the infrared reflective sensors use, and the usual types peak only 2 to 3 mm from the floor.
- **Supply.** The cells run from 6.4 V down to 4 V. Each motor takes 0.15 A rolling, 1 A stalled.
- **Coupling.** Those currents share the cells with an amplifier that resolves tens of millivolts. That can become a twitching oscillator.

Bring sensor difference, steering signal and motor drive to labelled loops a meter clip can hold, readable while the robot is pushed over the tape. A stalled motor or reversed cells must not destroy anything. Motor drive is your choice.
