# Ultrasonic register for village water meters, one cell for 15 years

Mechanical water meters stop noticing small flows after a few years, so a toilet that trickles all winter never shows. Our volunteer-run cooperative has about 300 of them. We have pipe sections with two 1 MHz piezo transducers already fitted and need the electronics that turn one into a meter.

The measuring tube is 15 mm bore with 100 mm between transducers, sound travelling along the flow. Each transducer has a 30 cm twisted pair and looks like roughly 1 nF. Flow runs from 2 L/h, which is the trickle we want to catch, up to 2,500 L/h, and backwards sometimes.

At 2 L/h the upstream and downstream travel times differ by about 300 picoseconds out of 68 microseconds. Any difference between the two directions inside the electronics looks like water somebody used, and we will be sending bills. I need the zero to stay within 50 ps from 2 to 30 °C water and as the parts age, and readings good to 5 % above 20 L/h after we calibrate against a bucket and scale.

Once a day it sends its total by LoRaWAN on 868 MHz at 14 dBm, plus an alarm the same hour if flow has not stopped for a day. The antenna sits in the pit lid on 1.5 m of 50 ohm coax. Transmitting takes around 50 mA for up to two seconds.

Power is one C-size lithium thionyl chloride cell, 3.6 V and about 8 Ah new, soldered in. Everything together, leakage included, must average below 35 µA. These cells go sleepy when lightly loaded and their voltage collapses at the first heavy pulse, yet the daily message still has to get out in year 15.

The pits flood, and range from -10 to 45 °C. We pot the board and cell completely, so there is no connector to reach afterwards: programming happens before potting, and a magnet held to the outside should start the installation check. The total must survive a reset. Choice of processor, timing method and radio is yours; meter approval is a separate job.
