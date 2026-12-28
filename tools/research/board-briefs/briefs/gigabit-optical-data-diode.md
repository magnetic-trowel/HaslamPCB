# One-way gigabit link between a plant control network and a research network

A water treatment plant will let our research group have its live process readings on one condition: nothing we do may ever reach the control network. A firewall is not acceptable to them. They want hardware in which a return path does not exist, and their engineer wants to open the lid and see that for himself.

So the board is two separate halves. The plant half has an RJ45 gigabit port and sends what it receives out as light. The laboratory half receives that light and sends it out of its own RJ45. A single strand of fibre between two standard pluggable gigabit optical modules is the only thing joining them. The modules are two-way devices, so the unused direction in each must be left unconnected on the board, not merely switched off in a register.

Each half has its own 24 V DC supply (18 to 32 V, long cabinet wiring with contactors on it) on its own terminal block, and should draw less than 4 W. The two cabinets' grounds may differ by tens of volts. Nothing electrical crosses: no shared management bus, clock, reset, indicator wiring or chassis metal. I'd like a bare gap of at least 10 mm all the way across the board, with only the fibre over it.

The awkward part is that Ethernet expects an answer. Ordinary media converters stop transmitting, or drop their copper link, when no light comes back. Here the plant half never sees light, yet its copper port must link normally at 1000BASE-T and its transmitter must keep running, after any order of power-up and with nobody configuring it. The laboratory port should hold a gigabit link too, and show plainly when light is absent.

Lost frames are never resent, since nobody can ask for them. Our traffic is UDP averaging 100 Mbit/s, and I'd like to lose less than one frame a day to bit errors.

It goes in a DIN-rail cabinet at 0 to 50 °C. How each half is persuaded that its link is good, which chips do it, and whether there is any processor are open, provided no firmware can weaken the guarantee.
