# Pen plotter controller that runs from one USB-C charger

My pen plotter has two NEMA 17 steppers and a hobby servo that lifts the pen. It wants a 12 V brick, and I never have the right one. I do always have a laptop charger. Could you draw me a board that runs from that?

Power is a USB-C PD charger, 45 W, so 15 V at 3 A is there to be asked for; 20 V is a bonus. The motors are 0.8 A RMS a phase and should be quiet. Both run together. The servo runs on 5 V and pulls about 1 A when it stalls, which it does whenever I set the pen height wrong. That stall mustn't reset anything or cost a step.

If someone plugs in a weak charger that only gives 5 V, I want an obvious light saying so, and dead motors. They stay off until the higher voltage has really arrived, whatever the firmware thinks.

I'd like to run FluidNC on an ESP32. Drawings come from a microSD card, Wi-Fi, or a computer. A charger can't carry data, so the computer gets its own USB-C socket. With both plugged in, neither may feed the other, and the computer alone should be enough to load firmware.

Two limit switches on half-metre wires beside the motor leads, please. Roughly 70 x 70 mm fits under the rail, no fan.
