# Motor board and charging dock for a supercapacitor plane

Small tissue-covered planes normally fly on a twisted rubber band. For a university project I'm swapping the rubber for a 10 F, 2.7 V supercapacitor and a tiny 6 mm coreless motor. I need the electronics, as one board that snaps into two.

**The flying half** carries the capacitor's connections and the motor drive. It may weigh 1 g at most with parts fitted (capacitor and motor not included), because the whole plane is under 20 g. The motor with my propeller wants a steady 3.0 V at about 170 mA. Wired straight to the capacitor it climbs for a few seconds and then sags, so I'd like the thrust to stay level until the capacitor is down to 1 V, for at least 35 seconds. After that it should stop cleanly and not twitch. The capacitor holds 36 J when full, about 31 J of that above 1 V, and real ones can be 20 % low, so there isn't much to waste.

**The ground half** has two AA cells and an LED that says "full". The plane sits on it, charges from flat in under a minute, and the motor starts about two seconds after I lift it off, gently, so the prop doesn't kick out of my fingers.

What I've worked out so far:

- Fresh AAs together give up to 3.2 V, and the capacitor must never see more than 2.7 V. Half-used ones give about 2.4 V under load, and those should still fill it completely.
- An empty capacitor looks like a short circuit.
- Planes crash. With the prop jammed the motor could pull over 1 A, and the board has to survive that until the capacitor is empty.
- If someone puts the plane on the dock backwards, nothing should die.

How the two halves touch is up to you, but whatever stays on the plane counts towards the gram. The flying half goes in a slot in a fuselage about 15 mm wide. I can solder 0603 parts and use a hot plate. Board thickness is your choice.
