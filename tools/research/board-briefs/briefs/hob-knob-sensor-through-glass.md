# Lift-off cooker knob that reads through the glass

An induction hob knob should sit on the glass and lift off for cleaning. No hole, no seal. The knob holds only a magnet and a patterned metal disc. This board goes under the glass and senses the disc with coils etched in the board itself.

The glass is 4 mm and can't be thinned. With the knob base, call it 5 mm from coil to metal. Small knobs done this way work under 1 mm, so I accept a knob 70 mm across and 16 steps per turn. Give me the disc pattern as a drawing.

It must report turning either way. Separately, a knob-present output drops within a quarter second of lifting it off, and also reads "off" if the lead breaks or the board dies. A spoon, a wet cloth or a pan lid on the spot must never turn heat on.

The board lies flat against the glass, so nothing may stick up there. A magnet, 12 mm across, sits in a hole in the middle to centre the knob, which can still land 1 mm off. There's a steel tray 15 mm below, and the nearest cooking coil, at tens of kilohertz, is 100 mm away. Expect 85 °C.

A 300 mm lead goes to the cooker's control: 5 V (50 mA at most), ground, I2C at 3.3 V and knob-present.
