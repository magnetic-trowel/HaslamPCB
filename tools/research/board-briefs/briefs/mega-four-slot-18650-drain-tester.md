# Four-slot 18650 capacity checker for an Arduino Mega

I pull 18650 cells out of dead laptop packs and want to know which ones are worth keeping. The plan is a shield for an Arduino Mega 2560 that drains four charged cells at once, each on its own, and tells me how many mAh came out.

Each slot draws a steady 0.5 A from wherever the cell starts, 4.2 V at most, down to 3.0 V, then lets go. A good 3000 mAh cell takes about six hours, so I'll leave it running and slots will start and finish at different times. My last tester used plain resistors. The current drooped with the cell and the resistors got too hot to touch.

I'd like the mAh figure good to 2% and the 3.0 V cutoff good to 20 mV at the holder's solder tabs. The holder is separate, on 20 cm leads, and thin wire and connectors drop a noticeable voltage at half an amp. The Mega's 5 V comes from whatever USB port is handy and can be anywhere from 4.5 to 5.5 V, so don't measure against that.

**Heat.** Four fresh cells make 8.4 W, all of it on this board. In a 25 °C room nothing I can touch should pass 60 °C, and the warm air shouldn't blow over the holder. A heatsink, a small fan or both is fine. A fan can use the Mega's 5 V if it stays under 100 mA; there is no other supply.

**Things I will do wrong**
- Put a cell in backwards. It must not get hot, hurt the Mega or upset the other three slots.
- Add or remove cells while others are running.
- Pull the USB lead mid-test and forget for a week. The loads must drop out whenever the Mega is off, resetting or being reprogrammed, and a cell left in should lose next to nothing.
- Write a sketch that hangs. Something other than my code has to stop a cell being dragged below about 2.5 V.

It should sit on the Mega without hitting the USB socket, and leave that and the reset button usable. One light per slot; results go over USB. No charging.
