# A warning lamp that lives off the 60 to 600 V it warns about

The battery container of our student team's race car can be lifted out and set on a bench. On its side is a red lamp labelled "Voltage Indicator". If the output side of the main contactors carries a dangerous voltage, that lamp must be lit, whether or not anything else in the car is alive. The competition rules therefore insist that it is powered directly and only from the high voltage it is watching, using hard-wired electronics with no software. No battery, no 12 V feed.

The board will also be the worked example in my second-year electronics class. It is meant to look simple. I would like the students to discover why it isn't.

What it should do:

- Be fully lit at 60 V and at every voltage up to 600 V, with brightness changing by no more than a factor of two over that range.
- Be dark below 40 V. Between 40 and 60 V I don't mind.
- Be obvious in direct sunlight to someone unbolting the container an arm's length or two away. I would aim for about 3 candela straight on and a usable view 30° to either side.
- Stay lit if any one LED fails open.

The difficulty is heat. A constant 5 mA is a comfortable LED current at 60 V, but at 600 V the same 5 mA is 3 W, nearly all of it in whatever part drops the voltage. The board goes in a sealed clear polycarbonate housing, 100 x 60 x 35 mm inside, on the outside of a steel container, in air that can reach 60 °C. The lamp may stay on for ten hours while the battery charges. I would like the whole thing under 2 W at 600 V, with no part running close to its limit. Whether you waste the excess voltage gracefully, make the LEDs use more of it, or convert it is for you to decide, but tell me why, because the class will ask.

The supply is not gentle either. Normally the bus climbs over a couple of seconds, but a contactor can also close straight onto 600 V, and switching spikes reach 750 V. Sooner or later a student will connect it backwards; it need not light then, but it must survive. In class we run it from a bench supply limited to 10 mA and turned up slowly by hand, and it must come on cleanly there too, without hiccuping or getting stuck.

Two wires, 300 mm long, bring the voltage from the contactor terminals. Those terminals can deliver thousands of amps, so a failed component on this board must end as a dead lamp and not a fire. The steel container is connected to the car's grounded low-voltage system and has to stay isolated from everything on the board, including the mounting screws. Dust and condensation get into every housing we have built, so please treat the spacing between points at very different voltages as a real design matter.

Students will solder repairs, so avoid parts that need a hot-air station if you can. A test point pair for measuring the LED current safely, with the board at low voltage, would help the lesson. Two layers should be plenty.
