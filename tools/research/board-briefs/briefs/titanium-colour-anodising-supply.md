# Bench supply for colouring titanium, 0 to 120 V

The colour of anodised titanium comes from the oxide thickness, set by the highest voltage the piece has seen: bronze at the low end, a good green near 100 V. For years I have coloured my rings and knife scales with chained nine-volt batteries. I can't repeat a colour that way, and I can't do fades.

I'd like a proper supply that I can set from 0 to 120 V in half-volt steps, with a current limit up to 1.5 A and 150 W at most. It should also run ramps, from 0.1 to 10 V per second, so that a part drawn slowly out of the bath carries a smooth gradient.

The awkward part is the bath. When the piece first goes in it is nearly a short circuit. Within seconds the oxide grows and the current dies away to a few milliamps, so the supply slides from current limit to voltage limit on every part. Overshoot by even one volt and the colour has moved on for good. Whatever charge is stored at the output also matters: it goes through the ring at first touch, whatever the current limit says, and leaves a burn mark.

Input is a 24 V, 10 A desktop brick. The output must float, isolated from the brick, the case, the USB port and me, since I'm working with wet gloves over a tub of salty water. A foot switch on a 2 m lead enables it. Lifting my foot has to kill the output in hardware, even with the software hung, and bring it below 30 V within half a second. A lamp worked by the actual output voltage should stay lit until it is safe.

On the front I want a knob, a small display showing real volts and milliamps, and two shrouded 4 mm sockets. Volts should be right to 0.5 V; 5 mA is fine for current, which only tells me when a part has finished. USB-C is for loading ramp recipes and saving a log of each run.

The bench air is damp and carries a fine alkaline mist, so the box is sealed aluminium with no fan. Heat has to leave through its wall. Converter type and control method are open.
