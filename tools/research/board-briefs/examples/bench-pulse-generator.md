# Fast-edge pulse source for checking scopes and cables

A small bench tool that puts out one very clean, very fast edge so I can check the rise time of my oscilloscopes and find impedance bumps in coax with a poor man's TDR.

The output is a single SMA into 50 ohms. I want a 10-90 % edge under 150 ps, at least 250 mV into a 50 ohm load, repeating at roughly 1 MHz and at 10 kHz (a switch is fine). Flatness after the edge matters as much as speed: if the top rings or droops in the first 5 ns I can't tell the pulse from the cable. Aberrations under 5 % after the first nanosecond would make me happy. The source must look like a good 50 ohms, because for TDR the reflection comes back and has to be absorbed.

A second SMA gives a trigger, 50 ohm, a few hundred millivolts, leading the main edge by a fixed 20 to 50 ns. Its jitter relative to the main edge should be too small to see on a 1 GHz scope.

It runs from USB-C, 5 V only, no data. My USB supplies are noisy, and ripple on the driver's rail shows up directly as amplitude noise and jitter on the edge, so treat the incoming 5 V as dirty. Current draw isn't a concern below 300 mA. One LED for power.

There is no microcontroller and I don't want one. How you make the edge is open: a fast logic or CML/LVPECL output stage, a laser driver, a comparator, whatever gets there with parts I can buy without a quote. I don't want an avalanche transistor design that needs selecting parts by hand or a high-voltage rail.

The board goes in a small extruded aluminium box with both SMAs on one short end and USB on the other. The edge-launch connectors, whatever joins them to the output, and any coupling capacitor in the path are all part of the measurement: at this speed a pad that is too wide shows up on the trace. Four layers is fine. Keep it under 60 x 40 mm.
