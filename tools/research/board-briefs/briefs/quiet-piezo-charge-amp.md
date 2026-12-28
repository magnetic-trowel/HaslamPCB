# Quiet amplifier for a piezo pickup, 800 to 900 Hz

The small piezo pickup on our vibration test rig measures as a 264 pF capacitor, and it needs an amplifier that adds very little hiss.

I made four boards from a circuit that should give about 50 nV per root hertz at the output. Every one measures around 250. Bigger feedback resistors, up to 50 gigohm, changed nothing. So I suspect the board or the first transistor, not the paper sum. That transistor is out of production, so pick one I can still buy.

Needs:

- 100 mV out per picocoulomb in, steady within 5 % from 500 Hz to 2 kHz.
- Under 100 nV per root hertz at the output at 850 Hz. I'll check that with a good 264 pF test capacitor in place of the pickup. The pickup's own noise is my problem.
- Output up to 1 V peak into 2 m of coax and a spectrum analyser with a 1 megohm input.

It runs from two 12 V lead-acid batteries, as plus and minus 12 V, and should go a full week on 7 Ah ones. No microcontroller, no switching supply.

It lives in a die-cast box, 93 x 39 x 31 mm outside, with a BNC on each end. The pickup's lead is 10 cm. I solder by hand and my flux cleaning isn't perfect. Tell me what must be spotless.
