# Teaching-lab gas flow meter with the sensor etched into the board

A packaged flow sensor teaches students nothing about how flow is measured. For a second-year instrumentation lab we want a dozen bench meters for dry air and nitrogen, 0 to 20 standard litres per minute, in which the sensor is the circuit board itself: a thin finger sticking into the gas, with a copper heater track between two matched copper thermometer tracks, one upstream and one downstream.

The finger passes through a sealed slot in a 3D-printed block with a straight 10 mm bore. The rest of the board stays outside. At full flow the gas moves at about 4 m/s, and I'd like less than 1 mbar of drop. After we calibrate each unit against a reference, I want 3 % of full scale, 0.1 L/min resolution, and a settled reading within 20 seconds. Warming the room from 18 to 28 °C should not use up that error.

What makes it awkward:

- The tracks will be only a few ohms, and copper changes 0.39 % per kelvin, so we are after microvolts. Etching tolerance means no two tracks match, and I won't trim by hand.
- With fixed heater power, published copper-track sensors flatten out at around 3 m/s, inside our range. I need the reading to keep climbing all the way to 20.
- Heat should leave through the gas. Whatever creeps along the finger instead is an error, and warmth from the regulator and display creeps the other way.

Keep the heated part no more than 40 K above the gas. If the flow stops or the processor hangs, it must not cook itself or the plastic block.

Power is a 12 V, 1 A plug pack. Outputs are a true 0 to 5 V on a BNC into our data logger (100 kilohms), a small display showing L/min, and USB for calibration and logging. Logger, laptop and plug pack may all be connected at once, so watch for ground currents. Two buttons cover zero and span.

Oxygen, fuel gases and wet gas are out of scope. The finger shape, how the heater is driven and the layer count are yours.
