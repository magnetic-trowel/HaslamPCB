# Keep-alive supply from an 800 V traction bus

The safety review found a hole in the home-built inverter of our 800 V truck, a university conversion project: if the 12 V battery drops out while the truck is rolling, the gate drivers die, the motor keeps generating and nobody is in charge of the bus. We need a supply that lives off the bus itself. The review is in nine weeks, so there is time for one board spin and perhaps a second.

The board takes the traction bus and makes one isolated 15 V output. The bus normally sits between 550 and 850 V. In the dyno test it falls as the motor slows, and the 15 V has to stay up until the bus is at 40 V. At the other end it must run at 1000 V, and it must survive a 1.2 kV swell lasting 100 ms when the battery contactor opens during braking. It may stop during the swell if it restarts by itself.

What the 15 V feeds:

- gate-driver supplies, control board and position sensor: 20 W, always, over the whole 40 to 1000 V
- cooling pump relay and fans as well: 60 W in total (4 A), only needed above 200 V

I want 15 V within 5 % at any of those loads, with less than 300 mV peak-to-peak ripple. It has to start from the bus alone, with nothing on the 12 V side alive, within half a second of the bus passing 60 V. A shorted output must not kill it. Combining it with the battery feed already happens on the inverter board.

The bus is floating and the 15 V side is tied to the chassis and to wiring that people touch. I need reinforced insulation for a 1000 V working voltage, and we will test it at 4 kV DC. Dirt and condensation get in eventually, so we will conformal coat, but set the spacings for pollution degree 2 without counting on the coating.

Heat worries me as much as voltage. The published designs I looked at lose about 10 W at 60 W out. The housing is sealed, with 70 °C air inside. Its floor is a coolant plate that stays under 65 °C, and you may clamp parts to it, but the plate is chassis. I'd like at least 82 % at 60 W with the bus at 800 V.

This is harder than the bench supplies we have built. Over a 25 to 1 input range the switch is on most of the time at the bottom and for a sliver at the top. The inverter next door throws common-mode steps of 50 V/ns across the isolation barrier; one of our optocoupler circuits has already misbehaved there.

It has to fit a bay 130 x 80 mm with 40 mm of height, bus terminals at one short end and 15 V at the other. Please fuse the input for a 1000 V DC source that can deliver kiloamps.

Topology, switch, feedback method and frequency are yours. We can get a transformer wound locally in two weeks if you give us a full winding specification. Budget is about 80 euros of parts per board, and four layers is fine. Automotive-qualified parts aren't needed for one truck.
