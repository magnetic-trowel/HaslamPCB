# Run a Raspberry Pi 5 from any decent laptop charger

Our robotics bench has six Raspberry Pi 5s, one proper 5 V, 5 A supply and a drawer full of USB-C laptop chargers. I want a Power HAT+ that asks one of those for 9 to 20 V and feeds the Pi 5.1 V at up to 5 A through the GPIO header.

The interesting part is honesty. The Pi reads the HAT+ ID EEPROM at boot, and its address says whether the supply is good for about 3 A or 5 A. So the board has to see what the charger really granted, set the matching class, and only then power the Pi. By my sums 5 A needs over 27 W going in, so a 9 V, 3 A charger must count as a 3 A supply. If even 3 A isn't possible, leave the Pi off. Lights for "5 A", "3 A" and "charger too weak".

Someone will plug in the Pi's own USB-C supply too. Nothing may flow back into your board or the charger.

The official Active Cooler sits underneath, and the camera, display and PCIe ribbons must stay reachable. Expect about 2 W of heat at full load. The 5 V should stay between 5.0 and 5.2 V at the header when USB drives kick in.

My desk charger cuts its power when a phone joins it. Tell me what your board does then.
