# One-knob plus and minus supply for the school bench

My sixth-form group builds op-amp circuits, and most dead chips come from one supply rail being present without the other. I want a bench supply the pupils solder themselves, with a single knob that moves both rails together from ±1.5 V to ±15 V, at up to 0.5 A a side.

Three sockets come out: plus, common, minus. The two voltages should match within 100 mV anywhere on the knob, loaded or not, with ripple below about 5 mV RMS.

The part I care about most is overload. Each side limits at roughly 0.6 A. When either one limits, the other must come down with it, whichever side was shorted, and both must recover on their own when the short is removed. The same goes for switching on and off: no moment with one rail up alone, and no overshoot. A lamp for each side should show which one is in trouble.

**Input.** I have a stock of 40 VA mains transformers with an 18-0-18 V secondary, already fitted in closed boxes with a fuse and switch. Only the low-voltage side reaches your board. Our mains wanders by 10 % either way, and I still want a full ±15 V at the low end.

**Heat.** The worst case is the wrong way round from what pupils expect. At 1.5 V and half an amp, each side has well over 20 V across it and throws away 11 or 12 W. A dead short is worse, about 15 W on that side, and somebody will leave one on for a whole lesson. It has to survive that in a 30 °C room, with no metal that fingers can reach going above 60 °C. Large heatsinks are fine, and so is a cleverer way of making less heat, provided a sixteen-year-old can follow the circuit diagram. Please tell me what heatsink each side needs.

Through-hole parts only, on two layers with generous pads, all from ordinary distributors. No microcontroller and no switching regulator: I want them to see how it works with a meter and an oscilloscope. Board size, the knob's position and how the rails follow each other are up to you.
