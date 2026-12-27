# One-piece buried soil probe that times a fast edge along its own blade

Fertiliser salts build up through the season on the irrigated plots we study, and the cheap capacitive stakes we have been using shift with salinity and temperature until they tell us more about the fertiliser than the water. True time-domain probes do not have that problem, but they need a reflectometer and coax, and we want sixty measuring points. So we want instrument and waveguide on one circuit board, buried for a season or longer.

The lower part of the board is the sensor: a blade 120 mm long and about 30 mm wide, with a point cut on the end so it can be pushed into a pilot slot, carrying a printed transmission line. The upper part, no larger than 50 x 45 mm, holds the electronics and will be potted in epoxy with the cable. The board launches a step into the line, observes the reflection from the far end, and reports the travel time. No bare metal may touch the soil, so the line stays under solder mask or another coating you recommend.

For scale: with the field shared between soil and laminate, I estimate a round trip of about 1.6 ns in dry soil (5 % water) and 3.2 ns at 40 % water by volume, or roughly 45 ps per percent of water. We want repeatability of 0.5 % water, which leaves about 20 ps for everything, after whatever averaging you like, and the instrument's own drift from 0 to 45 °C has to fit inside it. We will correct for the soil's temperature dependence and do the calibration ourselves. An edge of 200 ps or faster at the start of the blade should be adequate.

Salt makes this harder. In soil with a bulk conductivity of 2 dS/m the returning edge keeps only about a quarter of its height and is badly rounded. A fixed threshold would then report a later arrival and we would read it as water. The probe must also measure how much the reflection has been attenuated, so that we can correct the timing and estimate bulk conductivity to about 10 % between 0.1 and 2 dS/m. Above that, an honest "too salty" flag is preferable to a number.

The head also needs a soil temperature reading good to 0.3 °C.

The cable is three wires carrying SDI-12 to our existing loggers: 12 V nominal (9.6 to 16 V at the logger), ground, and the 1200 baud data line. Runs reach 60 m, with ten probes on a bus, across open fields where nearby lightning is routine. Average consumption matters because a station lives on one 18 Ah battery for six months with a reading every fifteen minutes. Please stay below 60 mA for no more than two seconds per reading, and below 50 µA asleep while still answering a wake-up from the logger.

Two things worry me. The step from the potted electronics to the soil-loaded blade produces its own reflection, only about a nanosecond and a half before the one we care about when the soil is dry, and it will change if the epoxy or the laminate takes up water. Tell us what the edge finish and coating should be.

How the edge is generated and timed, the line geometry, and the processor are your decisions. We can accept four layers. Loggers, enclosure mould and the soil model are ours.
