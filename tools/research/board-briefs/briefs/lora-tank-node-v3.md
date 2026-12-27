# Battery LoRa node for two submerged tank level probes

We have a dozen concrete water tanks spread over a hill farm. I want a small box on a post beside each tank that reads the level once an hour and sends it over LoRaWAN to the gateway on the barn roof, about 2 km away across open fields. There is no mains and no earth rod at the tanks. It has worked if I hear about an empty tank from my phone and nobody opens the box for five years.

Each tank has two chambers joined by a pipe, with a level probe in each, so I can see when the pipe blocks. The probes are the ordinary submersible pressure type, two-wire, 4-20 mA for 0 to 5 m of water. Each needs 12 to 36 V across its own terminals and about a second after power-up before the reading is good. Each hangs in its chamber on its own 30 m of cable. Each probe's steel body is tied to its loop negative, so the water is electrically part of the loop, and it joins the two loops together. On a two-channel logger I tried, plugging in the second probe changed the reading of the first. So the two loops must be galvanically isolated from each other and from the rest of the board, supply and signal both. They can be read one after the other. I'd like the board to add no more than 5 mm of water to the probe's own error over the whole temperature range. For each probe, a cut cable, a shorted cable and a real reading of "empty" must be three different messages, and a cable chewed through to a dead short must not flatten the supply.

Power is one 3.6 V lithium thionyl chloride D cell (ER34615 type, 19 Ah), in a holder on short leads. After months of near idle those cells dip badly when a real load arrives, worse in the cold. The unit I tried first reset itself on winter mornings, right when it switched a probe on. The cell must not be damaged if somebody fits it backwards, and nothing may ever push charge into it. Between readings the whole board, with both probes still wired up, should average under 15 µA.

My LoRaWAN firmware already runs on the STM32WLE5, so please stay with that chip or a module built around it. We are on the 868 MHz European band. 14 dBm is plenty of transmit power, and a message is only a few bytes: both levels, supply voltage and a fault code. The antenna is a 50 ohm whip on the lid of the box, reached by a short coax pigtail from a connector on the board.

I also need a programming header, serial on pins, a button that forces a reading and transmission, and an LED.

The box is polycarbonate, -20 to 50 °C, and damp inside whatever I do with the gland. The board hangs upright and must fit within 110 x 70 mm, with the holder for the cell below it. The probe cables come in through the bottom, so their screw terminals belong on the bottom edge. The radio end is the top.

Two things worry me. The probe cables are long wires running out to a wet tank, past an electric fence, in thunderstorm country, and they end a few centimetres from a microamp-level sleeping circuit; whatever you add to protect them must not leak enough to spoil the reading or the battery life. And the probe supply will be a switcher on the same small board as a receiver that has to hear a weak downlink.

How to make the isolated loop voltages, how to measure the currents and bring the readings across, and whether to use a module or the bare chip are up to you. Gateway, server and box are my problem.
