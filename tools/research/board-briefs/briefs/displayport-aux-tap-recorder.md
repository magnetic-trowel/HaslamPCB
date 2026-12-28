# DisplayPort in-line tap that logs the AUX channel

Some mornings one of the nine monitors on our student driving simulator stays black, and all we can do is swap cables between it and its PC until it wakes up. We suspect the AUX conversation while the link trains, but we can't see it. The commercial analysers cost more than the whole rig. We need three working taps in five weeks, for roughly 60 euros each assembled.

The tap goes between PC and monitor with two ordinary cables, so it needs a full-size DisplayPort receptacle at each end. Four lanes at up to 8.1 Gbit/s go straight through. A link that works through two short cables and a plain coupler must work through the tap, so there is no budget for sloppiness: about 1 dB of added board loss at 4 GHz is what we'd tolerate, and no active parts in the lanes.

It listens to two things: the AUX pair, 1 Mbit/s Manchester, half duplex, and hot-plug detect. Every AUX transaction and every hot-plug change, including the short 0.5 to 1 ms pulses, goes over USB-C to a laptop with a timestamp good to 1 µs. It must catch the first exchange after a monitor is switched on and run for days without losing any. Decoding happens on the laptop, so send raw bytes and flag damaged ones.

The hard bit is staying invisible. Each end detects the other through weak resistors, 100 kΩ on one side and 1 MΩ on the other, which leave the two AUX wires sitting nearly 3 V apart when idle. The data on top is only a few hundred millivolts and comes from either direction. If the tap leaks or loads that pair, we've built a new fault. That also applies with our USB cable unplugged, or with PC or monitor off.

People will plug this in live all day, so expect static at both DisplayPort ends.

It takes its power from the laptop's USB only, under 200 mA. Two LEDs, for AUX traffic and hot-plug state, would help under a desk. We can write firmware for RP2040 or STM32, but any microcontroller we can buy is fine. Recording video, DisplayPort 2.x rates and powering dongles from the tap are not needed.
