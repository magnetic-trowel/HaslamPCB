# Six-way flashbulb firing box

Old flashbulbs are one-shot and dear, so on location I need a box that checks them without setting them off, then fires every one. They measure about 2 ohms.

- Six bulbs, each on up to 5 m of twin flex. Screw terminals for these and both camera leads.
- Runs off one 9 V block battery, even tired at 6.5 V.
- At least 1 A through every bulb for 3 ms, all together. A bulb or lead that shorts mustn't rob the others.
- One lamp per bulb: lit means an unbroken circuit out and back. Firing claims run from 50 to 220 mA, so never more than 1 mA through a bulb on check, even with any one part failed.
- Key switch to arm. Disarmed, the firing charge is gone within 2 seconds: bulbs burn hands.

Two ways to fire. Old cameras: their sync contact fires the bulbs within 1 ms. Contacts are worn and bouncy: 5 mA at most, one closure, one shot. If the contact is already shut when I arm, nothing happens.

Modern cameras: I press a button, the box closes the camera's remote release (isolated contact), then fires the bulbs after a knob-set 10 to 200 ms, repeatable to 1 ms. Slow bulbs take 20 ms to peak, so they must be lit before the shutter opens.

No microcontroller. Through-hole, so I can mend it.
