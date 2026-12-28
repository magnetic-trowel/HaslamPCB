# Separate heat cut-out for 3D printers left running overnight

One of our workshop printers cooked itself last winter. The heater transistor on its mainboard failed short, the firmware saw the temperature climbing, and it could do nothing about it. I want a small board that watches the heat on its own and cuts the heater supply, whatever the printer thinks is happening.

It goes in the 24 V feed between the power supply and the mainboard's heater input. That feed carries up to 15 A for as long as a print lasts, sometimes 30 hours, and supplies both the bed and the hot end. The printer's logic and fans have their own feed and stay on. The mainboard has about 1,000 µF across the heater input, so there is a slap of current when the contacts close. I want a relay, since a real gap is what I trust, and it has to be happy breaking 15 A of DC, not just AC.

I'll fit two extra sensors, both the usual 100 k glass-bead thermistors, on leads up to 1.5 m:

- **Hot end:** normally up to 260 °C. Cut at 290 °C, give or take 10. The bead itself is only good to 300 °C, and by then it is down to roughly 80 ohms.
- **Bed:** normally up to 110 °C. Cut at 130 °C, give or take 5.

Cut within two seconds of crossing the line. A broken lead or a shorted one must cut as well. The awkward part is that a broken lead looks like a very cold sensor, and our unheated room gets down to 5 °C, where a good one already reads a few hundred kilohms. The leads run in the same loom as the switched heater wires, and a false trip at hour 28 will get this thing unplugged and binned.

After a trip it stays off until somebody walks over and presses the button, even if everything has cooled. It also starts off after every power-up. Holding or jamming the button in must not keep the heat on.

What I care about most is that any single failure ends with the heaters off. That includes this board's own supply, a dead chip, a cracked joint or a fallen-off sensor plug. A relay contact that has welded shut counts too: either something else still breaks the feed, or the board notices at the next start, shows it plainly and won't pretend all is well. Tell me which you chose and what is left uncovered. A bead falling out of its block is my problem.

I need to see from across the room which it was: hot end, bed, sensor fault or stuck contact. Running normally is one green light. The box is shut in use, so the lights and button have to reach its wall, on the board edge or on a short lead.

No microcontroller, please. I want to be able to follow it with a meter. The board sits in the electronics box at up to 50 °C, so watch the warmth from 15 A through contacts, terminals and copper together with the relay coil being on all day. Terminals and copper should stay within 30 °C of the box, and the relay inside its own ratings. Terminals should take 2.5 mm² wire, and the sensors should plug in. Fusing is up to you, but a supply this size may fold back before it blows one.
