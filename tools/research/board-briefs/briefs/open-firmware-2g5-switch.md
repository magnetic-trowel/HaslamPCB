# A 2.5G desktop switch that students can open, reflash and not burn themselves on

Cheap sealed switches with four 2.5G copper ports and two SFP+ slots make fine teaching hardware, because there is now community firmware (RTLPlayground) for the Realtek chip inside. Opening them is the trouble. Every term in our networking club, somebody pries the case apart, solders wires on for the console, clamps a programmer onto the flash chip and kills one unit in five. We want our own board, meant to be opened. The plan is two prototypes first, then ten for the benches once those have survived a term, so a mistake is allowed as long as we can find it and work around it.

**Ports.** Four 2.5GBASE-T jacks, which must also link at 100M and 1G, and two SFP+ cages for 1G, 2.5G and 10G modules. All six sit on the front with link and activity lights that can be read from standing height. The back has 12 V in on a barrel jack, a reset button reachable with a pen, and the console.

**The chip.** The switch must be a Realtek RTL8372N, since that is what the firmware runs on. Its internal 8051 core is the only processor we need. Realtek gives its documentation only to development partners, so you will be working from three public things:

- The firmware project's notes and board files, which cover registers, GPIO use and photos of some fifty commercial boards. Its PCB-K0402W-V3.0 is a 4+2 switch like ours. Follow that one, so we boot existing code on day one.
- The pin names and footprint on the part distributor's schematic symbol. Nobody has vouched for it.
- What the notes record about supplies: 0.95 V held within 3 %, 3.3 V within 4.5 %.

Boot straps, supply order and the clock are not written down anywhere we have found. Where the sources don't settle something, don't guess quietly. Leave it changeable with a soldering iron and put it on a list for us. We have two dead K0402W boards and can trace any net you ask about before the order goes in.

**Getting in and getting back out.** The console is a 3.3 V UART at 115200 baud. I want it over USB without opening the lid, and also on a pin header inside. Plugging in a laptop must not half-power a switch that has no 12 V. Students will flash broken images weekly. Recovery has to work with an ordinary SPI flash programmer on a keyed header, without the switch chip fighting it. I'd also like a second flash holding a known good image, chosen by a switch on the board.

**Power.** The adapter is 12 V, 2 A. The commercial boxes ship with 1 A, which I don't trust once both cages are loaded. Allow 6 W for the switch chip and copper ports. That is our estimate, nobody publishes a figure, so leave some room above it. Allow 2.5 W in each cage, because someone always buys the 10GBASE-T copper module. A module being plugged in must not disturb its neighbour. Survive a reversed or 19 V adapter; we have a drawer full of both.

**Heat is what I'm most worried about.** The case is a closed aluminium extrusion, 200 x 130 x 40 mm outside, no fan and no vents. Commercial modules are rated to 70 °C at their own case, and we've had copper ones turn brown and drop frames. By my sums the shell settles below 50 °C in a 30 °C room with everything loaded. That leaves about 20 °C between a module and the outside, which is enough only if the heat has a proper way out. The two cages want to be side by side, right where the switch chip also wants to be. Work out where each watt gets to the shell and tell me what contact you need from the case; we can machine a block or add pads.

If a module does get dangerously hot, its cage must shut down by itself, even when the firmware is hung. The other five ports keep running, and a light shows it so nobody thinks the port is dead.

**Signals.** The SFP+ lanes run at 10.3125 Gbit/s. Besides optics we use cheap 1 m passive copper cables, where nothing in the cable cleans the signal up. The switching supplies are going to be close to those lanes and to the chip's clock whatever we do, so please think about that early.

Success is all six ports passing traffic at full rate for 24 hours, two copper modules fitted, lid on, no module above its rating.

Out of scope: PoE, a fan, battery backup, any extra management processor. How the console bridge, supplies, thermal cutoff and lights are done is your call. Four layers would please our treasurer, but six is fine if the chip or the 10G lanes need them. Fit test points generously; people here will be learning with probes in their hands.
