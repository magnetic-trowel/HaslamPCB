# Water-level puck that hangs under an iron manhole cover

Blocked storm drains go unnoticed until the street floods, and a town drainage department wants earlier warning. This is a student project for them, with money for ten boards and one respin, so the first version must be close.

Each puck hangs from the underside of a cast-iron street cover and looks straight down at the water, 0.3 to 3 m below. Every 15 minutes it takes a level reading good to 2 cm. Once a day it sends the 96 readings over NB-IoT, and it calls in at once if the water passes a limit we set. There is no budget for second visits, so we need five years from one D-size lithium thionyl chloride cell, nominally 19 Ah. The network is European, bands 8 and 20, up to 23 dBm.

**The antenna.** It ends up right under a thick iron plate. Covers differ, so the gap from board to iron will be anywhere between 25 and 60 mm. We want at least 6 dB return loss on the band in use, uplink and downlink (791 to 862 or 880 to 960 MHz), at any gap in that range, and not by burning the power in a lossy match. One band at a time is enough, and the unit may adjust itself. On-board or a separate part beside the board is up to you, but it must fit inside our round housing, 120 mm internal diameter and 60 mm deep, with the cell in there too. We have access to a network analyser and need a way to measure the antenna and the radio separately and to retune without a respin.

**The energy.** In poor coverage the network makes the modem repeat itself up to 128 times, and that dominates the battery. We derated the cell to 12 Ah for cold and age, which gives about 80 J a day for everything. Our split is 45 J for the radio in the worst chamber, 15 J for the 96 readings, 4 J for sleep (about 13 uA) and 16 J margin.

These cells also hate pulses. After months of sleeping they come up slowly, and at 0 °C ours sagged badly under a few hundred milliamps, so the modem browned out while attaching, over and over. The supply has to carry a whole bad-coverage session, over half a minute of it transmitting, on a cell that is four years old.

The level sensor can be radar or ultrasound. The lid drips with condensation and there are step irons near the beam, and the sensor needs a clear view out of the bottom of the housing while the antenna sits at the top. We also want temperature and the cell voltage under load.

Installers wear gloves. Waking the unit with a magnet, then a light for "attached" or "failed", would do. A nano SIM socket is fine. We need a programming and serial header for the lab.

The chambers run -10 to 30 °C at close to 100 % humidity, sometimes submerged for hours, with enough hydrogen sulphide to blacken exposed silver and copper. We'll pot or coat it, but tell us what mustn't be covered. The department is only giving us chambers it has classed as non-hazardous, so explosive-atmosphere certification is out of scope.

Processor, modem, sensor and power scheme are your choice. Four layers is fine. Please use a pre-certified modem we can buy in tens.
