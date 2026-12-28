# 64-point scan card for burn-in racks

Our twelve burn-in racks each cook 64 signal-converter modules, and a few fail every month. I want one scan card per rack, swappable in ten minutes.

Inputs are 64 differential pairs, ±10 V, either leg within ±12 V of the card's analog common. Sources are 100 ohms or less on 3 m of shielded cable, arriving on two 68-way half-pitch D connectors, 32 pairs each. Total rate is 500,000 readings a second, in any order our FPGA asks for.

Neighbouring points can sit at opposite ends of the range. After a full 20 V jump, the very next reading must be within 200 µV of its settled value, with noise under 100 µV rms. Our last card passed single-channel tests, then smeared each hot channel into the next one.

A failed unit can put ±30 V on a pair for days, sometimes with the card off. The card must survive, and the other 63 readings must stay good. It should also measure its own zero and a known reference during every sweep, so I hear about drift first.

Requests and readings share 1 m of LVDS cable to the FPGA, each reading tagged with its channel. Power is the rack's 24 V, 20 to 28 V, shared with fans and heaters. Isolate the inputs from rack power and FPGA.

Inputs on one short edge, everything else opposite. Fan-cooled, up to 50 °C.
