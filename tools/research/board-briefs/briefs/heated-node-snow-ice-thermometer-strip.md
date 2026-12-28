# Heated-node thermometer strip for snow and sea ice

We measure snow depth and ice thickness by hanging a long chain of thermometers through a 50 mm auger hole and letting it freeze in. Temperature alone often cannot show where snow stops and ice begins. If each thermometer is also warmed slightly for a minute, the size of its rise gives the medium away: large in air, smaller in snow, smaller again in ice, and a degree or two in moving water. I need the board that such a chain is built from.

One board is a rigid strip 480 mm long carrying 24 nodes at 20 mm pitch. Each node is a digital temperature sensor with its own small heater. Ten identical strips are joined end to end in our workshop with a soldering iron, giving 240 nodes over 4.8 m, and the 20 mm pitch must continue unbroken across every joint. The top strip takes a 3 m cable to our logger. The strip should be no wider than 15 mm, and components no taller than 2 mm, so the ice has little to grip.

The logger supplies 9 to 15 V from a battery pack, switched off completely between readings, so standby current on the strip does not matter. Its data port can be I2C, 1-Wire or RS-485, all at 3.3 V logic on the logger's side. Pick whichever will really work with 240 sensors on nearly 8 m of cable and board at -40 °C. Strips must be interchangeable, and the logger must work out which strip sits at which depth. When ice crushes or floods a lower strip, I want to keep the readings from those above it.

What we need from the measurement:

- 0.1 °C accuracy near freezing after we calibrate in an ice bath, and 0.0625 °C resolution or finer
- operation from -40 to +30 °C
- a complete unheated profile in under 30 s
- about 60 mW of heat per node for 60 s, one strip at a time, so roughly 1.5 W for a strip (all ten would be over 14 W, too much for the battery). A crashed logger must not leave heaters on
- odd and even nodes heated separately, so that an unheated neighbour can serve as a reference
- heater power equal, or at least known, to 5 % between any two nodes in the chain and across the whole battery range

The difficulty is that the board itself conducts heat from node to node. In still air I estimate that a heated node will rise about 10 °C, and I would like its neighbour 20 mm away to see no more than 15 % of that. By my sums, two ordinary copper supply tracks down the strip carry more heat than the fibreglass does. Yet that copper has to feed the heaters on the tenth strip, and thin copper means a voltage drop that grows with depth.

Two lessons from the field. Sunlight penetrates the top layers of snow and warms anything dark, so the strip must be white on both faces, with as little exposed metal as possible. And moving ice bends the chain: earlier strips failed first at the joints and at cracked ceramic capacitors. We brush on a polyurethane coating after assembly and hang one or two kilograms from the bottom.

Sensor choice, the joint, board thickness and heater control are yours. We supply the logger and its firmware.
