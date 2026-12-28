# Brake and power cutout for our electric race car (no code allowed)

The Formula Student rules demand a small standalone board on our electric car, the brake system plausibility device, that kills the car if the driver is braking hard while the motors are still being fed. No microcontroller, no FPGA, no configurable logic. Ours failed inspection last season, so I'd rather explain the problem properly than send you our old schematic.

## What it does

The car has a shutdown loop: a 24 V current path through a chain of switches that holds the main battery contactors closed. Your board is one normally open relay contact in that chain. It opens the loop when both of these are true for long enough:

- brake pressure is above a threshold we set on the bench, somewhere from 15 to 30 bar
- 5 kW or more is flowing from the battery to the motors

The rule says it must open if this lasts more than 500 ms. I'd like it to open between 300 and 450 ms, relay included, over temperature. Shorter overlaps are normal driving and must not trip it. A flicker of a few milliseconds in either signal shouldn't restart the clock, or a trembling foot could hold it off forever.

After a trip the loop stays open until the condition has been gone for more than 10 s without interruption (10.5 to 15 s is fine), then closes by itself. If the condition comes back at 9 s, the wait starts again. At power-up the contact stays open until the board knows its sensors are healthy.

## The sensors

Brake pressure is an ordinary 5 V ratiometric type, 0.5 to 4.5 V for 0 to 100 bar, on 2 m of cable.

Battery current is a LEM DHAB S/124, already on the car. It is a two-range Hall sensor, also 5 V ratiometric, centred on 2.5 V, with 26.7 mV/A on the ±75 A range and 4 mV/A on the ±500 A range. You can use either output or both. The board supplies both sensors with 5 V; allow 20 mA each.

## Why it's harder than it looks

Our pack reaches 588 V, so 5 kW is only 8.5 A, on a cable that carries nearly 200 A at full power. The rules fix the threshold at the maximum voltage. I want it to trip somewhere between 6.5 and 8.5 A from 0 to 60 °C, sensor error included. The sensor alone uses up to about half an amp of that. Regenerative braking sends the current the other way at the same time as hard braking. That is healthy and must never trip.

Then the wiring faults. For every sensor wire, including the 5 V and ground wires, each of these has to open the loop within half a second, braking or not: cut, shorted to ground, shorted to the 5 V supply (shorting a wire to itself doesn't count). Here is what caught us. The current sensor's fine range runs out at 75 A and its output then sits at 4.7 to 4.8 V, or 0.2 to 0.3 V in strong regen. Those are normal every lap, and they're very close to what a shorted wire looks like. We treated them as the same thing and the car died on the first straight.

A chafed wire can also touch the 24 V battery. The board needn't work then, but the loop must open and nothing should burn.

## Power and surroundings

Supply comes straight from the low-voltage master switch through a fuse: 21 to 29.4 V, shared with pumps and fans, so expect spikes and short dips when they switch. The loop carries up to 1.5 A into contactor coils, with roughly 4 A for the first 50 ms, and your contact makes and breaks it. If the board loses power or a connector falls off, the contact must open.

The box sits near the inverters. They switch at 16 kHz, and the sensor cables run past the motor phases for half a metre.

## Inspection day

The inspector unplugs one sensor wire at a time, so each needs its own way to be disconnected without tools that could slip. He then feeds in a pretend current signal while somebody stands on the pedal. Please add LEDs for supply, brake over threshold, current over threshold, sensor fault and loop closed, plus test points that a multimeter probe reaches easily.

## Limits

The rules forbid anything else on the board: no data output, no logging. The only connections are supply, sensors and shutdown loop. Use locking, vibration-proof connectors, keyed so that the wrong one can't be plugged in. It must fit in 90 x 70 mm, and hand-repairable parts would help us at the track. Two layers if you can.

The timers, comparators, fault detection and relay choice are yours. A page explaining each threshold and its worst case would get us through the paperwork.
