# Eight steady 20-bit voltages on one rack card

Each device in our low-temperature transport experiment has up to eight gate electrodes, and each gate wants a DC voltage that can be set very finely and then doesn't move for a whole night. I'd like one card that does all eight. A student team is building the control electronics, and the cooldown is in ten weeks.

**What it must do**

Eight outputs, each −10 V to +10 V with true 20-bit monotonic setting, so one step is about 19 µV. All eight share one voltage reference on the card. They're slow: we ramp at perhaps 100 updates a second and then sit still for hours. Settling to within a step in 50 ms is plenty, so filter as much as you like within that.

What matters once they're sitting still:

- Noise from 0.1 to 10 Hz below 10 µV peak to peak on any output.
- Over an eight-hour run, with the rack air wandering by 2 °C, the shared reference may drift by up to 5 ppm, which moves each output in proportion to its setting (50 µV at 10 V). On top of that, no channel may wander more than 10 µV.
- Any one channel stepping from end to end must shift every other output by less than 10 µV once settled. If all seven others move together, I'd still like to stay under one step.

That last pair is why I'm writing. The converters we've looked at present a reference input of around 5 to 7 kilohms that changes with the code. That's up to a couple of milliamps flowing out of the shared reference and back through ground, different for every setting. Fifty milliohms in a shared path makes that 100 µV, which is five steps of crosstalk that no amount of firmware will remove.

**What connects to it**

The outputs leave on eight SMA jacks along the front edge, through up to 3 m of coax each, into filters and instruments with inputs above 1 megohm. Assume 300 pF per cable, and be ready for someone to short one or plug it into a charged cable. Each should be able to deliver 5 mA and survive a short indefinitely.

Those instruments are plugged into different outlets and have their shields earthed, so mains current, perhaps 100 mA of it, will flow along the coax shields from one instrument to another by way of our card. It must not pass through anything that sets a voltage. The team has spent a week arguing about whether to split the ground plane. I don't mind which side wins, but I want the decision made from estimated currents and copper resistances, written down, not from habit.

At the rear, a 3.3 V SPI link from our existing controller comes in on a short ribbon, up to 30 cm, with its own 5 V at 100 mA. It has to be galvanically isolated from the analogue side. We can supply up to eight select lines, and we write the software, so chaining or decoding is your choice. We'd like to read settings back. Between updates the link is silent, and nothing else on the card should be clocking either.

**Power**

A linear rack supply gives us floating ±18 V, good for 300 mA on each rail, through a pluggable terminal at the rear. It has about 10 mV of 100 Hz ripple. I estimate 150 to 250 mA per rail with everything loaded, so 5 to 9 W ends up as heat on a card full of parts that react to temperature. Even two solder joints of different metals a degree apart give a few microvolts. The rack has a slow fan.

**Switching on**

The devices die from a spike of a few hundred millivolts. At power-up, power-down, loss of one rail or loss of the digital side, every output should stay within 100 mV of zero or hold its last value. The supplies can arrive in any order.

**Size and money**

It's a 3U Eurocard, 100 × 160 mm, with SMA jacks on one short edge and power and SPI on the other. Four layers, please; tell me if you truly need six.

The AD5791 is the converter we've settled on, because it meets the linearity figure and is in stock. At a bit over 100 dollars each in small numbers, eight of them are most of the budget, so everything else should be sensible: an off-the-shelf precision reference is preferred over an exotic oven-stabilised one if the drift numbers above can be met without it. We'll build one card first with two channels populated, check crosstalk, then fill the rest, so each channel should work with its neighbours left empty. Please give us places to clip a 7½-digit meter onto the reference and each output without disturbing either.

You choose the reference, buffers, output amplifiers, isolators and regulators. Absolute accuracy isn't important; we calibrate at the start of each run. A display, local controls and fast waveforms are all out of scope.
