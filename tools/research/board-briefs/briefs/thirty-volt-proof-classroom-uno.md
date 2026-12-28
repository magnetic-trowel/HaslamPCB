# Uno-shaped teaching board that shrugs off 30 V on any pin

A technical school kills several microcontroller boards a month. The causes never change: an output shorted to ground, two outputs tied together, 24 V from a PLC trainer on an input, a motor hung straight on a pin. I want a board on which none of that is an event. The student sees a red light beside the offending pin, removes the wire, and carries on without a reset or a fuse change.

It takes standard Uno shields, so header positions, mounting holes and the 68.6 mm by 53.4 mm outline are given. If the protection will not fit, the board may grow by up to 30 mm at the end away from the USB connector. Leave shield clearance above it. Logic is 3.3 V. Any microcontroller with native USB, a 12-bit ADC and a maintained Arduino core will do.

**The twenty signal pins.** Each must survive anything from -30 V to +30 V, continuously, powered or unpowered, whether the pin is an input, driven high or driven low. Pin-to-pin and pin-to-rail shorts likewise, plus 8 kV contact ESD and the kick from a small motor. Yet each must still be useful:

- source or sink 15 mA with at least 2.4 V high and at most 0.6 V low at the header, eight pins at a time
- carry SPI at 4 MHz and I2C at 400 kHz to a shield
- accept 5 V logic as a normal high, with no fault light
- on the six analog pins, read a 10 kohm potentiometer with the protection adding no more than 3 counts of error at 12 bits, up to 40 °C

Those pull against each other. The common remedy is a resettable fuse of a couple of hundred ohms per pin, which would drop over 3 V at 15 mA and leaves nothing for the LED. On the analog side a count is 0.8 mV, so a microamp of clamp leakage through the potentiometer uses up the whole allowance.

Then follow the fault current. Clamped into the 3.3 V rail, it lifts the rail and everything on it. And limiting alone is not enough: 30 V across a 20 mA limiter is 0.6 W, and a shield plugged in one row off can do that to many pins together. All twenty at +30 V indefinitely is a case I will test. Nothing should become too hot to touch, about 60 °C in a 25 °C room.

**The power pins.** The same 30 V, either polarity, may land on 5V, 3V3, VIN, RESET, AREF or IOREF. Under no circumstances may it reach the student's laptop through the USB port. Supply is USB at 500 mA or a barrel jack at 7 to 24 V, both possibly connected at once. Shields may draw 250 mA in total from 5V and 3V3; a short on either should end in a clean recovery.

**The lights.** One red LED per signal pin, readable with a shield fitted, driven by hardware so that a crashed sketch cannot hide a fault. It should show overvoltage, negative voltage and an overloaded output. Normal use at 15 mA must not trip it.

The protection method, whether it limits, disconnects or both, and how it recovers are yours. We would build sixty, so avoid exotic protection chips costing more than the rest of the board, and nothing that needs trimming.
