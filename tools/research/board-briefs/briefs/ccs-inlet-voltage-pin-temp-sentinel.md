# Voltage and pin temperature sender for a DC charging inlet

The board that measured voltage at my car's CCS inlet has died. It was an Arduino Pro Mini, some resistors, a 5 V isolating brick and an optocoupler, hand-wired in heat-shrink. It couldn't see reversed polarity, and it knew nothing about temperature.

The replacement sits in a small potted box behind the inlet and reports to the charge controller, 2 m away, over CAN at 500 kb/s. The controller uses the voltage to decide when the contactors may close, then watches the two DC pins while up to 200 A flows. If the inlet side dies, report a fault, never 0 V.

**High-voltage side**

- DC+ and DC-, measured from -500 to +500 V. My pack is 400 V nominal. Within 1 % of reading above 200 V and within 5 V below that, updated 20 times a second.
- A second, separate voltage reading good to about 5 %, so that one drifted resistor can't quietly tell the controller the inlet is dead.
- Two PT1000 sensors on 150 mm leads, one clamped to each DC terminal. 3 °C at 90 °C is fine, once a second. An open or shorted sensor is a fault, never a cool pin.

The film between each sensor and its terminal is thin and I don't trust it. Assume one sensor is sitting at DC+ and the other at DC-, with the full 500 V between them. I want reinforced insulation between anything at the inlet and the 12 V side. The old brick's "1 kV" was a factory test, not a rating.

The car also has an insulation monitor. Draw no more than 0.25 mA between the poles at 500 V, and put no resistor from either pole to chassis.

**Low-voltage side**

One four-way pigtail carries switched 12 V, ground and CAN. The supply is 9 to 16 V with the usual car transients; stay under 100 mA. All power for the inlet side has to come across from here.

The space is about 70 x 45 mm and 20 mm high, -30 to 85 °C. High voltage enters at one short end, 12 V at the other. The split, the processor and the CAN messages are up to you.
