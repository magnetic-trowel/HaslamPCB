# Amp-hour counter shield for a 12 V solar bank

Our small cabin solar kits need a battery fuel gauge, built on an Arduino Uno R3. The shield counts charge in and out of a 200 Ah, 12 V lead-acid bank, using the 100 A, 75 mV shunt already bolted in the battery's negative lead.

The large currents are easy: up to 40 A charging, and 100 A out for a minute or two when the inverter starts a kettle. The small ones are the trouble. On a winter night the cabin draws 50 mA, only 37.5 µV across that shunt, and any fixed error is added up for weeks. I want the zero to stay within 5 mA between 0 and 40 °C, which is about 3.6 Ah a month. Within 1 % is fine at the high end. The inverter pulls its current in 100 Hz lumps, and the count has to follow the true average.

The shunt is 1.5 m away on a twisted pair. The shield also measures battery voltage, which the sketch uses to recognise a full battery and reset the count.

Power comes from the same battery: 10 to 15 V normally, 16 V when equalising, plus whatever a long cable does when the inverter lets go. Please power the Uno from the shield too, 5 V at up to 300 mA with a small display fitted. Its own regulator gets too hot from 16 V. What the gauge itself uses has to appear in the count.

Two habits of our customers matter:

- They plug a laptop into the Uno's USB while the battery is connected. That must not harm anything, and the laptop's ground must not upset the reading or carry battery current.
- They open the serial monitor, which resets the Uno. The count so far must survive that.

Normal Uno shield outline, clear of the USB and power sockets underneath, with stacking headers so a relay or radio shield can go on top. Leave SPI free. We need a four-pin I2C display connector and pluggable screw terminals for the battery and shunt. The shunt wires come straight from a bank that can melt a spanner, so tell us what fuses belong at the far end.
