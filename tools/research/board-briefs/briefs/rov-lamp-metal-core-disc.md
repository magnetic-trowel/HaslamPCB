# 15 W lamp disc for a small ROV

LEDs and driver on one round aluminium-core board, 45 mm diameter to suit the housing. Three M3 screws on a 38 mm circle clamp the bare back to the housing's aluminium bulkhead, with seawater behind it; the window is 10 mm above the LED face. Output 1500 lm or more at about 5700 K, wide beam.

**Supply:** 10-48 V battery over 2 m of light-gauge wire, full brightness across that range as measured at the lamp. It gets plugged in live, which killed our last driver at 48 V.

**Dimming:** a servo pulse, 1100 µs off to 1900 µs full, from 3 V or 5 V logic. The curve should look even to the eye and reach below 1 % without flicker or bands on the camera. No signal wire connected means full on.

**Wiring:** supply, ground and signal arrive through a gap at the rim and solder to the LED face. A second lamp chains from the same points; allow 3.5 A for the pair at 10 V.

Everything has to route on one copper layer. The thin dielectric that carries heat out couples every fast node into the plate, and the hull it bolts to sits beside an analogue video tether.

Someone will leave it at full power on deck in the sun. It should dim itself, not die, then recover when cool.

LEDs and converter are your call.
