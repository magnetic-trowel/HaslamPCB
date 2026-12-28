# Wall thermostat for 120 V two-pipe fan-coil units

The old dial thermostats on our condo tower's 210 fan-coil units are failing, and 24 V smart ones don't fit the system. The units sit on two-pipe risers: the plant decides by season whether the water is hot or chilled, and the wall control only runs a three-speed fan. I need a replacement my crew can forget.

At the box we have 120 V 60 Hz hot, neutral, ground, and three wires to the motor taps (high, medium, low). The motor runs at up to 4 A and starts at several times that. Two taps energised together will cook a motor, so that must be impossible whatever the firmware does, including during a speed change or a reset. After a power cut it should carry on by itself.

A 10k thermistor strapped to the pipe, on up to 3 m of lead running beside the mains wiring, tells it whether the water is hot or cold. My people handle that sensor with the power on, so treat it as something a person touches.

On the front: a push-to-turn knob, a small OLED that sleeps, and Wi-Fi to our building server. Our firmware is on the ESP32-C3. It must work normally with the network down.

Room temperature has to hold within 0.5 °C. The last sample we tried read 3 °C high after an hour because its supply, relays and radio were warming its own sensor, and the error changed with fan speed. I'd like under 0.8 W of heat with the fan off, under 1.6 W at full motor current, and the sensor reading room air, not our board.

Everything is one board in a plastic cover on the wall, no larger than 110 x 70 mm. Tall parts can reach back into the single-gang box, but only through a 45 x 70 mm opening and no deeper than 40 mm. Front parts stay under 10 mm. The box may be metal, so the antenna can't be behind that opening.

A failed motor or a surge should cost me a fuse or one thermostat, never a fire. Leave proper reinforced spacing between mains and anything reachable. I want ten years out of the relays, at perhaps thirty starts a day.
