# Trim-to-length stick-on level sender for RV waste tanks

**Purpose.** External level sender for black, grey and fresh water tanks. Replaces through-wall probes, which read full once sewage coats them. Bonded to the outside. Installer cuts it to fit.

**Tank.** Polyethylene or ABS, wall 4 to 7 mm, flat vertical face. Steel chassis or foil insulation may sit 25 mm behind the strip.

**Strip**
- Sensing height 300 mm. PCB itself is the electrode set.
- Can be sawn at marked lines, at most 25 mm apart, down to 150 mm. Remaining part works without rework beyond a dab of sealant on the cut.
- After cutting, the sender must know or be told its new length. No PC.
- Width 40 mm max. Tank side flat for adhesive film: nothing protruding. Parts on the other face, 4 mm max height, all at the end that is never cut.

**Performance**
- Level resolution 6 mm, error within 12 mm over full height after an empty/full calibration on the tank.
- Expected signal: of the order of 0.1 pF per 6 mm of level.
- Wet sewage film (0.1 mm thick, about 2 mS/cm) left on the inside wall above the liquid must not raise the reading by more than 12 mm. The capacitive senders we tried read such a film as a full tank.
- Rain on the outside face, or a hand or metal behind it: same 12 mm limit.
- One reading every 2 s.

**Wiring**
- Two wires carry power and data. Up to four senders in parallel, 10 m total, unshielded.
- The display head will feed the pair straight from vehicle 12 V: 9 to 16 V plus automotive transients. Reversed wires must do no harm.
- 2 mA average per sender. Peaks allowed for signalling.
- Display head is a separate later design. Choose the signalling and sender addressing, and document levels and timing.
- Two flying leads, soldered.

**Environment.** Under-floor, road spray, -30 to +70 °C. Strip is coated; the sawn edge is raw copper and laminate and will get damp. Moisture bridging conductors there must not take down the sender or the shared pair.

**Open.** Electrode pattern, measurement method, MCU, board thickness.

**Out of scope.** Display, RV-C and NMEA 2000 gateways, metal tanks.
