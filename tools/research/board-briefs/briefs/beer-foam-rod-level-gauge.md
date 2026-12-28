# Rod gauge that finds the beer under the foam

During a lively fermentation, ultrasonic gauges report the foam, or nothing at all. The fermenters at our college brewery are closed stainless tanks with a metre of working depth. I'd like a gauge that times pulses along a single stainless rod hanging from the lid, and that also shows students how it does it.

For scale, 5 mm of level is only about 33 ps of round trip. We want the liquid surface within 5 mm when it is clear, and within 15 mm under 150 mm of foam, updated once a second. Foam slows the pulse a little, which is an error of its own. Please report the foam top too when it is dense enough to see. Its echo may be only a few percent of the launched pulse, while the beer returns about half.

The board sits in a box on the lid, joined to the rod's fitting by about 150 mm of 50 ohm coax. The rod looks more like 250 ohms, so there will be a large echo right at the fitting, just where a nearly full tank would show. I can live with a blind zone of 100 mm at the top, but a tank in that zone must read "full" and never something lower.

Connections:

- 24 V DC from the control panel, 100 mA available
- 4-20 mA level output into as much as 500 ohms, 30 m away
- a BNC giving the slowed-down echo trace, at least ten sweeps a second, slow enough for a classroom oscilloscope
- USB for a laptop, to set tank height and read both levels

The tank is earthed through its pipework, the panel has its own earth, and a student's laptop or oscilloscope brings a third. Plugging either in must not shift the reading. The rod is insulated from the lid, and people touch it and hose it down, so expect static discharges straight into your pulse circuit.

The box sees 0 to 50 °C while the tank is steam cleaned, and I don't want to recalibrate after each clean. How you make, sample and time the edge is your choice. We'll make the rod, fitting and box.
