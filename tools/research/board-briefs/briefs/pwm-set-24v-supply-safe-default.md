# 3 to 18 V supply set by a controller, with a safe answer when the controller goes missing

Half the odd machines in our workshop now have an Arduino or a Pi in them, usually turning a fan, a coolant pump or a small heater up and down. I want one module I can keep on the shelf: 24 V in, a DC output that follows a control signal, 3 A.

The last attempt was a cheap buck module with a filtered PWM pin wired into its adjustment point. It worked until somebody reflashed the Arduino. The pin floated, the output went to maximum and a 12 V pump sat on nearly 24 V over lunch.

**Input and output**

- Input: the machine's 24 V supply, 21 to 28 V, shared with relays and solenoids. Reversed input should do no harm.
- Output: 3 to 18 V, up to 3 A continuous. A short must not kill it.
- Loads: resistive heaters, brushed pumps, and fans with their own electronics and capacitors inside. A big fan keeps spinning after the command drops, and that energy must not push up the 24 V rail.

**Control**

Either a PWM signal or a steady 0 to 3.3 V, chosen by a jumper; zero gives 3 V and full scale gives 18 V. PWM comes from 3.3 V or 5 V controllers, at anything from 490 Hz (a stock Arduino) to 25 kHz. Only the duty cycle should count, so the same duty from either kind of controller gives the same voltage. Within 0.3 V is fine, settled in a quarter of a second; a coasting fan may take longer to come down.

The control lead is up to a metre long. It may include the controller's supply if that helps you.

**When the controller is not there**

A second jumper picks the safe output: off for heaters, 5 V, or 12 V for cooling fans. The module goes there by itself if the control plug is out, the pin is floating, the controller is held in reset, or the controller is still plugged in but has no power. That last one catches people, because a dead controller drags the signal towards zero and looks like a real request for 3 V. At power-up the output starts from the safe value too, with no jump above it, whichever of the two supplies arrives first.

**What bothers me most**

The control range is stretched about four and a half times, so 10 mV of rubbish on the control side is 45 mV at the load. PWM ripple is the obvious source. The other is the ground: the controller's ground and the 3 A return from the load meet on this board, next to a switching converter. I'd like less than 100 mV peak to peak at the output, PWM residue included, at any setting.

**Heat and housing**

18 V at 3 A is 54 W, and even at 95 % that leaves nearly 3 W on the board. It goes in closed control boxes that reach 45 °C, with no fan and no heatsink. The space is 70 x 50 mm, with a screw in each corner. Screw terminals for power, a pluggable connector for control, and one LED that tells me whether it is following the controller or sitting at its safe value.

No microcontroller on the module, please; I don't want another thing to program. Two layers if the heat allows it.
