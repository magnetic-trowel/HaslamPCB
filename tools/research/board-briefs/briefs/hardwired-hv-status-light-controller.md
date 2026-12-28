# Hard-wired red/green high-voltage light controller for an electric race car

A light on the roll hoop of our Formula Student car shows whether it is safe to touch. We need the controller behind it. Inspectors test it by breaking things.

**Red** flashes at 2 to 5 Hz, 50 % duty, whenever the inverter's DC-link capacitors are above 60 V. It should switch between 55 and 60 V; the bus reaches 588 V.

**Green** is steady only when both main contactors and the precharge relay are mechanically open and the vehicle side of the contactors is below 60 V.

The two decisions must be independent: separate sensing, no cross-check, and both lights on together is legal and must not be suppressed. No software or programmable logic.

Each contactor and relay has a dry auxiliary contact that closes with the main contact, so a broken wire looks like a safely open contactor. We also bring in the three 12 V coil commands. If a contact or the green voltage sensor disagrees with the commands, green must go off and stay off until the 12 V supply is cycled. Normal driving must never trip this: contactors take tens of milliseconds to move, precharge about 2 s, and the bus up to 5 s to discharge.

The board sits in the sealed enclosure that holds both contactors and inverter, with two separate high-voltage input pairs, one per light. These tap busbars that can deliver thousands of amps. High voltage must stay isolated from the 12 V side, and the rules ask for 12.7 mm across a bare board surface, 9.5 mm across a cut slot, or 4 mm under conformal coating. That applies under isolating components too.

Power is a 12 V LiFePO4 battery, 11 to 14.6 V, switched with the car. The lamp is 3 m of cable away and contains only LEDs: two in series per colour, 600 mA, about 4.5 V for red and 6.5 V for green. A cable that is cut or shorted to chassis must not damage the board. A second green output, 12 V at up to 100 mA, drives the dashboard "TS off" lamp.

Ambient reaches 60 °C, with a 500 A inverter alongside. Add small red and green indicators for testing without the lamp.
