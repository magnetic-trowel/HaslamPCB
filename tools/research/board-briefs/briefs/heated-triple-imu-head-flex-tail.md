# Temperature-held triple IMU head on a flat flex tail

IMUs built into flight controllers drift as they warm, which spoils our navigation research on small multirotors and fixed-wing aircraft; even with a heater, one of the three can sit far from it and run 10 °C cooler than the others. We want a separate inertial head: one small rigid board, sitting on soft foam inside a vented cover, that keeps three dissimilar IMUs at one known temperature for whichever autopilot we plug in.

**Sensors.** Three six-axis IMUs from at least two makers. We have drivers for the BMI088 and IIM-42652; the third is your choice from another family. Each needs its own SPI bus (8 MHz or better), its own data-ready line and its own supply, so that one failure leaves the other two running. Add two barometers of different types and one three-axis magnetometer, on I²C. The IMU axes must be parallel or at right angles to each other.

**Thermal behaviour.** The normal set point is 45 °C, adjustable to 70 °C for calibration runs. From a cold soak at -20 °C the IMUs should reach 45 °C in under three minutes, then hold within ±0.3 °C in moving cabin air, with no more than 1 °C between any two of them. We estimate that a board of this size absorbs about 210 J on that climb and loses over 1 W at the top, so 2.5 W of heat is only just enough. The head should regulate by itself, without depending on autopilot firmware. The host only enables it, chooses the set point and reads the temperature. If a temperature sensor or controller fails, heating has to stop by independent means before 85 °C.

**Power.** The host supplies 4.75 to 5.4 V, shared with a radio, so expect tens of millivolts of ripple and occasional dips. Total draw must stay below 650 mA with the heater full on. We would like under 50 µV peak to peak (10 Hz to 100 kHz) on each gyro supply, including while the heater is regulating.

**Tail.** Up to 100 mm of thin flat flex to the host, preferably a stock 0.5 mm pitch cable we can replace. The tail is also a spring bridging the foam mount, so every conductor makes it stiffer, but fast clocks sharing it with few returns will corrupt each other. Choose the conductor count knowingly and tell us why. All logic is 3.3 V.

**Mechanics.** 30 × 30 mm at most, with the board under 10 g. The connector goes on one edge so the tail leaves flat. The foam holds the board by its outer border, about 3 mm wide, kept clear of parts on both faces except at the connector. The outline inside that is yours to cut up, provided the IMUs stay rigidly coupled to each other and do not sit on a piece that can ring below 1 kHz.

**What worries us.** Half an amp flowing round even a square-centimetre loop makes about 1.5 µT at 15 mm, roughly a 4° heading error at our latitude, coming and going with the control loop. We want the magnetometer to shift by less than 0.1 µT between heater off and full on. The barometers need free air, but not a draught or direct light.

Heater type, control method, regulators, magnetometer position and the thermal break are yours to decide. Host adapters, foam, cover and calibration firmware are ours.
