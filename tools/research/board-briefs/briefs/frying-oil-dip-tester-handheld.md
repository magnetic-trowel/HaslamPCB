# Handheld dip tester for frying oil

Our chip shops change oil by colour, which means too early or too late. This is the board for a handheld tester: dip the stem in the fryer, wait, read a number for total polar compounds (TPC, the usual measure of worn-out oil) and a green, amber or red light. We discard at 24 %.

**The probe (already chosen)**
- Ceramic comb capacitor at the tip, about 30 pF in hot oil, with a PT1000 bonded to its back, insulated from the comb. Neither side of the comb touches the metal stem.
- Going from fresh oil to the discard point adds only 100 to 200 fF.
- Warmer oil reads lower: one degree is worth roughly 1 % TPC.
- 400 mm of high-temperature cable runs up the stem: a separately screened core for each side of the comb, about 40 pF core to screen and shifting with heat, plus four wires for the PT1000.

**Measurement**
- Oil at 150 to 190 °C, stable answer within 30 s of dipping.
- Repeatable to ±2 % TPC after we calibrate each unit in two reference oils. That is around 10 fF, held while the handle goes from a 10 °C store room to 45 °C over the fryer.
- Oil temperature to 0.5 °C.
- Warn, rather than show a number, if the probe is dry, broken, still warming up or spitting water.

**Power**
- Two AA alkaline cells, used until they are properly flat.
- At least six months at 40 dips a day. It switches itself off.

**User side**
- Small reflective LCD (number, temperature, battery), three bright LEDs, one button.
- Pads or a header for programming and calibration. No radio.

**Mechanical**
- The board sits in a sealed handle, no wider than 32 mm. The stem enters at one end and the batteries sit behind the board.
- It gets wiped with degreaser and held in steam, so assume some moisture gets in.

What worries me is drift that looks like bad oil. A hand closing round the grip, a warm cable, a damp film near the sensor connection or the electronics' own temperature can each move the reading by more than the oil does. The measuring method, processor and supply arrangement are yours. Two layers if the reading survives it.
