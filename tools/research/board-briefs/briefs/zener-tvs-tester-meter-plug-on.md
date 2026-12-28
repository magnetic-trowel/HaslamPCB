# Zener and TVS tester that plugs onto a multimeter

Our maintenance shop has drawers full of loose diodes: zeners, surge suppressors, LEDs, half with the marking rubbed off. I want a small box that plugs into the voltage jacks of any ordinary multimeter (two 4 mm plugs, 19 mm apart). Press the button, read the voltage.

A switch picks 1 mA or 5 mA, within 5 %. The 1 mA range covers everything from a 2 V LED to a surge suppressor breaking down at 123 V, and stops at 135 V with nothing connected. The 5 mA range is only for zeners up to 36 V, so it can stop at 45 V.

Leaded parts go in a socket. Surface-mount ones, from the little three-legged packages to the fat suppressor blocks, get pressed onto two bare pads with a plastic stick.

Two things have spoiled home-made ones for us. The reading wandered because the high voltage had ripple on it; I want the last digit of a 4000-count meter to sit still. And one of them bit. Fingers will touch those pads, so the test current is all they should ever get, with no charged capacitor behind it, and the pads must be dead when the button is up.

It runs from one 9 V block and must still do the full job at 7 V. A battery light, please. No microcontroller, nothing to calibrate.
