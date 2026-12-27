# Lamp driven by a falling bag of stones

For school energy workshops I want to rebuild the gravity lamp crowdfunded some years ago. You lift a 9 kg bag 1.8 m, let go, and for about 25 minutes its fall turns a small DC generator that lights a white LED.

Power is short. The bag gives about 105 mW, and after the gears and the generator your board sees roughly 1.8 V at 28 mA when falling at the right speed. The winding is about 10 ohms. I'd like 40 mW to reach the LED.

What makes this odd is that the board is also the brake. Draw too little and the bag races; too much and it stalls. Descent speed should stay within 10 % for bags from 8 to 11 kg, heavier bags simply giving more light. If the LED fails open or its plug comes out, the bag must still sink at close to normal speed. A child will hang on it, so expect five times the normal current for a few seconds.

No battery and no microcontroller. It must start from completely dead within two seconds of letting go, with no flicker visible from gear teeth or the commutator.

It has to fit a 40 x 30 mm space beside the gearbox. Pupils solder it, so visible leads only, nothing finer than SOT-23. Two-pin connectors for generator and lamp.
