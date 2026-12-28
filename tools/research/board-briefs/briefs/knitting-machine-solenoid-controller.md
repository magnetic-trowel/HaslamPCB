# Replacement controller for a 1980s electronic knitting machine

The hobby shield everyone fits won't go in the case, so wool gets in. I want one board for the old slot and harness, taking patterns by USB or Wi-Fi.

The slot is 285 x 48 mm, 15 mm high with plugs fitted, a screw in each corner. Harness plugs (2.5 mm pitch, single row) go along one long edge, USB at the right-hand end.

The plugs, in pin order:

- 10-way: solenoids 8 down to 1, then solenoid supply twice.
- 8-way: solenoids 16 down to 9.
- 10-way: 5 V out, ground, unused, encoder A, encoder B, belt phase, right end sensor, rest unused.
- 3-way: 5 V out, ground, left end sensor.
- Machine power: two wires, connector your choice.

The harness has slack; plug order is yours.

Machine power is unregulated, 16 V idle and 12 V loaded. It feeds the needle solenoids, 130 mA each; all 16 can be on together, and your board grounds them. Encoder and belt signals are 5 V logic. End sensors are analog, resting near 2 V and moving about 1 V up or down depending on the carriage.

A hard-pushed carriage passes a needle every 4.5 ms. A solenoid that lets go late moves the wrong needle.

The shield's other fault: when many solenoids fire, the sensor readings shift and the machine loses its place. Fix that.

No solenoid may stay on if the processor hangs or reboots.
