# Oscilloscope drawing shield

A shield for the Arduino Uno R4 Minima that turns any oscilloscope with an X-Y mode into a small vector display: a clock face, a spaceship game, a spinning cube. It is for a workshop where people bring their own old scopes.

**What it does**
- Two outputs, X and Y, each -5 V to +5 V, on BNC sockets. Loads are 1 MΩ scope inputs through about 1 m of coax.
- A third BNC for blanking, so the beam goes dark on jumps. Logic level, 0 or 5 V, with a jumper to flip polarity because scopes disagree. Scopes that need more than 5 V are out of scope.
- 50,000 points a second, sent over SPI by the sketch. At 50 redraws a second that is 1000 points per picture.

**What matters**
- X and Y must change at the same instant. If one leads, every diagonal turns into a staircase, and corners grow little hooks.
- Each point has only 20 µs. While drawing, steps are up to a tenth of the screen, and the outputs should be within 0.1 % of full scale about 12 µs after an update, without visible overshoot. A jump across the whole screen is blanked and may take two points.
- A still picture must stand still. About 5 mV of noise or ripple on the outputs is where lines start to look fuzzy.
- The two channels should match within 1 %, so circles look round. Absolute accuracy hardly matters.
- If the sketch crashes or is being uploaded, the beam parks as one bright dot and can burn an old tube. Blank it when updates stop for more than about 50 ms, without relying on the sketch.

**Power**
- Only the Uno's 5 V pin, often from USB and then nearer 4.7 V, so budget 150 mA. The outputs swing a full 5 V both ways, so you will need rails beyond both ends. Their switching must not show on the screen.

**Shape**
- Uno shield outline. The three BNCs go on one edge, clear of the Uno's USB-C and power sockets, and must take the pull of three stiff cables.
- Outputs survive a short to ground, or being plugged into each other.
- Two layers.

Converter, amplifiers, supply and the remaining pin choices are yours.
