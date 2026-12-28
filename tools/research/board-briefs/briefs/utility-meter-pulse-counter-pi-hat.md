# Pulse counter for four house meters, on a Raspberry Pi

For my dissertation I'm logging water, gas, heat and electricity in a shared house for a year. A Raspberry Pi 4 in the meter cupboard does the logging. It also reboots, gets updated, and is sometimes unplugged by a housemate who wants the socket. Every time that happens I lose pulses, and afterwards my totals no longer agree with the dials.

I'd like a board on top of the Pi that does the counting itself and carries on without it. The Pi asks for the four running totals over I2C whenever it is awake. Totals should only ever go up; I don't want a "read and clear" that loses pulses if the Pi dies halfway through.

**The meters**

- Water and gas: dry reed contacts. They bounce, and if the flow stops with the magnet in the wrong place the contact stays closed for hours or days.
- Heat and electricity: open-collector optocoupler outputs, so polarity matters. The electricity meter is the fastest, with pulses and gaps as short as 30 ms.

Each has its own two-wire cable, up to 10 m long, running past mains wiring, into screw or push-in terminals. The gas meter's contact comes through the supplier's own isolator, so all I see is a floating contact. A small light per channel would help me when wiring up, but only while the Pi is powered.

**Living without the Pi**

A replaceable coin cell should keep it counting for a full year with the Pi unplugged. The usual 220 mAh cell spread over a year is 25 µA, and I'd like to use under 15 µA in all to leave some margin. That has to hold with all four contacts closed. A 100 kΩ pull-up on one closed contact would take 30 µA by itself, so the obvious circuit is already out.

With the Pi powered, the coin cell should supply nothing, and I should be able to change it then without losing the totals. If both sources vanish, I accept missing pulses but not a corrupted or zeroed total.

**The changeover**

This is where my breadboard version failed. No pulse may be lost or counted twice as the Pi's supply comes and goes, including when it sags slowly or flickers. My other mistake was the I2C bus: the Pi has its own pull-ups to 3.3 V, and my counter tried to feed the dead Pi through them and flattened the cell in days. The Pi 4 can also sit halted with 5 V present and 3.3 V gone, so please don't treat those two rails as one.

**Fitting it**

I'd like it to follow the HAT+ rules, including the ID EEPROM, with room for a cooler underneath. The coin cell must come out without unstacking anything. Which microcontroller or counter you use is up to you, but I need to be able to reprogram it, and two layers would suit my budget. Please include the current budget with the design, so I can check it with a meter.
