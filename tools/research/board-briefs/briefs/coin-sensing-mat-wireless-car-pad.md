# Coin-sensing mat tile for a wireless car charging pad

The thin mat on top of our 3.7 kW wireless parking pad got crushed by a trolley jack, and the maker no longer sells it. Its job was to notice a coin, washer or foil wrapper lying on the pad, which get hot enough at full power to scorch things. I want to rebuild it.

The pad is 500 x 500 mm, so I'm thinking of four identical tiles in a square. Each senses over 250 x 250 mm, with its electronics on a strip up to 50 mm wide along one side, hanging outside the pad. The sensing area has to be bare board, 1.6 mm, with no parts on either face, under a flat plastic cover. Strip parts can be 8 mm tall.

**What it must find:** a 23 mm coin or a 30 mm square of foil-backed paper, flat on the cover 3 mm above the board. Anywhere, including the joints between tiles. The old mat had dead spots where a coin right on the line between two coils cancelled itself out. Half a second is fine. It must work with the pad silent, even for a coin already there at power-up, and all through charging.

**The awkward part:** the pad runs at 85 kHz. A ten-turn test loop, 40 mm square, laid on it gives about 9 V peak at full power, while a coin changes a coil's inductance by a couple of percent at best. The same field heats copper: a wide strip or a closed ring in the sensing area becomes a hot plate. The car arriving overhead and weather from -20 to +60 °C both shift the readings too, and neither is a coin.

**Connections:** 12 V in, 10 to 15 V, up to 200 mA per tile. RS-485 at 115200 baud, chained through all four tiles and 5 m back to the pad controller, reporting which area tripped. Separately, a "clear to charge" contact, isolated, 24 V at 50 mA. The four are wired in series, so a tile that is dead, confused or has a broken coil must open its contact.

Coil shape, sensing method and processor are up to you. Sealing, the cover and the pad's own electronics are mine.
