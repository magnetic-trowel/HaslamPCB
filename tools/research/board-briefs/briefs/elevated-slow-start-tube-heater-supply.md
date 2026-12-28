# Slow-start 6.3 V heater supply that can sit at +40 V

Every small tube preamp and headphone amp I build ends up with the same ugly corner: a power resistor or a hot regulator turning 12 V into 6.3 V for the heaters. I'd like one little board that does it properly and moves from project to project.

In: a 12 V, 2 A desktop brick, 11.4 to 12.6 V, through a barrel jack. The same brick may also feed the rest of the amp, so its negative is already audio ground.

Out: 6.3 V DC for anything from one 0.3 A tube to 2.5 A of them. It should stay between 6.0 and 6.6 V at the board's terminals, including when somebody pulls a tube from a hot set. Flat out that is about 16 W, so roughly 18 W from the brick, and I'd hope to lose no more than 2.5 W as heat. The case is closed and has no fan.

**Starting.** A cold heater is a small fraction of its hot resistance. Switched straight on, it would trip the brick. Bring the heaters up over something like five seconds with the current held to about 3 A. A shorted tube socket should be survivable for as long as it takes me to notice.

**The awkward bit.** In some amps a cathode sits far above ground, and the heater has to follow it or the insulation inside the tube suffers. So neither output wire may be tied to the brick's negative. I'll bring a reference voltage, anything from 0 to 60 V, from a divider in the amp that can be as high as 100 kilohms and can supply next to nothing. The heaters should ride on that. If I forget to connect it, the output must settle at ground and not drift, because a floating heater supply hums horribly.

The heater wiring runs right past grids handling millivolts. Whatever switches in here must not reach them, either as ripple between the two heater wires or as noise common to both. That second kind is what caught me out last time.

Screw terminals for the output and reference, four mounting holes, two layers, and parts I can still solder with hot air.
