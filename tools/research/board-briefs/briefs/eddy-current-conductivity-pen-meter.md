# Electronics for a handheld metal conductivity meter

Aluminium alloys and tempers look alike, and so do gold and gold-plated tungsten, but conductivity in % IACS separates them. We want to read it by touching a coil to the metal: offcuts for sorting, and gold coins still in their capsules.

I wind the probes: 12 mm face, drive and pickup windings, matching reference coil, tip thermistor and 1 m of flexible cable. Each winding is about 80 µH and 3 ohms; I can rewind. The board measures in-phase and quadrature response at about 10 and 60 kHz and computes conductivity independently of the gap. The lower frequency looks beneath plating.

For aluminium, 25 to 60 % IACS, I need readings repeatable to 0.5 % IACS with any gap from 0 to 1 mm. Up to 102 %, or through a 1.5 mm capsule, 3 % IACS is enough: gold is near 70, tungsten near 33. Settling time: half a second.

By my calculation, 0.5 % IACS moves the coil's impedance phase by a few tenths of a milliradian, sometimes only 0.1. Coil warming, amplifier drift and a flexed cable can all exceed that. I calibrate on two reference blocks each shift; that must hold four hours between 5 and 40 °C.

The metal itself changes 0.4 % per kelvin, so report at 20 °C.

Power is one 18650 cell charged from USB-C, for eight hours' use. Add a small plug-in OLED, two buttons and USB logging of raw values.
