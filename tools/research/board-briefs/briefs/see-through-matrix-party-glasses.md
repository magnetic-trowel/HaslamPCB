# See-through LED glasses where the board is the frame

Eleven repairs is enough for one pair of LED glasses. A performer wears them for a whole evening: hand-soldered rows of LEDs on wire, epoxy on the back to keep the light out of her eyes, and every rough hug broke something. I want the next pair to be a single circuit board cut to the shape of spectacles.

The front is a spectacle outline about 145 mm wide and 50 mm tall, with a nose cut-out. Across both eyes run eight horizontal slats about 3 mm wide with 3 mm gaps to look through. LEDs sit on the slats, one row each, roughly 36 columns, so around 260 of them once the nose is taken out. One colour, white. She has to walk down stage steps in these, so don't fill the gaps with anything. A narrow upright or two per eye is fine if the slats need holding. Temples are bought arms, screwed on at the two outer ends, so leave solid board and two M2 holes there.

Text scrolls across both eyes, plus simple patterns, sixteen brightness levels. It must look right on camera: no flicker or dark bands on a phone at a fast shutter, which has meant refreshing the whole picture above 1 kHz. Brightness must be even too: on the old pair the middle of each eye went dim whenever a lot of LEDs were lit, and one row glowed faintly when its neighbour was on. All the power and signals reach the far slats through copper on a strip 3 mm wide, joined only at the rims and the nose bridge.

Power comes from a USB power bank in a pocket, down a thin 1.5 m cable leaving from her left temple. Reckon on anything from 4.4 to 5.25 V at the board, with the cable being yanked and replugged. The cable has to be anchored to the board so the pull doesn't land on solder joints; choose a USB-C socket or soldered wires, but I do need to load new patterns through it. Cheap power banks switch off if the draw falls under about 100 mA, so dark moments have to be covered too.

Heat is the limit, not the battery. It sits on a face for three hours. By my sums it can lose about 1.5 W before it gets unpleasant, so 300 mA is the average ceiling for everything together, and nothing that can touch skin should go above 43 °C in a 25 °C room. Software will go wrong one day and switch everything on, so I want a hard limit in the electronics that keeps the total under 500 mA whatever the code does, and cuts the lights before a fault like that can overheat her skin.

No LED or status light facing backwards, and light should not leak through the bare board or bounce off the slot edges into her eyes. Black finish both sides. The chips have to hide on the rims or the bridge, no more than 3 mm tall at the back, nothing sharp near the nose, and nothing in front of the slots. Sweat and make-up will get on it.

One button near a temple to step through patterns, one long press for brightness, and memory for two dozen patterns. No wireless. The microcontroller, the way the LEDs are driven, and the layer count are yours, but I need to afford three pairs.
