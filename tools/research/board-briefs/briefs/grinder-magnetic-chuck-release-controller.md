# Controller for the magnetic chuck on a surface grinder

The electromagnetic chuck on our big surface grinder dates from the seventies, and the magnet itself is still good. The box that feeds it is worn out: it holds fine, but when you switch off, the parts stay stuck. Knocking them loose marks them, and tool steel comes off furred with swarf that scratches the next job. I want a new board to go in the old cabinet.

The plate on the chuck says 110 V DC, 3 A. Nobody knows the inductance; an electrician friend guessed about 3 henries, so allow for 1 to 5. The winding insulation is fifty years old, so never put more than 250 V on it. The cable to it is 4 m long. Power is the 120 V AC in the cabinet, on its own 10 A breaker, give or take 10 %.

Working it is simple:

- **Hold**, with a knob to turn the pull down to about a fifth for thin parts that would bow.
- **Release**, which flips the magnet back and forth, weaker each time, until there's next to nothing left. Ten seconds at most. Below 5 gauss chips no longer cling.
- A small knob or switch to choose a gentler or longer release, since hardened steel behaves differently from mild.

The buttons, knobs and lamps are on the front panel on a metre of wire, and wet hands touch them. They must be properly separated from the mains side.

My electrician friend made two points. First, at 3 A the magnet stores something like 13 joules, and every time you reverse it that energy has to go somewhere. The magnet must also have a safe path for its current when the power drops out or the brains of the board lock up. Second, the last few flips are down around 30 mA. If the board's idea of zero is off by that much, it leaves the part magnetised and calls it done.

Safety matters most. If the hold current falls off while the wheel is turning, a part gets thrown. I need a relay contact, good for 2 A at 120 V AC, that lets the table feed run only while the current is really flowing at 85 % or more of what the knob asks for. It has to open within 50 milliseconds of the current failing, and it has to be open with the board dead. A broken wire, a short in the chuck and a tripped output should each show on a lamp. Release must be locked out while the grinder's "wheel running" contact, 24 V DC from the machine, is on.

Coolant gets into everything, and the chuck winding leaks a bit to the frame when it's soaked. I'd like a warning when that gets bad, and it mustn't fool the current reading. If the cable itself gets cut, I know nothing on the board can catch the kick at the chuck, so tell me what to fit in its terminal box.

The board screws to the back panel of a closed steel cabinet, 5 to 50 °C, with grinding dust about, so no fan. There's 250 x 180 mm free. Mains and chuck wires land on big screw terminals at the bottom, panel wiring at the top. Put fuses where I can reach them.
