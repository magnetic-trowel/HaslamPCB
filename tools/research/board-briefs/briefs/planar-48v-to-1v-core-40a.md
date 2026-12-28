# 48 V straight to 1 V at 40 A, no 12 V in the middle

My home-built AI rack drops 48 V to 12 V in a brick, then 12 V to core voltage beside each processor. I've replaced enough browned 12 V plugs. I want one board beside each processor that goes from the 48 V busbar to the core.

The busbar sits anywhere from 36 to 60 V and boards get plugged in live. Out comes 1.0 V at up to 40 A, all day, through two short bolted copper bars, regulated at the processor. When the load jumps by 10 A in a few microseconds, the core has to stay within 3 %.

The space is 60 x 35 mm and 12 mm tall overall, in about 1 m/s of 40 °C air. I can get rid of about 6 W there at full load, control and gate drive included. Every 0.1 milliohm on the 1 V side burns 160 mW of it.

I've seen this done with a transformer wound in the board's own copper, which I like, but the circuit is yours. I don't need isolation. If there are cores to buy, tell me exactly which. Six layers of 2 oz copper are fine, eight if you must.

The processor costs far more than this board. No single failed part may put more than 1.3 V on it. I also need an enable input and a power-good output, both 3.3 V, referred to processor ground.
