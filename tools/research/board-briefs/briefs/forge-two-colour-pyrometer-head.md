# Two-colour temperature head for a forge and induction heater

Our single-colour sensor reads low whenever scale or smoke covers the steel, and the induction heater then overcooks the part. I want a two-band ratio sensor for 600 to 1400 °C.

The detector is settled: Hamamatsu K1713-05, silicon stacked on InGaAs in a TO-5 can. With our lens I expect 40 nA from the silicon at 600 °C and 140 µA at 1400 °C; the InGaAs gives 0.1 to 30 µA. Smoke can cut both to a tenth and the reading must hold: within 5 °C at 600 °C and 10 °C at 1400 °C, after calibration, at 100 readings a second.

Power is shop 24 V DC, 18 to 30 V. Output is 4-20 mA for 600 to 1400 °C into a 250 ohm controller input, over 10 m of cable. Cold steel reads 4.0 mA. Any internal fault must go below 3.6 mA, because a controller that sees "cold" adds heat. Add a 3.3 V serial header for a set-up display and calibration.

The electronics fit a 40 mm bore tube, so a round board or stack under 38 mm, detector centred in front, cable behind. The head reaches 60 °C, where detector leakage is many times its room-temperature value and can upset the silicon signal from cooler steel. The heater, tens of kilohertz and several kilowatts, runs half a metre away.

Reverse wiring must not kill it.
