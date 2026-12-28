# Solar LoRa node for a submerged tank level probe

We have a dozen concrete water tanks spread over a hill farm. I want a small box on a post beside each tank that reads the level once an hour and sends it over LoRaWAN to the gateway on the barn roof, about 2 km away across open fields. There is no mains and no earth rod at the tanks. It has worked if I hear about an empty tank from my phone and nobody opens the box for five years.

The level probe is an ordinary submersible pressure type, two-wire, 4-20 mA for 0 to 5 m of water. It needs 12 to 36 V across its own terminals and about a second after power-up before the reading is good. It hangs in the tank on 30 m of cable. The probe's steel body is tied to its loop negative, so the water is electrically part of the loop. I'd like the board to add no more than 5 mm of water to the probe's own error over the whole temperature range. A cut cable, a shorted cable and a real reading of "empty" must be three different messages, and a cable chewed through to a dead short must not flatten the supply.

Power is a small solar panel on the post, 6 V and 1 W nominal, up to 8 V open circuit on a cold bright morning, on 1 m of cable, charging supercapacitors. I don't want any battery in the box, neither primary nor rechargeable. From full, the supercaps have to carry the node through five days with no useful sun, still sending every hour, and that has to hold when they have aged and lost a third of their capacitance. If they do run flat, the node must start again on its own when the sun returns, including at dawn when the panel gives only a few milliamps and the voltage creeps up slowly. The panel must not be able to overcharge them in a week of summer sun, and must not drain them at night. Between readings the whole board, with the probe still wired up, should average under 15 µA; leakage inside the supercaps comes on top of that, and the five days must allow for it.

My LoRaWAN firmware already runs on the STM32WLE5, so please stay with that chip or a module built around it. We are on the 868 MHz European band. 14 dBm is plenty of transmit power, and a message is only a few bytes: level, supply voltage and a fault code. The antenna is a 50 ohm whip on the lid of the box, reached by a short coax pigtail from a connector on the board.

I also need a programming header, serial on pins, a button that forces a reading and transmission, and an LED.

The box is polycarbonate, -20 to 50 °C, and damp inside whatever I do with the gland. The board hangs upright and must fit within 110 x 70 mm, with space below it for the supercaps if you would rather not put them on the board. The probe and panel cables come in through the bottom, so their screw terminals belong on the bottom edge. The radio end is the top.

Two things worry me. The probe cable is a long wire running out to a wet tank, past an electric fence, in thunderstorm country, and it ends a few centimetres from a microamp-level sleeping circuit; whatever you add to protect it must not leak enough to spoil the reading or the reserve in the supercaps. And the probe supply will be a switcher on the same small board as a receiver that has to hear a weak downlink.

How to raise the loop voltage, how to measure the current, and whether to use a module or the bare chip are up to you. Gateway, server and box are my problem.
