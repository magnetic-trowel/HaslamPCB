# Four-channel strobe controller for overdriven machine-vision lights

Hi,

Here's the controller I mentioned on the phone. We retrofit inspection cameras onto packaging machines, and the lights are always too dim. Flashing them at several times their rated current fixes that, if nobody cooks them.

**What it drives**

Four independent outputs, each for one "24 V" LED light on up to 5 m of two-core cable. At rated current they drop about 24 V; pushed hard, some need 28 V and some nearer 36 V, and nobody knows which beforehand. So it has to regulate current, not voltage.

- 50 mA to 10 A per output, set in software, within 2 % above 500 mA and within 10 mA below that
- pulses from 20 µs to 10 ms, up to 20 per second
- at most 10 mC per flash per channel, so 10 A for 1 ms or 1 A for 10 ms
- all four may fire at once

The pulse should be flat: within 5 % of the set current no later than 10 µs after it starts, with under 10 % overshoot, even at 10 A down the full cable. Cable inductance needs spare voltage while the current rises, but a closed box can't get rid of much heat afterwards. Balancing the two across lights this different is the crux.

**Triggers and network**

Four 24 V trigger inputs, isolated, from sensors, PLCs or cameras. The delay from trigger to light is adjustable in software, and must repeat within 1 µs from flash to flash. Solenoids put microsecond spikes on these wires, and a false flash means a wrongly rejected product. A fixed filter delay is fine; jitter isn't.

Settings come over 10/100 Ethernet on an RJ45. Our firmware people know STM32, so please use one.

**Power**

24 V DC from the cabinet supply, 20 to 28 V, shared with drives and valves. Never draw more than 3 A from it, including at switch-on and while flashing, because that has reset a PLC before. Four full flashes together take 40 mC, which has to come from storage on the board; at 20 flashes a second that averages 0.8 A at lamp voltage.

**Protection**

The part I care about most: if the firmware hangs with an output on, or someone types 100 ms instead of 1 ms, hardware alone must end the pulse and hold off the next one before the light or your output devices are hurt. A limit that suits 10 A won't protect a small light run at 200 mA, so each channel needs its own, set at commissioning, out of reach of later flash settings.

Shorted lights and crushed cables are normal life here. The full storage voltage then lands across the output stage, which has to survive that repeatedly and report it. Plugging in a light that was missing mustn't cause a surge.

**Mechanical**

DIN-rail housing in a closed cabinet, up to 50 °C inside, no fan. Board up to 120 × 100 mm, parts up to 40 mm tall. Pluggable screw terminals: power and lights along one long edge, triggers and Ethernet along the opposite one. A 10 A pulse on one channel must not visibly change a 50 mA setting on its neighbour.

**Your call**

Storage voltage and whether it is fixed or follows the light, one reservoir or several, the type of output stage, and how current is measured over a 200:1 range. Continuous lighting isn't needed. Four layers, please.

Thanks!
