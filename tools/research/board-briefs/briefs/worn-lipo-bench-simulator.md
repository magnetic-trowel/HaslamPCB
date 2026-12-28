# Fake LiPo with an ageing knob

Our battery gadgets draw complaints once the cell is two years old. I want to find those faults at my desk.

It plugs in where the single LiPo cell would go. One knob sets the cell voltage, 2.8 to 4.2 V. A second adds 0 to 500 milliohms of internal resistance. At the far end, a 2 A radio burst should knock a full volt off the output.

It must also take current. When I plug in the gadget's charger, up to 1 A comes back the other way, and the voltage should rise through that same resistance. A bench supply can't do this. No glitches as the current passes zero.

With the second knob at zero I'd like under 50 milliohms at the end of a 15 cm lead, like a fresh cell. The gadget may have almost no input capacitance or 470 µF of ceramic, and it must be steady with both. It must never drive the gadget above 4.4 V, even for a moment at switch-on or when a load lets go, because that kills prototypes. It should limit at about 2.5 A and survive a short.

Power is a 12 V, 2 A wall adapter. Dropping all of that linearly would make 18 W of heat. A heatsink is fine, a fan isn't, and nothing I can touch should pass 60 °C.

Add an output switch and a charge/discharge light.
