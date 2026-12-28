# Bridge-rail radar for stream surface speed

Every sensor we put in the creek gets taken by a tree. Our volunteer flood network wants the next one under a road bridge, looking down at the ripples at 45 degrees.

The microwave part is a bought 24 GHz Doppler module with I and Q outputs, RFbeam K-LC6 (5 V version, 85 mA) or similar, plugged into this board. We need water speed from 0.3 to 5 m/s. After calibration on site, 5 % is good enough above 1 m/s; slower water can be rougher. That is tones of roughly 30 to 600 Hz, sometimes only tens of microvolts, right where the module's own drift, mains hum from bridge lights and supply ripple sit. A supply tone looks exactly like a steady river.

Wind pushes waves upstream, so it must tell the two directions apart. Brackets sag, so it should notice a tilt of a degree or two.

It wakes every 15 minutes, listens for 30 seconds, and stores the speed. Hourly it reports to a boxed cellular modem over 3 m of RS-232, and switches battery power to it, 1 A peak.

Power is a 7 Ah lead-acid battery on a solar regulator, 10.5 to 15 V. Board plus radar should average under 3 mA, modem excluded. Expect -20 to 50 °C, condensation and lightning nearby. Nobody visits all winter, so it must recover from lock-ups or a flat battery unaided.
