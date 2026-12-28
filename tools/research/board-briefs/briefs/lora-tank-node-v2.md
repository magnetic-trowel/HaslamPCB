# Battery LoRa node for a submerged tank level probe

We have a dozen concrete water tanks spread over a hill farm. I want a small box on a post beside each tank that reads the level once an hour and sends it over LoRaWAN to the gateway on the barn roof, about 2 km away across open fields. There is no mains and no earth rod at the tanks. It has worked if I hear about an empty tank from my phone and nobody opens the box for five years.

The level probe is an ordinary submersible pressure type, two-wire, 4-20 mA for 0 to 5 m of water. It needs 12 to 36 V across its own terminals and about a second after power-up before the reading is good. It hangs in the tank on 30 m of cable. The probe's steel body is tied to its loop negative, so the water is electrically part of the loop. I'd like the board to add no more than 5 mm of water to the probe's own error over the whole temperature range. A cut cable, a shorted cable and a real reading of "empty" must be three different messages, and a cable chewed through to a dead short must not flatten the supply.

Power is one 3.6 V lithium thionyl chloride D cell (ER34615 type, 19 Ah), in a holder on short leads. After months of near idle those cells dip badly when a real load arrives, worse in the cold. The unit I tried first reset itself on winter mornings, right when it switched the probe on. The cell must not be damaged if somebody fits it backwards, and nothing may ever push charge into it. Between readings the whole board, with the probe still wired up, should average under 15 µA.

My LoRaWAN firmware already runs on the STM32WLE5, so please stay with that chip or a module built around it. We are on the 868 MHz European band. 14 dBm is plenty of transmit power, and a message is only a few bytes: level, supply voltage and a fault code. The antenna has to be part of the circuit board itself, inside the closed box: cattle rub on the posts and snap off anything that sticks out. No whip, pigtail or stick-on antenna, please.

I also need a programming header, serial on pins, a button that forces a reading and transmission, and an LED.

The box is polycarbonate, -20 to 50 °C, and damp inside whatever I do with the gland. The board hangs upright and must fit within 110 x 70 mm, with the holder for the cell below it. The probe cable comes in through the bottom, so its screw terminals belong on the bottom edge. The radio end is the top.

Two things worry me. The probe cable is a long wire running out to a wet tank, past an electric fence, in thunderstorm country, and it ends a few centimetres from a microamp-level sleeping circuit; whatever you add to protect it must not leak enough to spoil the reading or the battery life. And the probe supply will be a switcher on the same small board as a receiver that has to hear a weak downlink.

How to raise the loop voltage, how to measure the current, and whether to use a module or the bare chip are up to you. Gateway, server and box are my problem.
