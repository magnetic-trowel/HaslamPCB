# Silent 24 V, 20 A supply stage for a dusty woodworking machine

The first thing to die in the small CNC routers and edge sanders I build is always the fan in the 24 V supply. Dust packs into it and the supply cooks. I want a stage with no fan or vents, living in a gasketed compartment and shedding its heat through one flat aluminium wall.

The machine already has a power-factor front end that makes a DC bus of 390 V nominal, up to 410 V, from 230 V mains. This board takes that bus and makes isolated 24 V.

What it has to deliver:

- 20 A all day, and 30 A for up to 3 seconds when a spindle and a bank of solenoids start together, at most once a minute.
- 24 V within 2 % at steady load, and within 5 % when the load jumps from 5 A to 30 A or back.
- Full regulation with the bus anywhere from 330 V up. Starting the big motor is what pulls our weak mains down, so the 330 V bus and the 30 A surge happen together.
- Below about 300 V it should stop cleanly and come back by itself when the bus does.

At 20 A and nominal bus I want at least 96 % efficiency. That still leaves 20 W going into the wall, which I hold to 60 °C or less in summer. Air inside the compartment can reach 65 °C. The machine is left plugged in overnight, so with no load it should draw under 1 W from the bus.

A resonant converter with synchronous rectification looks like the natural fit. My worry is the corner I described. A supplier's sample was superb at nominal and then blew its bridge when the bus sagged under a start, because the resonant tank had run out of gain. I want margin there, and self-protection if it is ever pushed past it. The same sample ran its rectifiers hot. They carry over 30 A peak in normal running, and turn-off is decided from tens of millivolts across a MOSFET whose own leads produce as much.

The transformer will be wound for me by a local shop on a standard core and bobbin. Choose the core, give me turns, inductance and leakage so I can order it, and lay the board out for it, likewise any resonant inductor.

The bus is mains-referenced, and operators touch things wired to the 24 V side. That means reinforced insulation between the two, feedback path and transformer included. The aluminium wall is earthed and close behind the board, so insulation to it matters as well. People do open the box in the workshop, so assume some dust gets in.

The bus plugs in at one short end. The 24 V output leaves from the opposite end on screw terminals or studs honestly rated for 30 A. I also need a "24 V good" contact or open-drain signal and an enable input, both on the 24 V side, for the machine controller. The spindle drives hold about 10 mF between them, which the supply must be able to start into, and they push current back when they brake, until their own brake resistors catch the rail at 28 V. A lasting short must not destroy anything, and an overload past 3 seconds should shut down and retry.

The space is 180 x 110 mm and 45 mm deep, heat path included.
