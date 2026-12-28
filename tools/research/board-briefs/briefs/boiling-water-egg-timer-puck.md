# Egg timer that goes in the pan with the eggs

An ordinary egg timer knows the time and nothing else. It can't tell whether the eggs came out of the fridge, how many are in the pan, or that water boils at 95 °C in a mountain village. This one can, because it gets cooked too.

It is a sealed, egg-sized puck that lives in the egg box and goes into the pan with the eggs. As the water heats, it works out how far an egg of the same history would have cooked. One beep means soft, two medium, three hard, each signal repeated for about five seconds. No buttons, no display, no charging port, and once I have cast the electronics in food-safe resin nobody can reach them again.

**The board.** Round, 38 mm at most, and no more than 12 mm thick with parts and battery. Everything on it has to work at 100 °C, for about an hour a week over two years. That rules out ordinary coin cells and most buzzers. Coin cells made for hot places do exist, with welded tabs, but they are feeble, so check what yours can deliver in a burst.

**Sensing.** ±1 °C between 60 and 100 °C, after a calibration we do before casting. The sensor should follow the water outside, not the battery or the middle of the board.

**Waking up.** Most of its life is spent asleep, in the fridge or on a counter. It must notice by itself, within two or three minutes, that the water around it has passed 50 °C, including when it is dropped straight into boiling water. A hot kitchen at 35 °C must not start it.

**Sound.** I imagine a piezo disc wired to the board and glued to the inside of the shell. Three volts across it won't be loud enough through resin and water. The best pitch will shift once it is cast, so let the firmware set it. We'll find it, and judge the loudness, on the first castings.

We write the firmware, and need a way to program and test each board before casting. The microcontroller is your choice, provided the exact grade is rated for the heat. Shell, resin and food approval are my side. No radio, please.
