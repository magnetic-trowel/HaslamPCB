# Six-cell oxygen sensor checker for a pressure pot

Closed-circuit divers bring me their oxygen cells once a year to be checked. An old cell can read perfectly in air, and in pure oxygen at the surface, and then flatten out at the pressures used underwater. The rebreather believes it and adds too much oxygen. The only honest check is to raise the oxygen pressure in a small pot and see whether the output keeps climbing in a straight line.

I have the pot. It takes six cells, and I fill it by hand with pure oxygen, up to 2 bar absolute. I need the electronics that sit beside it and send readings to a laptop. It never goes on a dive and controls no gas.

**The cells.** Each is a two-wire galvanic source giving 7 to 28 mV in air, in proportion to oxygen pressure, so up to about 270 mV at the top of my range. The types I see already have their load resistor and temperature compensation inside. The board should therefore barely load them, 1 Mohm or more. I'd also like to switch a 10 kohm load across each cell on command, since some handsets present about that. A cell may be missing, dead, shorted, or connected backwards.

**The pot.** One pressure transmitter, 0 to 3 bar absolute, 5 V supply, 0.5 to 4.5 V output that scales with its supply. One 10 k NTC thermistor strapped to each cell body, to 0.3 °C between 10 and 40 °C. It all arrives on half a metre of cable, on one locking connector.

**What the numbers have to do.** I reject a cell that falls 3 % short of a straight line at 1.6 bar. The transmitter takes up part of that, so I want each cell voltage right to 0.2 % of reading from 7 mV upwards, and pressure read to 0.1 % of full scale on top of the transmitter's own error. Log everything 10 times a second, so I can compare how fast cells respond; good ones take 6 to 15 s to reach 90 %.

**What worries me.** The pot is metal and gets damp, so there may be 100 kohm or so between one cell's terminals and the next, or to the pot wall. The pot is earthed through the pipework and the laptop may be earthed through its charger. I must not end up accusing a good cell because of current my own tester pushed through it, or because of its neighbour. Isolate the USB side from the measuring side, and don't tie the cells together at one terminal without convincing yourself it's harmless.

The board must also be able to check itself. Before each run I want it to prove its zero, prove its gain against something independent of the converter's own reference, and show any leakage. If a check fails, the run is marked invalid.

Power is the laptop's USB-C port, 5 V, and 250 mA should be plenty. It appears as a serial port and streams plain text. No wireless. One red/green light per cell, set by my software.

It will live in a plastic box about 130 x 90 mm inside, cell plug at one end, USB at the other, at 10 to 35 °C with salt on everybody's hands. How you get six floating sources into a converter, or several, is up to you. Relief valve, plumbing and oxygen cleaning are mine.
