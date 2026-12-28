# Battery preamp for looking at 0.1-10 Hz voltage reference noise

Hi,

Voltage references of one type vary in low-frequency noise, and I'd like to pick the quiet ones for my meters with the oscilloscope I already have. I need a small box that blocks the DC, amplifies what is left by 10,000 in the 0.1 to 10 Hz band, and hands it to the scope.

## What goes in and out

The input is a DC reference between 2.5 and 10 V with up to 100 ohm source impedance: bandgaps, buried zeners, and sometimes the bare output of an oven-heated zener. A BNC is fine for it. The output is another BNC into a 1 Mohm scope or a logger, and it should swing at least ±4 V.

My scope shows about 0.8 mV p-p with nothing connected, which is close to what this amplifier's own noise will look like at a gain of 10,000. So please add a second range of 100,000 for checking the floor with the input shorted.

## Numbers I care about

- Own noise with the input shorted: 100 nV p-p or less over a 10 second window, 0.1-10 Hz
- Gain within 2 % mid-band, with corners close enough that readings compare with datasheet figures
- Enough roll-off above 10 Hz that leftover 50 Hz doesn't bury the trace
- A readable trace about two minutes after connecting a 10 V reference

## Power

Two ordinary 9 V batteries as a split supply, and nothing else, because a mains supply would defeat the purpose. I'd like 40 hours or more from a pair, working down to about 6.5 V per battery, with some warning before they are too flat to trust. A power switch, please; I will forget.

## The awkward parts

**The input capacitor.** It carries the full reference voltage, so any leakage goes straight into 80 dB of gain, and its slow recovery after a step looks like drift. A large capacitor with a low resistance and a smaller film one with a very high resistance both have their fans, and they suit different first stages. That choice is yours.

**Connecting it.** The box sees a 10 V step every time I clip on, and the next reference may be 2.5 V while the capacitor is still charged to 10. The zeners don't like being pushed, so no more than 2 mA should flow into or out of the reference at any moment, including with the power off. A plain series resistor big enough to do that would by itself make more noise than I'm allowing. Reversed clips shouldn't kill anything either. I'm happy to press a "settle" button.

**False readings.** If any stage is sitting against a rail, the output looks beautifully quiet. I'd like an LED that says "don't believe this" when that happens. Air moving over the input joints also makes microvolts that look just like reference noise, so please think about which parts and joints matter there, and what on the board warms up near them.

## Box

It goes in a die-cast aluminium box with both batteries beside the board, which leaves about 105 x 55 mm, and 25 mm of height for the tallest part. BNCs at opposite short ends; switches and LEDs through the lid or the output end.

I don't need digitising, a display or USB. Two layers if that's enough. A few hand-soldered through-hole parts are no problem.
