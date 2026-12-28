# Current profiler that follows a radio from sleep to transmit

You've done far more analog than I have, so I need your help. I write firmware for small battery gadgets and I want to see one continuous trace of supply current: 200 nA asleep, a few milliamps while the CPU wakes up, 120 mA while the radio talks, then back down. My multimeter puts so much resistance in the lead that the radio browns out, and my scope with a sense resistor can't see sleep at all.

**The box I'm picturing**

It goes in the positive supply lead of the thing I'm testing. My bench supply or a battery feeds one side, 1.8 to 5 V, and the target hangs off the other. It has to be the positive lead: a debug probe is nearly always plugged into the target and into the same PC, so the grounds are already joined and anything in the ground lead gets bypassed. The current only needs measuring in one direction.

I'd like it to cover 50 nA to 1.5 A. Reading to 2 % above 10 µA, averaged over a millisecond, would delight me, and within 10 nA at the very bottom after a zeroing step with the target unplugged. Indoors, 15 to 35 °C.

The voltage it loses is the part I care about most. Never more than 50 mV in steady use, and that means at the full 1.5 A as well, so terminals, switches and copper all count.

**The bit I'm stuck on**

As far as I can work out I need several sense resistors and something that switches between them. When the radio wakes, current can go from 2 µA to 100 mA in about a microsecond, and the only thing holding up the target is its own capacitor. Take 4.7 µF as the worst case. Then I get roughly 20 mV of sag for every microsecond the box takes to notice and act. I'd like the total dip kept under 100 mV and over within 10 µs. Software can't be in that decision.

I tried this on perfboard and learned three things:

- The switches push charge into the trace when they change over. A hundred picocoulombs doesn't sound like much, but squeezed into one 2 µs sample it reads as 50 µA that never happened. A few bad samples at a changeover are fine if they are marked as such in the data. Invented charge that ends up in my totals is not.
- Everything attached to the target side leaks. The protection diode I chose used more than my sleeping gadget did, and it got worse when I breathed on the board.
- If the current sits near a changeover point, it chatters. Please don't let it.

I also hung a big capacitor on the output to cure the dip. It did, but then the sleep reading took ages to follow anything, so I don't think that's the way out.

**Data**

500,000 samples a second to the PC over USB-C, continuously, for hours, without gaps. Each sample needs its range and the state of four logic inputs alongside, so I can line up the trace with GPIO markers from my firmware. That comes to about 1.5 MB/s, more than full-speed USB can deliver, so I think it has to be high-speed. The bandwidth I'm after is 200 kHz from about 1 mA up. Lower down I accept slower, since the target's own capacitor blurs it anyway. Target voltage alongside, a few thousand times a second and good to 10 mV, would let me work out energy.

The four marker inputs swing at whatever the target runs from, so 1.8 to 5 V. They're driven by the very pins whose leakage I'm trying to measure, so they should take practically nothing.

**Power and accidents**

The box runs from the same USB port, 500 mA at most, and laptop ports can be anywhere from 4.4 to 5.25 V. Notice that the target's supply can be higher than that. And its switching noise sits next to signals of a few hundred microvolts.

I will short the output with a screwdriver, and my bench supply will happily push 3 A when I do. I will also connect the input backwards one day. Neither should kill it. If USB is pulled mid-test the target may lose power, as long as nothing is damaged.

**Practical things**

Screw or lever terminals for supply in and target out at one end, USB at the other, a small header for the markers, and a couple of lights for power and overload. Size isn't critical; the enclosure is a stock plastic box of about 100 x 70 mm outside, so a bit under that. The processor can be anything with free C tools. Four layers is fine.

How many ranges, what sits around them, which converter, or whether there's a smarter scheme than switched resistors: your call, I'd genuinely like to know what you'd do. I don't need it to supply the target itself, or to have a screen or battery.
