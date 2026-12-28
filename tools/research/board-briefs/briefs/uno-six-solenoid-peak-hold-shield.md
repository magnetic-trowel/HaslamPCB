# Six-solenoid shield that hits hard and holds gently

Each of my clamping jigs for joinery shops has six solenoid latches and air valves, run by an Arduino Uno R3. The coils are 12 V on some jigs and 24 V on others, never mixed, and the biggest takes 2 A.

They need full current to pull in, but only about a third of it to stay in. Left on full, a 24 V, 2 A coil is a 48 W heater. I've cooked two of them when a sketch hung. At a third of the current it makes about 5 W, which it can stand all day.

So I want the shield to do it. The sketch sets one pin high per solenoid. The board gives full current for 20 to 200 ms, set with a screwdriver for each channel, then drops to about a third by itself and stays there until the pin goes low. That change must not depend on the Uno's software. While the Uno is resetting or having a sketch loaded, all six stay off.

When a pin goes low I want the coil current gone within 3 ms, or the latch drags. My coils are around 50 mH. On my hand-wired version the Uno reset itself whenever a couple of valves let go together, so take that seriously. The holding shouldn't whine either.

Coil power comes from its own supply. All six may fire at once, so 12 A for a moment, then about 4 A of coil current for hours in a closed box at 35 °C. The Uno keeps its own USB or adapter supply, and 24 V must never find its way back into it.

Standard Uno R3 shield shape, with screw terminals for supply and coils that I can reach from the edge; the board may run longer at the end away from the USB socket if they need the room. Mind the Uno's metal USB socket underneath. A light per channel would help. Leave the I2C pins and the serial port free, and protect the board if I connect the supply backwards. How the timing and holding are done is your call.
