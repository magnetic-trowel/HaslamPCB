# Radon monitor base: 2 kV collection chamber with alpha energy sorting

**Purpose.** Hourly radon readings for building surveys, instead of a weekly average. Air diffuses through a filter into a 1 litre plastic chamber, metallised on the inside only, 110 mm bore. The wall sits at about +2 kV, which drives the positively charged radon progeny onto a silicon photodiode near ground potential. The board counts each alpha and records its energy.

**Mechanical.** The board is the chamber floor. The photodiode faces up at the centre; everything else goes underneath or outside the bore. No light may reach the diode through or around the board. Maximum 140 x 140 mm. The unit stands in cellars, 5 to 35 °C, up to 85 % RH.

**Detector.** Hamamatsu S3590-09 or similar: bare 10 x 10 mm silicon PIN, 40 pF at 70 V, hand-fitted by us. A window would stop the alphas.

**Signal.** 6.0 MeV (Po-218) gives about 0.27 pC, 7.7 MeV (Po-214) about 0.34 pC. Old Po-210 at 5.3 MeV builds up on the diode and must be told apart from Po-218. Electronics contribution to resolution: under 150 keV FWHM.

**Rate.** At the 148 Bq/m³ action level expect one or two counts per minute in each line. False counts in those energy windows: fewer than two per hour, with the high voltage on.

**High voltage.** Adjustable 1.5 to 2.2 kV, load essentially leakage only. Monitored, because collection efficiency follows it. Fault current must be harmless to a person, and the wall must fall below 50 V within 10 s of switch-off.

**Power and data.** USB-C, 5 V, under 200 mA. The same port streams events and downloads a year of hourly spectra held on board. Also needed: humidity, temperature and pressure of the incoming air, a real-time clock that survives unplugging, one button, one LED.

**Known problem.** The chamber wall couples capacitively to the diode. With only 0.2 pF between them, a 100 mV step on the wall looks like 450 keV. Our prototype counted its own corona on damp days and jumped when the table was knocked. A detected disturbance should be flagged, not counted.

**Open.** High-voltage generator, preamplifier, pulse digitising, microcontroller, shielding method, and how the wall connection is made.
