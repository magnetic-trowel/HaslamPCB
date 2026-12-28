# Pinpointing probe electronics for a 25 mm tube

Handheld probe for finding a coin in a freshly dug hole. The operator presses the button away from metal, the probe nulls itself, and it then buzzes and vibrates faster as the tip closes in. Target: a 10 mm silver coin, flat to the tip, at 25 mm, and a 24 mm coin at 40 mm. Response within 50 ms.

The sensor is a single coil on a ferrite rod at the tip, wound to whatever inductance you specify. The small coin at 25 mm changes that coil's inductance by 50 to 100 parts per million. Going from warm hand to cold wet soil changes it by ten times more, but slowly.

The board is a strip no wider than 18 mm, in a sealed plastic tube of 21 mm bore. Coil at one end; behind it the board, a small coin-type vibration motor, a buzzer and one AAA cell. All of those, your copper included, are metal targets to the coil. Motor, buzzer and any converter also run from the same tired cell while the coil is being measured, and an alert must not sustain itself.

Alkaline or NiMH, usable down to 0.9 V. I want 15 hours of digging per cell and under 10 µA when off, for a year in a drawer. One button does on, retune and off.

Sensing method, frequency, processor and strip length are open.
