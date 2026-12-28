# Inline electronic breaker for the battery and motor-drive benches

Eleven battery-pack and motor-drive prototypes died on our six test benches last year, all from the same event: something shorts, the supply's output capacitors or the battery dump into it, and the bench supply's current limit reacts long after the transistors have gone. Fuses take milliseconds at best. I want a box that goes in the positive lead between source and prototype and opens in about two microseconds.

Voltage is 0 to 60 V DC, either side can be the source, and current flows either way, because the drives regenerate and the packs get charged as well as discharged. Continuous current is 30 A in both directions. The operator sets the trip level on a knob from 0.5 to 30 A, and the same level applies to both directions. I need the trip point within 3 % plus 100 mA of the setting. Drop across the whole box at 30 A should stay below 120 mV, so it doesn't upset the measurements and can sit in a small closed case without a fan at 35 °C.

Two microseconds means from the current crossing the setting to the current being on its way down. The current does not wait: with 60 V behind 5 µH, our longest leads, it rises 12 A every microsecond, and with the shortest, about 1 µH, 60 A. A 30 A trip can therefore reach 150 A, and one from the 80 A ceiling described below 200 A. It has to survive either, many times a day. When it does open, the energy in the leads must go somewhere other than the transistors, on whichever side of the box the inductance happens to be, while the source is still pushing. Someone will also press "on" into a prototype that is already shorted, and that has to end in a normal trip.

The opposite failure annoys people just as much. A drive with 1000 µF behind its inrush limiter pulls about 60 A for a millisecond at switch-on, and a breaker that opens every time gets bypassed with a bit of wire. So I'd like a second control that lets an overcurrent persist for a chosen time before tripping, from none up to about 5 ms, with a fixed ceiling near 80 A that ignores the delay. Our motor drives switch at 20 to 100 kHz with fast edges on the same leads, and those edges must not trip it either.

The trip path has to be plain hardware. I have had "smart" protection hang on me, so with the processor halted, missing or in the middle of an update, the knobs, the trip and the latch must still work. After a trip it stays open until a person presses reset. If the box loses its own power, it opens.

It is powered from USB-C, 5 V, up to 1 A, from the bench PC or a plug-in charger, so it works even when the protected circuit is at zero volts. The protected circuit must be isolated from USB. The working voltage across that barrier is low, but the output swings tens of volts in well under a microsecond when it trips, and that must not crash the USB link or corrupt the recording.

The recording is what turns a breaker into something the engineers will want. For each trip I want current and the voltage on both sides, sampled at 2 MS/s or better at 12 bits, from about 200 µs before to 800 µs after, readable over USB as a plain serial device. The current channel must not clip below 200 A in either direction. Any microcontroller will do if we can update it over USB.

On the box:

- heavy screw terminals or studs for source, load and the common negative, good for 30 A continuous and 10 mm² cable
- the two knobs, an on/reset button and an off button
- lamps for on, tripped, and which direction it tripped
- a two-pin loop for the bench emergency stop, a dry contact on up to 10 m of cable: loop broken means open, in hardware
- a trip output on BNC, 5 V logic, isolated from the power path, to trigger a scope within a microsecond of the trip

When open, leakage through the box should stay under 1 mA at 60 V in either direction. The negative passes straight through.

What usually goes wrong with equipment like this is not the headline short. It is the sense signal: at the lowest settings you are deciding on a fraction of a millivolt, on a board that a moment later carries 200 A. If the copper carrying that current adds its own error to the reading, the knob means nothing at one end of its range.

Type and number of transistors, how current is sensed, how the energy is absorbed, and how the knob's range is covered are up to you. It protects equipment and won't be used as a personnel safety device.
