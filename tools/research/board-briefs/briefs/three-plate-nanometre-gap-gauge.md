# Three-point capacitive gap gauge for a flexure stage

We align a mirror on a piezo flexure stage and need its distance and tilt from a fixed reference, without touching it. The plan is one round board with three sense plates etched on its front face. The mirror's flat metal back is the other electrode.

The nominal gap is 100 µm and the working range 50 to 150 µm. We want 2 nm rms noise per channel in a 100 Hz bandwidth at the nominal gap. Drift is harder: under 50 nm over an hour is useful, 20 nm is the hope, after two hours of warm-up in a room that holds 0.1 °C. We calibrate against an interferometer, so absolute accuracy matters little.

For scale, each plate is about 7 pF, and one nanometre changes it by 70 aF. Stray capacitance that moves with humidity or temperature will look like motion.

**Mechanical**
- 50 mm disc with a 10 mm clear hole in the middle for the beam.
- 10 mm round plates, equally spaced on a 32 mm circle.
- The front face rests on three small grounded lands at the rim, between the plates. Nothing may stand proud of that face, not even solder.
- Everything else: on the back, under 8 mm high.

The target is bolted to an earthed stage, so it can't be driven or floated. A short wire from it to the board is possible. The target sometimes touches a plate, which must do no harm.

**Connection:** one 2 m cable to our controller, carrying 5 V (up to 150 mA, from a switching supply) and an RS-422 link. All three channels are sampled together, 1000 times a second, and sent as linearised gaps.

**What worries us:** the electronics heat the thing they are measuring. By our sums, a tenth of a degree between front and back bows a 1.6 mm board of this size by over 100 nm. Steady heat is tolerable; heat that varies with data traffic or supply voltage is not. The plates also couple to each other, and a slow beat between channels would pass for drift.

Excitation, converter, processor, board thickness and what covers the front copper are yours to decide. Tell us if ordinary FR-4 won't do.
