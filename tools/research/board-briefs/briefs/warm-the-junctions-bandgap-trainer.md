# Bandgap reference trainer built from discrete transistors

A bench board for second-year electronics students. They warm ordinary transistors, watch one voltage fall and another rise, and find the sum stays near 1.2 V. They solder it themselves in one lab session and measure with handheld multimeters.

**Circuit**
- Bandgap core from separate TO-92 NPN transistors, 2N3904 or similar; an op-amp may close the loop. No reference IC, matched array or processor.
- Through-hole, laid out to read like the schematic.
- Starts by itself at every power-up.

**Measurements**
- Posts for the junction voltage, the difference voltage, its scaled-up version and the sum.
- A 10 megohm meter on a post must not shift the sum by more than 1 mV. Shorting any posts together must do no damage.
- After students trim it, the sum moves less than 10 mV as the transistors go from 25 to 55 °C.

**Heat**
- On-board heater, switched by the student, reaching 55 °C within five minutes. Left on, nothing touchable exceeds 60 °C.
- A post showing transistor temperature, good to 2 °C.
- The transistors must warm together. With an eight-to-one current-density ratio, for example, 0.1 °C between the two groups moves the sum by about 2 mV. The resistors and op-amp should stay near room temperature.

**Supply**
- 9 V DC plug-in adapter, 500 mA, barrel jack. Someone will reverse it.

Two layers. Heater, trim method and size are up to you.
