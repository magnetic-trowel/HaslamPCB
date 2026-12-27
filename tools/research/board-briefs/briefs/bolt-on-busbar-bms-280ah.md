# Bolt-on 100 A protection board for four 280 Ah cells

Loose lugs and chafed sense wires are what strand our battery lighting trailers. I want one board bolted across the four cells, replacing every link, wire and separate BMS.

The cells are EVE LF280K, side by side with polarity alternating: 72 mm from cell to cell, 123 mm between a cell's two terminals. Terminals are aluminium with M6 threads only 6 mm deep, rated below 8 Nm. Clamped cells still swell and shift by up to a millimetre, and the terminals must not take that load.

Current is 100 A continuous in either direction and 150 A for 30 seconds, into an inverter with about 10,000 µF at its input. The board should lose no more than 15 W at 100 A, because the heat goes into the cells. Fitted copper bars are fine. Pack cables land on two M8 studs, with a fuse in the positive cable.

Protect each cell against over- and undervoltage, stop charging below 0 °C, survive a shorted output, and balance. Cell voltages must be true to 5 mV at full current, and pack current to 1 %. A loosening joint should raise a warning before it cooks.

Report over CAN, with a dry contact for "about to shut down". Trailers sit for three months, so idle draw must stay under 1 mA. Expect -20 to 45 °C and road vibration.
