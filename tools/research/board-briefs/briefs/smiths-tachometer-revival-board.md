# Replacement electronics for 1960s and 70s Smiths rev counters

Fit electronic ignition to a classic car and the original tachometer often dies or reads nonsense. We restore them and need one board that hides inside the case, keeps the original movement, and suits 4, 6 and 8 cylinder four-strokes.

Requirements:

- Input: either the coil feed wire looped through a pickup on the board (3 to 4 A, less at high revs, interrupted at each spark) or a wire to the coil's switched terminal, which rings past 300 V, occasionally to 1 kV. Fitter's choice. Not CDI or multi-spark.
- Exactly one count per spark, from 500 rpm on a four to 8000 rpm on a V8. Ringing and points bounce must not add counts.
- Output: the original moving coil. Our reference movement is 72 ohms, 24 mA full scale. No visible needle shiver at idle.
- Accuracy: 2 % of full scale after calibration, from -10 to 60 °C and 8 to 16 V. The movement's copper winding drifts too.
- Calibration: push buttons, several points on the dial, cylinder count included, remembered without power.
- Supply: a 12 V car, positive or negative earth. The metal case is chassis, so neither board supply rail may be tied to it. Expect reversed leads and load dump.

Size limit is 25 x 35 mm, wires soldered by hand. The pulse wire lands millimetres from the meter drive.
