# 1.0 V, 10 A solder-down tile, about 2 mm tall

Our camera's FPGA board is finished except for its core supply. The only space left is on the back, behind the FPGA, 3 mm from an aluminium heat spreader. We need a tile that reflows there.

Input is the camera's 12 V rail, within 10 %. Output is 1.0 V at 10 A continuous. The FPGA can step by 5 A in a microsecond, and must see 0.95 to 1.05 V at its balls throughout. The host has 100 µF of ceramic there; any more goes on the tile. Also needed: enable and power-good at 3.3 V, and remote sensing.

Everything has to stay below 2.3 mm above the host, counting the tile's own board, solder and part tolerances. It can cover 12 x 15 mm, with pads underneath or on the edges and parts on top only.

Heat worries us most. Parts this thin are inefficient, and we expect 2 to 3 W lost in a fingernail. The host copper is already at 65 °C; a soft pad to the spreader, at 55 °C, is allowed.

The image sensor's supplies run on the host's next layer, so as little switching current as possible should leave the tile. How you convert, and the pad pattern, are yours; send us the land pattern. First build is 50 pieces.
