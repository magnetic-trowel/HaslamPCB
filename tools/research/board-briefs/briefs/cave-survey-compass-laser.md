# Main board for a hand-held cave survey instrument

Prototype requirements.

**Purpose.** A caver holds the instrument on a survey station, points the laser at the next one and presses a button. The unit records distance, compass bearing and inclination, shows them, and sends them over Bluetooth LE to a phone sketching app. Bearing and inclination must be within 1° and distance within 1 cm, however the unit is rolled. Bearing may be worse within 20° of vertical. It must keep the last 1000 shots if the phone is off or the battery dies.

**Laser.** A bought-in 25 x 49 x 13 mm distance module sits at the front. It has open-drain serial lines and an enable pin, runs from 2.5 to 3.3 V, and needs a supply good for 300 mA.

**Main risk: the board disturbing its own compass.** The horizontal field we measure can be as low as 20 µT. 300 mA through one side of a loop 20 mm from the magnetometer makes 3 µT, an error of about 8°. Fixed offsets, such as the battery's steel, are removed by a calibration routine. Anything that changes with laser, radio, display, battery state or charging is not. Our target is under 0.1 µT of shift between any two operating states during a shot.

**Power.** One protected flat lithium-polymer cell, about 1200 mAh, on a lead. It must last two 10-hour trips of 400 shots each, with the laser on for about 5 s per shot. USB-C for charging and firmware updates; no surveying while charging. Storage drain below 20 µA.

**Controls.** Two sealed buttons, a small OLED on a short flex, and a buzzer or vibration motor for "shot taken". Mind the compass.

**Mechanical.** The board must fit within 110 x 48 mm, including the area under the laser module, for a palm-sized plastic case. USB is at the rear behind a rubber plug. The magnetic and gravity sensors must not move relative to the laser after calibration. Use is at 0 to 40 °C in constant wet and mud, with drops, and a gloved hand wraps around the middle of the case, where it can also cover an antenna.

Sensors, controller and placement are open. The phone app is ours.
