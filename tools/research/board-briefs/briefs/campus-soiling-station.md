# Dirt meter for the college solar roof

Every spring the college argues about whether to pay for a wash of the 100 kW array on the workshop roof, which the students look after. I want a station that answers with a number: how much light the dirt is costing us, to within 1 %.

Two identical solar cells sit side by side in the plane of the array. Students wipe one every Monday and leave the other alone. Each is a single silicon cell behind glass whose short-circuit current follows the light: about 3 A in full sun, 3.6 A at a bright cloud edge. Beside them is a thermopile pyranometer, and a PT1000 is glued behind each cell plus one behind an ordinary panel.

**The cells.** These must be measured close to short circuit. Ours hold their current to 0.2 % as long as the cell itself sees less than 0.25 V. The leads are 4 m of 4 mm² cable each way, and that uses up more than half of it before the current even reaches your terminals. What is left has to cover everything on your board, terminals included, so the signal will be tiny too. I need the ratio between the two cells stable to 0.3 % over a season, whenever the clean one is above 1 A. We calibrate on a day when both are clean. The cells never switch off, so 3 A will arrive while the board is unpowered.

**The pyranometer.** It is passive and gives about 10 microvolts per W/m², so full sun is only 10 to 15 mV. At night it goes slightly negative and we want to see that. The electronics may add an offset of 0.5 W/m² and 0.1 % of reading, no more. It hangs on 15 m of shielded pair, up to 200 ohm source resistance, and its own calibration factor has to be stored on the board.

**Temperature.** The three PT1000s are on 10 m cables; 1 °C is good enough.

The board works out a daily soiling ratio from the hours around noon and keeps a year of minute averages on a memory card, with proper dates even after a power cut. A push button marks "just cleaned". The results go down to the plant room over RS-485 Modbus, 80 m of cable, and the same cable brings 24 V DC. Call it 15 to 30 V at the box, under 2 W. The microcontroller is your choice, with USB so students can reprogram it.

Some things I have learned the hard way. The array frames and the plant room are not at the same earth potential, and the inverters put switching noise on both. Nearby lightning has already killed one logger through its data cable. The box sits on a sunny roof, -15 to 65 °C inside, and warms from one side in the morning. Two different metals at slightly different temperatures make a few microvolts, which is an error I'd notice on the pyranometer, and it shares the box with three-amp terminals that run warm.

The students will wire this, so big terminals, clear labels, and no harm if a cell or the supply goes in backwards. Cells and sensors should enter on one side, the plant room cable on the other. Two layers would be easier for the class to study, but the measurement comes first. No display, no radio.
