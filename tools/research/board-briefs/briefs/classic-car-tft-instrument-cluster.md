# Replacement digital cluster for a 1970s car

The aftermarket digital dash I fitted to my old roadster died last winter and the maker has stopped answering email. I opened it up: a small Linux computer that took twenty seconds to boot and hummed all over the AM radio even when it was healthy. I'd like to do better.

The display is a 7 inch, 1024 x 600 colour TFT, bright enough for an open car in sun (around 1000 nits). I haven't bought it. Pick between a parallel RGB panel and an LVDS one as you see fit, and put its connector and backlight supply on the board. Budget about 5 W for the backlight, dimmable to almost nothing at night without flicker.

I write bare-metal code for the STM32H7, ideally the STM32H743XIH6. Needles must move at 60 frames a second, double buffered in 16-bit colour, with artwork in external flash. At that size the panel takes roughly 51 million pixels a second, and ST's own figures say a 16-bit SDRAM is right at its limit once drawing is added, so leave me real headroom. Gauges should be on screen within one second of turning the key.

From the car:

- road speed from a gearbox sender, either a variable-reluctance coil (a fraction of a volt when crawling, tens of volts at speed) or a 12 V Hall type
- revs from the ignition coil's negative terminal, which kicks to 300 or 400 V, up to 8 cylinders and 7000 rpm
- fuel, coolant temperature and oil pressure senders, all resistances to chassis somewhere between 10 ohms and 3 k
- six on/off signals: four at 12 V (indicators, main beam, lights) and two switched to chassis (oil, brake)
- the charge warning lamp wire. The original bulb also passed the current that gets the alternator going, about 0.2 A, so the replacement has to do the same
- CAN at 500 kbit/s, for cars with modern injection
- two buttons, and USB somewhere I can reach for updates

Fuel should read to 2 % of full scale, speed and revs to 1 %.

There's a permanent 12 V feed and a switched one. Normal running is 9 to 16 V, but cranking on a cold morning dips to 6 V and the display must not blink or reset. Nothing in this car clamps a load dump, so if a battery terminal comes off with the alternator charging, assume 100 V decaying over 400 ms. It must also survive a reversed battery. Parked, it may take 0.5 mA to keep the clock, and the odometer must survive the battery vanishing at any moment.

The AM radio is the bit to lose sleep over. It sits a hand's width from the cluster. This board has a wide memory bus at about 100 MHz, a fast pixel bus and several switchers, joined to a long loom that makes a fine transmitter. I don't want to hear any of it from 530 to 1700 kHz on a weak station. And the sender inputs share that loom with ignition leads.

The board goes behind the panel in the original housing, so 165 x 100 mm at most and 18 mm deep including connectors. Loom connectors must face the back. It gets hot there: -20 to 75 °C with the sun on the glass. Locking connectors, please; type, layer count, supplies and input circuits are your call. I'll do firmware and artwork.
