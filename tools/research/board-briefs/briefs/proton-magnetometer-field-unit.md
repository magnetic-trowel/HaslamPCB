# Proton magnetometer for walking a field with

I've wound a coil around a plastic bottle of kerosene and I'd like your help with the electronics, because my breadboard version mostly listens to itself.

You'll know the principle: push current through the coil for two or three seconds to line up the protons, cut it, then listen as they precess in the Earth's field. The tone is 0.0426 Hz per nanotesla, so about 2.1 kHz here. Our archaeology group wants to map buried ditches and hearths, which means readings that repeat to 0.1 nT. That is 2 parts per million of the tone, so the timebase counts as much as the amplifier. It should tune anywhere from 1 to 3 kHz so friends abroad can build one.

The coil is about 20 mH and 8 ohms, on 3 m of screened cable to keep the box's own iron and currents away from it. The same two wires carry up to 1.5 A one moment and a microvolt or two the next, and the signal is gone within a second or so. I want to be listening within 30 ms of switch-off, but the coil stores over 20 mJ and, once tuned, left alone it rings for about three times as long as that. The current also has to collapse in well under half a millisecond, or the protons just follow the field round and there's no tone.

Power is a 3S lithium-ion pack, 9 to 12.6 V, about 3 Ah, with its own protection; I charge it separately. I'd like a thousand readings over a six-hour day.

Each reading goes to a microSD card with time, GNSS position (a few metres is close enough, we walk taped lines) and some measure of signal strength, so I can throw out bad ones. A small display and one weatherproof push button on a lead will do. Any processor suits me.

What beats me is keeping the converters, GNSS receiver, card and processor out of the amplifier while it listens. They all share one box on my belt.
