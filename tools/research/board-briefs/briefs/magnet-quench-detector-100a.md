# Quench detector for an old 100 A superconducting magnet

At 100 A and about 10 H, the 1980s solenoid in our university low-temperature lab holds 50 kJ. If a piece of the winding goes normal, all of that ends up in the helium: roughly 19 litres boiled off, some 14 cubic metres of gas, and a week lost. The original quench detector died last winter. I'd like a board to replace it, in a 1U box, 250 mm deep, in the magnet rack.

## What it watches

Five voltage taps come out of the cryostat: top of the positive current lead, positive end of the coil, coil centre, negative end of the coil, top of the negative lead. They are hair-thin wires, 50 to 200 ohms each and not equal, joined to about 5 m of cable to the rack. From them I need three kinds of trip:

1. **Coil halves against each other.** When I ramp, the whole coil shows an honest inductive voltage, up to 2 V at my fastest 0.2 A/s. The two halves should cancel but differ by about 6 %, which leaves 60 mV of nonsense, so there has to be a balance adjustment that gets the leftover under 10 mV. Trip level adjustable from 50 to 300 mV; I expect to run at 100 mV, which is 1 milliohm and 10 W at full current.
2. **Whole coil.** More than about 5 V trips regardless, in case both halves go together and hide from the first test.
3. **Each current lead.** Mine drop about 60 mV at 100 A when the helium gas is cooling them properly. Trip adjustable from 80 to 300 mV.

Both signs count: I run the magnet in either polarity.

## What it does

A trip opens two separate volt-free contacts. One is the interlock loop of the magnet supply, 24 V at 50 mA. The other holds in the coil of the dump contactor, 24 V DC at 0.5 A, which when released throws the magnet across a 3 ohm resistor. That coil has its own supply, and the contactor drops out in about 25 ms with nothing across the coil. Everything is energise-to-run, so a dead supply, a pulled connector or a blown fuse must dump the magnet. The trip latches until someone presses reset, and a front-panel LED says which test fired first.

A broken sense wire must trip too, within half a second. On the old unit an open tap just read zero. Whatever you use to check the wires has to work through their unequal resistance without shifting a 100 mV threshold.

No single failed part should leave both contacts closed during a quench.

## Timing

This magnet has flux jumps: harmless spikes of a few hundred millivolts, gone within 2 or 3 ms, mostly at low field. A real quench keeps growing. So the voltage must stay over the limit for a set time before it counts, adjustable from 5 to 50 ms. After that I want the contacts open within another 10 ms. Filtering eats the same time, so please add up the whole delay, contactor release included, and tell me the total.

## The nasty part

The moment the dump contactor opens, 100 A into 3 ohms puts 300 V across the coil, and either end can be the one that jumps relative to ground. So the inputs that must judge tens of millivolts have to take 500 V between any two taps, and 1 kV from any tap to the chassis, for the several seconds the current takes to decay, and be accurate again afterwards without repair. The magnet floats, and this board must not ground it. A fault on the board must not let magnet energy burn out a tap wire inside the cryostat either; I can't replace those.

Isolated supplies for the inputs will push their own switching noise into wires leading to the magnet and to a very quiet experiment; keep that small. Total error at the millivolt thresholds, noise and drift included, should be under 5 mV from 15 to 35 °C.

## Power, logging, box

Rack 24 V DC, 0.5 A available. The rack supply dips for about 20 ms when a pump starts, and that alone must not dump the magnet.

The trip decision must be hardware only. I would like a small microcontroller beside it that records the coil and lead voltages at 1 kS/s, keeps two seconds around a trip, and hands them to a PC over USB. With it crashed or missing, protection works exactly the same, and the PC's ground must stay off the magnet side.

Tap connector and the two contact outputs at the back; reset, LEDs, USB and the adjustments at the front. Parts under 30 mm tall. I'd also like a test button or input that fakes an imbalance and proves the whole chain down to the contacts.

How you isolate, compare, vote and set thresholds is yours. The dump resistor, contactor and magnet supply exist. No persistent switch; the supply stays connected.
