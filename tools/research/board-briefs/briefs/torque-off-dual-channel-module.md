# Two-channel torque-off module for low-cost servo drives

Our machines use cheap brushless servo drives whose only stop is a software enable. This module sits between the emergency-stop relay and one drive and removes torque by cutting two of the drive's internal supplies. Losing either one turns off all six gates. It is not a certified safety device, but an assessor will read the schematic.

**Inputs**
- Two separate 24 V channels from the relay, each with its own return, up to 20 m of wire
- Survive ±60 V
- Ignore test pulses: low for up to 1 ms, at least 10 ms apart

**Switched supplies**
- Channel A: 12 V gate supply, 0.5 A
- Channel B: 5 V gate-driver logic supply, 0.3 A
- Up to 220 µF inside the drive on each
- Each below 1 V within 20 ms of input loss
- Drive ground is the noisy negative of a 75 V bus, isolated from the 24 V side

**Feedback**
- Volt-free contact, 24 V 100 mA, closed only when both supplies are off, for the relay's reset loop
- A status light per channel

**What matters most**
- No single failed part, solder bridge, broken wire or lost supply may leave both channels on
- Circuits that check a channel must be unable to hold it on
- No firmware in either shut-off path

Pluggable screw terminals, 0 to 55 °C. Brakes and bus discharge are separate.
