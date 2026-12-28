# Dual wideband lambda controller, V-engine

Sealed engine-bay box, one Bosch LSU 4.9 per exhaust bank. Tuners log both banks on a dyno, then leave it fitted.

Interfaces, all on one edge, sealed connectors:

- 2 x LSU 4.9, six wires each, including the plug's trim resistor, which must be read
- CAN, 500 kbit/s
- 2 x 0-5 V analogue outputs to the ECU, plus its sensor ground
- Switched battery and chassis ground

Limits:

- Full operation 10.8-16.5 V. No reset when cranking to 6 V (heaters may pause). Survive reversed battery, 24 V jump start and load dump.
- Heaters: 7.5 W each when hot, nearly 5 A each at switch-on when cold, chopped at 100 Hz or faster. Warm up gradually or condensation cracks the ceramic.
- Pump current: ±2.5 mA, within 10 µA (about 0.003 lambda when rich).
- Cell held at 450 mV and kept at temperature by its own resistance, nominally 300 ohm. Never load it above 250 µA.
- -40 to 105 °C, constant vibration.

Heater amps share a plug and cable with those microamps, and the resistance test signal goes into the very cell being measured. Neither may show in lambda.

Our present controllers read wrong at the ECU because the two grounds differ by up to 200 mV with heaters running.

Any sensor wire may short to battery or ground. That bank shuts down and reports invalid on CAN and analogue; the other keeps working.
