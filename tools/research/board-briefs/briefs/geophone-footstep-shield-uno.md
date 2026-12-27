# Footstep and train detector shield for Arduino Uno

My 15-year-olds learn about waves from diagrams. I'd like them to stand a sensor on the floor and watch their own footsteps, then the 10:40 freight train, and with luck a small local earthquake.

The sensor is a geophone, the SM-24: a magnet and coil that needs no power. It is 375 ohm with a 10 Hz resonance and gives 28.8 V per m/s before loading. Left open it rings; according to its data sheet, 1 kΩ across it brings the damping to about 0.7.

Please design an Uno R3 shield for one. It should resolve ground movement of 0.1 µm/s between 10 and 100 Hz, and still be useful down to 5 Hz, where the sensor itself fades. That is only about 2 µV at the terminals. We need 500 even samples a second, sent to a laptop over the Uno's own USB, which also supplies all the power. A school laptop's 5 V is not clean.

Somebody will stamp right beside it. Clipping is fine, but the trace must be back to normal within half a second. Static from thirty pairs of trainers on carpet mustn't kill it either.

The geophone is on 3 m of shielded pair, on screw terminals. Mains hum falls right inside our band and we can't filter it out without losing trains, so the board shouldn't invite it in.

Keep the reset button reachable.
