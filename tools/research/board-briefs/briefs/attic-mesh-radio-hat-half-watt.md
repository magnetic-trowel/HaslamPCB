# Half-watt LoRa HAT for a mesh base station in the attic

Our neighbourhood mesh needs a base station, and I have a Raspberry Pi 4 in the attic to run it. The HATs I've found stop at 22 dBm and hide the radio behind a serial port. The mesh software wants an SX1262 directly on SPI, so I need that, with 27 dBm at the antenna connector.

It only has to cover 869.4 to 869.65 MHz, where I'm allowed that power for 10 % of the time. Software must be able to turn it down. Harmonics have to stay legal at full power.

A transmission can last two seconds. I expect 0.35 to 0.5 A from the header's 5 V pins during it, and the Pi is already leaning on that supply. The rest of the time it listens for very faint signals a couple of centimetres above a noisy computer.

The antenna is on the roof, on 10 m of coax with a proper arrester where it enters the house. The board's edge connector is SMA and should survive what gets past the arrester, plus static. One day someone will transmit with the cable off, and that mustn't kill it.

Please follow the HAT+ rules, including the ID EEPROM and the Pi's standby state, where 5 V is on and 3.3 V is off. It must never transmit while booting. My Pi has a fan cooler, so leave room underneath.
