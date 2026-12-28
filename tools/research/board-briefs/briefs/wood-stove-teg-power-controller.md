# Power controller for a two-module thermoelectric wood stove

The generator is a pair of 56 mm bismuth-telluride modules clamped between a cabin stove and a finned heatsink, with a small fan blowing through the fins. It must run its own fan, charge a phone and keep a small battery topped up all winter, unattended. Nothing else in the cabin makes electricity.

One module, from its data sheet at 300 °C hot and 30 °C cold: 8.4 V open circuit, 1.2 ohm, so 14.6 W at 4.2 V and 3.4 A. On a real stove the temperature difference is nearer 170 K, which gives about 5.3 V open circuit and just under 6 W each. Plan on 10 to 12 W from the pair, but handle the full data sheet figure from both. They never match: one always sits on hotter steel. Each has its own 1 m leads to the board. Series, parallel or separately tracked is your decision.

At these levels resistance matters as much as converter efficiency: 50 milliohm of connector, fuse, sensing and copper throws away 4 % of a module at full output. I want at least 85 % of the available maximum power to reach whatever bus the loads share, tracking included, between 5 W and 25 W total.

What it feeds, in order of importance:

1. The heatsink fan, 12 V, 0.15 A running and 0.4 A at start, with a tach wire.
2. One USB-A socket for phones, 5 V at up to 1.5 A, giving what is really available instead of collapsing when a phone asks for more.
3. A single 3 Ah LiFePO4 cell in the same box. It can be below freezing when the stove is lit and too hot by evening; charge it in neither state.

The board has to start from a cold stove with the cell flat or missing. The fan should be turning, slowly if need be, by the time the modules reach 2.5 V open circuit each. Only about 2.6 W is available then, so a hard fan start just collapses the source.

The fan is also what protects the generator. If it stops, the cold side heats up, output falls just when it is needed, and the modules' solder suffers. So the fan is supervised by tach and by a temperature sensor on the heatsink (another on the hot plate, up to 300 °C; both on 1 m leads). On a stall or an overheating sink, drop the USB and charging loads, put everything into restarting the fan, and sound a loud buzzer. That has to work while the supply sags and even if a processor hangs. Any small microcontroller is fine for the rest.

After the fire dies the fan keeps running until the sink is safe. USB may run from the cell, but hold back enough charge for one fan start and cool-down. Over the summer the board should take less than 50 µA from the cell.

When a phone is unplugged the modules jump towards open-circuit voltage. Module leads will be connected backwards at least once, and pulled off hot.

It mounts on the wall behind the stove, in a vented steel box: up to 60 °C ambient, -15 °C on a winter morning, with fine soot and ash. Module terminals should be screw types for 2.5 mm² wire, on the edge opposite the USB socket. Three status lights are enough: generating, battery, fan fault. No radio or display.
